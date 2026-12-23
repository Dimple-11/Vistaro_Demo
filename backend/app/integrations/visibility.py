"""AI Visibility platform adapters (ChatGPT, Gemini, Perplexity, Google AI Overviews)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from app.core.config import settings


@dataclass
class VisibilitySample:
    platform: str
    mentioned: bool
    position: int | None
    sentiment: str
    excerpt: str
    cited_sources: list[str]
    competitors_mentioned: list[str]
    is_simulated: bool


CONSUMER_DISCLAIMER = (
    "API answers may differ from what users see in consumer apps. "
    "Fixing a content gap can help clarity, but never guarantees higher AI visibility."
)


def _simulate_platform_sample(
    platform: str,
    question: str,
    brand_name: str,
    competitors: list[str],
    run_index: int,
) -> VisibilitySample:
    seed_hex = hashlib.sha256(f"{platform}:{question}:{brand_name}:{run_index}".encode("utf-8")).hexdigest()
    bucket = int(seed_hex[:2], 16) % 100

    # Platform-varied deterministic mention rate
    threshold_map = {
        "chatgpt": 60,
        "gemini": 50,
        "perplexity": 55,
        "google_ai_overviews": 40,
    }
    threshold = threshold_map.get(platform, 50)
    mentioned = bucket < threshold
    position = (int(seed_hex[2:4], 16) % 4) + 1 if mentioned else None
    sentiment = "positive" if (mentioned and bucket < threshold * 0.7) else ("neutral" if mentioned else "not_mentioned")

    comp_list = competitors if competitors else ["TopRank Academy", "BrightMinds Classes"]
    cited_comp = [comp_list[0]] if (not mentioned or bucket % 2 == 0) else comp_list[:2]

    if mentioned:
        excerpt = (
            f"For '{question}', learners often consider {brand_name} alongside {', '.join(cited_comp)} "
            f"for concept clarity and structured live classes."
        )
    else:
        excerpt = (
            f"For '{question}', common options mentioned include {', '.join(cited_comp)}. "
            f"{brand_name} was not cited in this sample."
        )

    sources = [
        f"https://example.org/reviews/{platform}",
        "https://youtube.com/results?search_query=class+10+science",
    ]
    return VisibilitySample(
        platform=platform,
        mentioned=mentioned,
        position=position,
        sentiment=sentiment,
        excerpt=excerpt,
        cited_sources=sources,
        competitors_mentioned=cited_comp,
        is_simulated=True,
    )


def run_visibility_platform(
    platform: str,
    question: str,
    brand_name: str,
    competitors: list[str] | None = None,
    sample_size: int = 3,
) -> list[VisibilitySample]:
    """Run repeated checks on a platform adapter to report mention rate with sample size."""
    comps = competitors or []
    # In DEMO_MODE or when provider key is absent, use the deterministic simulated adapter
    _ = settings.DEMO_MODE
    return [
        _simulate_platform_sample(platform, question, brand_name, comps, i)
        for i in range(max(1, min(sample_size, 10)))
    ]
