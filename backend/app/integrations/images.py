"""Stock image search (Pexels, Pixabay, keyless Openverse fallback) & fal.ai image generation.

Always preserves license and attribution metadata for stock images.
Never fakes live results: flags `is_simulated=True` in DEMO_MODE or when no provider key exists.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any

import httpx

from app.core.config import settings

FAL_IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "flux": {"label": "Flux Schnell", "endpoint": "fal-ai/flux/schnell", "points_action": "ai_image_standard"},
    "seedream": {"label": "Seedream v3", "endpoint": "fal-ai/bytedance/seedream/v3/text-to-image", "points_action": "ai_image_hd"},
    "nano_banana": {"label": "Nano Banana", "endpoint": "fal-ai/nano-banana", "points_action": "ai_image_standard"},
}


@dataclass
class StockImageResult:
    provider: str
    url: str
    thumbnail_url: str
    title: str
    license_name: str
    attribution_text: str
    attribution_url: str
    width: int | None
    height: int | None
    is_simulated: bool


def search_stock_images(query: str, *, limit: int = 8) -> dict[str, Any]:
    """Search Pexels -> Pixabay -> keyless Openverse fallback."""
    q = (query or "").strip()
    if not q:
        return {"provider": "none", "results": [], "is_simulated": False}

    cap = max(1, min(limit, 20))

    if settings.PEXELS_API_KEY:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    "https://api.pexels.com/v1/search",
                    params={"query": q, "per_page": cap},
                    headers={"Authorization": settings.PEXELS_API_KEY},
                )
                resp.raise_for_status()
                photos = resp.json().get("photos", [])
                return {
                    "provider": "pexels",
                    "is_simulated": False,
                    "results": [
                        StockImageResult(
                            provider="pexels",
                            url=p["src"]["large"],
                            thumbnail_url=p["src"]["medium"],
                            title=p.get("alt") or q,
                            license_name="Pexels License",
                            attribution_text=f"Photo by {p.get('photographer', 'Unknown')} on Pexels",
                            attribution_url=p.get("url", "https://www.pexels.com"),
                            width=p.get("width"),
                            height=p.get("height"),
                            is_simulated=False,
                        ).__dict__
                        for p in photos
                    ],
                }
        except Exception:
            pass

    if settings.PIXABAY_API_KEY:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    "https://pixabay.com/api/",
                    params={"key": settings.PIXABAY_API_KEY, "q": q, "image_type": "photo", "per_page": max(3, cap)},
                )
                resp.raise_for_status()
                hits = resp.json().get("hits", [])[:cap]
                return {
                    "provider": "pixabay",
                    "is_simulated": False,
                    "results": [
                        StockImageResult(
                            provider="pixabay",
                            url=h["largeImageURL"],
                            thumbnail_url=h["webformatURL"],
                            title=h.get("tags") or q,
                            license_name="Pixabay Content License",
                            attribution_text=f"Image by {h.get('user', 'Unknown')} via Pixabay",
                            attribution_url=h.get("pageURL", "https://pixabay.com"),
                            width=h.get("imageWidth"),
                            height=h.get("imageHeight"),
                            is_simulated=False,
                        ).__dict__
                        for h in hits
                    ],
                }
        except Exception:
            pass

    # Keyless Openverse fallback (real API when network available; clean demo fallback in DEMO_MODE)
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://api.openverse.org/v1/images/",
                params={"q": q, "page_size": cap},
            )
            resp.raise_for_status()
            items = resp.json().get("results", [])
            return {
                "provider": "openverse",
                "is_simulated": False,
                "results": [
                    StockImageResult(
                        provider="openverse",
                        url=it["url"],
                        thumbnail_url=it.get("thumbnail") or it["url"],
                        title=it.get("title") or q,
                        license_name=f"CC {it.get('license', '').upper()} {it.get('license_version', '')}".strip(),
                        attribution_text=it.get("attribution") or f"By {it.get('creator', 'Unknown')} via Openverse",
                        attribution_url=it.get("foreign_landing_url") or it["url"],
                        width=it.get("width"),
                        height=it.get("height"),
                        is_simulated=False,
                    ).__dict__
                    for it in items
                    if it.get("url")
                ],
            }
    except Exception:
        if settings.DEMO_MODE:
            digest = hashlib.sha1(q.encode("utf-8")).hexdigest()[:8]
            return {
                "provider": "demo_stock",
                "is_simulated": True,
                "note": "Offline/demo mode: showing placeholder attribution records. Configure PEXELS_API_KEY or PIXABAY_API_KEY for live stock results.",
                "results": [
                    StockImageResult(
                        provider="openverse",
                        url=f"https://placehold.co/1200x675/1e3a5f/ffffff?text={q.replace(' ', '+')[:24]}+{i+1}",
                        thumbnail_url=f"https://placehold.co/400x225/1e3a5f/ffffff?text={q.replace(' ', '+')[:20]}+{i+1}",
                        title=f"Demo stock placeholder: {q} #{i+1}",
                        license_name="Demo Placeholder (not for live publish)",
                        attribution_text=f"Demo result ({digest}-{i+1}) — replace with live stock photo",
                        attribution_url="https://openverse.org",
                        width=1200,
                        height=675,
                        is_simulated=True,
                    ).__dict__
                    for i in range(min(3, cap))
                ],
            }
        return {"provider": "openverse", "is_simulated": False, "results": [], "note": "Stock providers unavailable right now."}


def generate_ai_image(prompt: str, *, model_key: str = "flux") -> dict[str, Any]:
    """Generate an AI image via fal.ai (Flux / Seedream / Nano Banana)."""
    if model_key not in FAL_IMAGE_MODELS:
        raise ValueError(f"Unsupported AI image model '{model_key}'. Choose one of: {', '.join(FAL_IMAGE_MODELS)}")
    spec = FAL_IMAGE_MODELS[model_key]

    if settings.DEMO_MODE or not settings.FAL_API_KEY:
        if not settings.DEMO_MODE and not settings.FAL_API_KEY:
            raise RuntimeError("FAL_API_KEY is not configured. Add it to enable live AI image generation.")
        digest = hashlib.sha1(f"{model_key}:{prompt}".encode("utf-8")).hexdigest()[:8]
        return {
            "provider": "fal",
            "model": spec["endpoint"],
            "url": f"https://placehold.co/1024x1024/8b5cf6/ffffff?text=AI+Preview+{digest}",
            "thumbnail_url": f"https://placehold.co/400x400/8b5cf6/ffffff?text=AI+{digest}",
            "width": 1024,
            "height": 1024,
            "license_name": "Simulated AI Preview",
            "attribution_text": f"Simulated {spec['label']} output (configure FAL_API_KEY for live generation)",
            "is_simulated": True,
        }

    with httpx.Client(timeout=60.0) as client:
        resp = client.post(
            f"https://fal.run/{spec['endpoint']}",
            headers={"Authorization": f"Key {settings.FAL_API_KEY}", "Content-Type": "application/json"},
            json={"prompt": prompt, "num_images": 1},
        )
        resp.raise_for_status()
        data = resp.json()
        images = data.get("images") or []
        if not images or not images[0].get("url"):
            raise RuntimeError("fal.ai response did not return an image URL.")
        img = images[0]
        return {
            "provider": "fal",
            "model": spec["endpoint"],
            "url": img["url"],
            "thumbnail_url": img["url"],
            "width": img.get("width", 1024),
            "height": img.get("height", 1024),
            "license_name": "AI Generated (fal.ai)",
            "attribution_text": f"Generated with {spec['label']} via fal.ai",
            "is_simulated": False,
        }
