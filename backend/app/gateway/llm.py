"""Single LiteLLM Gateway for all model and embedding calls.

Non-negotiable rule #4: All model calls go through this gateway and record
tokens and cost in `usage_records`. In DEMO_MODE=true, deterministic mock
responses and hash-based embeddings are returned with zero external API keys.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.credits import lock_workspace_credits, record_token_usage
from app.models.foundation import UsageRecord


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


class LLMGateway:
    """Centralized LLM & embedding gateway with usage accounting."""

    def generate(
        self,
        *,
        db: Session | None,
        workspace_id: str | None,
        prompt: str,
        system_prompt: str = "",
        task: str = "general",
        model: str | None = None,
    ) -> LLMResponse:
        credit_workspace = (
            lock_workspace_credits(db, workspace_id)
            if db is not None and workspace_id is not None
            else None
        )
        target_model = model or settings.LLM_MODEL
        use_demo = settings.DEMO_MODE or not settings.LLM_API_KEY

        if use_demo:
            content = _mock_completion(prompt, task)
            prompt_tokens = max(12, len((system_prompt + " " + prompt).split()) * 2)
            completion_tokens = max(16, len(content.split()) * 2)
            total_tokens = prompt_tokens + completion_tokens
            cost_usd = 0.0
            resp = LLMResponse(
                content=content,
                provider="demo-mock",
                model=f"demo/{target_model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                is_simulated=True,
            )
        else:
            import litellm  # imported lazily when real key is configured

            messages: list[dict[str, Any]] = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            raw = litellm.completion(
                model=f"{settings.LLM_PROVIDER}/{target_model}",
                messages=messages,
                api_key=settings.LLM_API_KEY,
            )
            content = raw.choices[0].message.content or ""
            usage = getattr(raw, "usage", None)
            p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
            c_tok = int(getattr(usage, "completion_tokens", 0) or 0)
            t_tok = int(getattr(usage, "total_tokens", p_tok + c_tok) or (p_tok + c_tok))
            cost_usd = float(litellm.completion_cost(completion_response=raw) or 0.0)
            resp = LLMResponse(
                content=content,
                provider=settings.LLM_PROVIDER,
                model=target_model,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                total_tokens=t_tok,
                cost_usd=cost_usd,
                is_simulated=False,
            )

        if db is not None and workspace_id is not None:
            if credit_workspace is not None:
                record_token_usage(db, credit_workspace, resp.total_tokens, operation="text generation")
            db.add(
                UsageRecord(
                    workspace_id=workspace_id,
                    provider=resp.provider,
                    model=resp.model,
                    operation="chat",
                    prompt_tokens=resp.prompt_tokens,
                    completion_tokens=resp.completion_tokens,
                    total_tokens=resp.total_tokens,
                    cost_usd=resp.cost_usd,
                    is_simulated=resp.is_simulated,
                )
            )
            db.flush()

        return resp

    def embed(
        self,
        *,
        db: Session | None,
        workspace_id: str | None,
        text: str,
    ) -> list[float]:
        credit_workspace = (
            lock_workspace_credits(db, workspace_id)
            if db is not None and workspace_id is not None
            else None
        )
        use_demo = settings.DEMO_MODE or not settings.LLM_API_KEY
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
                api_key=settings.LLM_API_KEY,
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
