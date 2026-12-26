"""Single LiteLLM Gateway for all model and embedding calls.

Non-negotiable rule #4: All model calls go through this gateway and record
tokens, cost, feature, and request_id in `usage_records`.
Includes:
- Configurable multi-provider fallback chain (Claude Sonnet -> OpenAI GPT-4o -> Gemini Flash)
- Timeouts and bounded retries per provider
- Per-workspace monthly LLM USD budget enforcement (hard stop with HTTP 402)
- Schema-validated structured output via Pydantic
- Deterministic mocks when DEMO_MODE=true or no provider keys are configured
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
import math
import re
from typing import Any, Callable, TypeVar

from fastapi import HTTPException, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.credits import lock_workspace_credits, record_token_usage
from app.core.plans import get_plan_limits
from app.models.foundation import UsageRecord, Workspace

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class StructuredOutputError(ValueError):
    """Raised when LLM output fails schema validation."""


@dataclass
class LLMResponse:
    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    is_simulated: bool
    attempts: int = 1
    feature: str = "general"


def wrap_untrusted_data(text: str, source: str = "external") -> str:
    """Prompt-injection hygiene: fence untrusted external text strictly as data."""
    safe = text.replace("</untrusted_data>", "[/untrusted_data]")
    return f'<untrusted_data source="{source}">\n{safe}\n</untrusted_data>'


def _deterministic_embedding(text: str, dim: int) -> list[float]:
    """Generate a stable normalized unit vector without external API calls."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    values: list[float] = []
    seed = digest
    while len(values) < dim:
        seed = hashlib.sha256(seed + len(values).to_bytes(4, "big")).digest()
        for b in seed:
            values.append((b / 127.5) - 1.0)
            if len(values) >= dim:
                break
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [round(v / norm, 6) for v in values]


def _mock_completion(prompt: str, task: str) -> str:
    digest = hashlib.sha1(f"{task}:{prompt}".encode("utf-8")).hexdigest()[:6]
    if task == "brand_audit":
        return (
            "Messaging is clear and friendly for Indian students. "
            "Add one concrete outcome (e.g. board score improvement or live doubt-solving) "
            "and keep calls-to-action consistent. "
            f"[Demo ref: {digest}]"
        )
    if task == "content_draft":
        return (
            "Struggling to revise Class 10 Science before boards? "
            "Join our live interactive concept batch — simple explanations, quick quizzes, "
            "and doubt-clearing in Hindi & English. Reserve your seat today! "
            f"[Demo draft: {digest}]"
        )
    return f"Deterministic demo response for task '{task}' (ref {digest})."


def _resolve_api_key(model_name: str) -> str:
    """Pick the matching provider API key from settings for a LiteLLM model string."""
    lower = model_name.lower()
    if lower.startswith("anthropic/") or "claude" in lower:
        return settings.ANTHROPIC_API_KEY or settings.LLM_API_KEY
    if lower.startswith("gemini/") or "gemini" in lower:
        return settings.GEMINI_API_KEY or settings.LLM_API_KEY
    if lower.startswith("openai/") or lower.startswith("gpt-") or "o1" in lower or "o3" in lower:
        return settings.OPENAI_API_KEY or settings.LLM_API_KEY
    return settings.LLM_API_KEY


def _provider_from_model(model_name: str) -> str:
    if "/" in model_name:
        return model_name.split("/", 1)[0]
    return settings.LLM_PROVIDER


def _extract_json_object(raw: str) -> str:
    stripped = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", stripped, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def check_monthly_budget(db: Session, workspace: Workspace) -> tuple[float, float]:
    """Return (spent_usd, budget_usd) and raise HTTP 402 if workspace exceeded monthly LLM cap."""
    plan = get_plan_limits(workspace.credit_plan)
    budget_usd = (
        float(workspace.monthly_llm_budget_usd)
        if workspace.monthly_llm_budget_usd is not None
        else plan.monthly_llm_budget_usd
    )
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    spent = float(
        db.query(func.coalesce(func.sum(UsageRecord.cost_usd), 0.0))
        .filter(
            UsageRecord.workspace_id == workspace.id,
            UsageRecord.created_at >= month_start,
            UsageRecord.is_simulated.is_(False),
        )
        .scalar()
        or 0.0
    )
    if budget_usd > 0 and spent >= budget_usd:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Monthly LLM budget reached (${spent:.2f} / ${budget_usd:.2f}). "
                "Upgrade your plan or raise your workspace budget to continue."
            ),
        )
    return spent, budget_usd


class LLMGateway:
    """Centralized LLM & embedding gateway with fallback chain, budget cap, and usage accounting."""

    def _call_with_fallback(
        self,
        *,
        messages: list[dict[str, Any]],
        model_chain: list[str],
        timeout_seconds: int,
        max_retries: int,
        completion_fn: Callable[..., Any] | None = None,
        cost_fn: Callable[..., float] | None = None,
    ) -> LLMResponse:
        if completion_fn is None:
            import litellm  # imported lazily when real keys are configured

            completion_fn = litellm.completion
            cost_fn = lambda r: float(litellm.completion_cost(completion_response=r) or 0.0)
        elif cost_fn is None:
            cost_fn = lambda _r: 0.0

        last_err: Exception | None = None
        total_attempts = 0

        for candidate in model_chain:
            api_key = _resolve_api_key(candidate)
            if not api_key:
                continue
            for attempt in range(max_retries + 1):
                total_attempts += 1
                try:
                    raw = completion_fn(
                        model=candidate,
                        messages=messages,
                        api_key=api_key,
                        timeout=timeout_seconds,
                    )
                    content = raw.choices[0].message.content or ""
                    usage = getattr(raw, "usage", None)
                    p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
                    c_tok = int(getattr(usage, "completion_tokens", 0) or 0)
                    t_tok = int(getattr(usage, "total_tokens", p_tok + c_tok) or (p_tok + c_tok))
                    try:
                        cost_usd = float(cost_fn(raw) or 0.0)
                    except Exception:
                        cost_usd = 0.0
                    return LLMResponse(
                        content=content,
                        provider=_provider_from_model(candidate),
                        model=candidate,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        total_tokens=t_tok,
                        cost_usd=cost_usd,
                        is_simulated=False,
                        attempts=total_attempts,
                    )
                except Exception as exc:
                    last_err = exc
                    logger.warning(
                        "LLM call failed for model=%s attempt=%d/%d: %s",
                        candidate,
                        attempt + 1,
                        max_retries + 1,
                        exc,
                    )

        if last_err is not None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="All configured AI providers are temporarily unavailable. Please retry.",
            ) from last_err

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No AI provider API key is configured for the requested model chain.",
        )

    def _build_model_chain(self, model: str | None) -> list[str]:
        if model:
            normalized = model if "/" in model else f"{settings.LLM_PROVIDER}/{model}"
            chain = [normalized]
            for fb in settings.llm_model_chain():
                if fb not in chain:
                    chain.append(fb)
            return chain
        configured = settings.llm_model_chain()
        legacy = f"{settings.LLM_PROVIDER}/{settings.LLM_MODEL}"
        if legacy not in configured and settings.LLM_API_KEY:
            configured.append(legacy)
        return configured

    def generate(
        self,
        *,
        db: Session | None,
        workspace_id: str | None,
        prompt: str,
        system_prompt: str = "",
        task: str = "general",
        feature: str | None = None,
        request_id: str | None = None,
        model: str | None = None,
        completion_fn: Callable[..., Any] | None = None,
        cost_fn: Callable[..., float] | None = None,
    ) -> LLMResponse:
        credit_workspace = (
            lock_workspace_credits(db, workspace_id)
            if db is not None and workspace_id is not None
            else None
        )
        if db is not None and credit_workspace is not None:
            check_monthly_budget(db, credit_workspace)

        target_model = model or settings.LLM_MODEL
        chain = self._build_model_chain(model)
        has_live_key = any(_resolve_api_key(m) for m in chain)
        use_demo = (settings.DEMO_MODE or not has_live_key) and completion_fn is None
        resolved_feature = feature or task

        if use_demo:
            content = _mock_completion(prompt, task)
            prompt_tokens = max(12, len((system_prompt + " " + prompt).split()) * 2)
            completion_tokens = max(16, len(content.split()) * 2)
            total_tokens = prompt_tokens + completion_tokens
            resp = LLMResponse(
                content=content,
                provider="demo-mock",
                model=f"demo/{target_model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=0.0,
                is_simulated=True,
                attempts=1,
                feature=resolved_feature,
            )
        else:
            messages: list[dict[str, Any]] = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            resp = self._call_with_fallback(
                messages=messages,
                model_chain=chain,
                timeout_seconds=settings.MUSE_LLM_TIMEOUT_SECONDS,
                max_retries=settings.MUSE_LLM_MAX_RETRIES,
                completion_fn=completion_fn,
                cost_fn=cost_fn,
            )
            resp.feature = resolved_feature

        if db is not None and workspace_id is not None:
            if credit_workspace is not None:
                record_token_usage(db, credit_workspace, resp.total_tokens, operation=resolved_feature)
            db.add(
                UsageRecord(
                    workspace_id=workspace_id,
                    provider=resp.provider,
                    model=resp.model,
                    operation="chat",
                    feature=resolved_feature,
                    request_id=request_id,
                    prompt_tokens=resp.prompt_tokens,
                    completion_tokens=resp.completion_tokens,
                    total_tokens=resp.total_tokens,
                    cost_usd=resp.cost_usd,
                    is_simulated=resp.is_simulated,
                )
            )
            db.flush()

        return resp

    def generate_structured(
        self,
        *,
        db: Session | None,
        workspace_id: str | None,
        prompt: str,
        response_model: type[T],
        system_prompt: str = "",
        task: str = "structured",
        feature: str | None = None,
        request_id: str | None = None,
        model: str | None = None,
        demo_factory: Callable[[], T] | None = None,
        completion_fn: Callable[..., Any] | None = None,
    ) -> tuple[T, LLMResponse]:
        """Request JSON conforming to a Pydantic model and validate strictly."""
        schema_json = json.dumps(response_model.model_json_schema())
        sys_prompt = (
            f"{system_prompt}\n"
            "Respond with ONLY a valid JSON object matching this JSON Schema. "
            "Do not include prose or markdown fences.\n"
            f"Schema: {schema_json}"
        ).strip()

        chain = self._build_model_chain(model)
        has_live_key = any(_resolve_api_key(m) for m in chain)
        if demo_factory is not None and (settings.DEMO_MODE or not has_live_key) and completion_fn is None:
            resp = self.generate(
                db=db,
                workspace_id=workspace_id,
                prompt=prompt,
                system_prompt=sys_prompt,
                task=task,
                feature=feature,
                request_id=request_id,
                model=model,
            )
            return demo_factory(), resp

        resp = self.generate(
            db=db,
            workspace_id=workspace_id,
            prompt=prompt,
            system_prompt=sys_prompt,
            task=task,
            feature=feature,
            request_id=request_id,
            model=model,
            completion_fn=completion_fn,
        )
        raw_json = _extract_json_object(resp.content)
        try:
            parsed = response_model.model_validate_json(raw_json)
            return parsed, resp
        except ValidationError as exc:
            raise StructuredOutputError(f"LLM output did not match {response_model.__name__}: {exc}") from exc

    def embed(
        self,
        *,
        db: Session | None,
        workspace_id: str | None,
        text: str,
        feature: str = "embedding",
        request_id: str | None = None,
    ) -> list[float]:
        credit_workspace = (
            lock_workspace_credits(db, workspace_id)
            if db is not None and workspace_id is not None
            else None
        )
        api_key = settings.OPENAI_API_KEY or settings.LLM_API_KEY
        use_demo = settings.DEMO_MODE or not api_key
        if use_demo:
            vec = _deterministic_embedding(text, settings.EMBEDDING_DIMENSIONS)
            provider = "demo-mock"
            model = f"demo/{settings.EMBEDDING_MODEL}"
            tokens = max(4, len(text.split()) * 2)
            cost_usd = 0.0
            is_simulated = True
        else:
            import litellm

            raw = litellm.embedding(
                model=settings.EMBEDDING_MODEL,
                input=[text],
                api_key=api_key,
                timeout=settings.MUSE_LLM_TIMEOUT_SECONDS,
            )
            vec = list(raw.data[0]["embedding"])[: settings.EMBEDDING_DIMENSIONS]
            provider = settings.LLM_PROVIDER
            model = settings.EMBEDDING_MODEL
            tokens = max(4, len(text.split()) * 2)
            cost_usd = 0.0
            is_simulated = False

        if db is not None and workspace_id is not None:
            if credit_workspace is not None:
                record_token_usage(db, credit_workspace, tokens, operation="embedding")
            db.add(
                UsageRecord(
                    workspace_id=workspace_id,
                    provider=provider,
                    model=model,
                    operation="embedding",
                    feature=feature,
                    request_id=request_id,
                    prompt_tokens=tokens,
                    completion_tokens=0,
                    total_tokens=tokens,
                    cost_usd=cost_usd,
                    is_simulated=is_simulated,
                )
            )
            db.flush()

        return vec


llm_gateway = LLMGateway()
