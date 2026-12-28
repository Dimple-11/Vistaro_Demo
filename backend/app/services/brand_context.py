"""BrandContextProvider interface consuming Vistaro Clarity with local Muse fallback.

Product boundary: Clarity owns brand auditing and approved brand identity.
Muse reads brand context through this interface and falls back to its local
sub-brand/voice profiles when Clarity has no approved profile yet.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.core_engine import BrandProfile
from app.models.muse_core import MuseSubBrand, MuseVoiceProfile


@dataclass
class ResolvedBrandContext:
    source: str  # "muse_voice" | "clarity" | "default"
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None
    voice_version: int | None = None
    language: str = "en"
    brand_name: str = ""
    tone: str = "Clear, helpful, authentic"
    persona: str = ""
    target_audience: str = ""
    vocabulary: list[str] = field(default_factory=list)
    preferred_phrases: list[str] = field(default_factory=list)
    forbidden_phrases: list[str] = field(default_factory=list)
    guidelines: str = ""
    sample_posts: list[str] = field(default_factory=list)


class BrandContextProvider(Protocol):
    def resolve(
        self,
        db: Session,
        *,
        workspace_id: str,
        language: str = "en",
        sub_brand_id: str | None = None,
        voice_profile_id: str | None = None,
    ) -> ResolvedBrandContext: ...


class ClarityWithLocalFallbackProvider:
    """Prefers explicit Muse voice profile, then Clarity approved BrandProfile, then active Muse voice."""

    def resolve(
        self,
        db: Session,
        *,
        workspace_id: str,
        language: str = "en",
        sub_brand_id: str | None = None,
        voice_profile_id: str | None = None,
    ) -> ResolvedBrandContext:
        if voice_profile_id:
            vp = (
                db.query(MuseVoiceProfile)
                .filter(MuseVoiceProfile.workspace_id == workspace_id, MuseVoiceProfile.id == voice_profile_id)
                .first()
            )
            if vp:
                sb = (
                    db.query(MuseSubBrand)
                    .filter(MuseSubBrand.workspace_id == workspace_id, MuseSubBrand.id == vp.sub_brand_id)
                    .first()
                )
                return ResolvedBrandContext(
                    source=vp.source if vp.source == "clarity" else "muse_voice",
                    sub_brand_id=vp.sub_brand_id,
                    voice_profile_id=vp.id,
                    voice_version=vp.version,
                    language=vp.language,
                    brand_name=sb.name if sb else "",
                    tone=vp.tone,
                    persona=vp.persona,
                    target_audience=vp.target_audience,
                    vocabulary=list(vp.vocabulary or []),
                    preferred_phrases=list(vp.preferred_phrases or []),
                    forbidden_phrases=list(vp.forbidden_phrases or []),
                    guidelines=vp.guidelines,
                    sample_posts=list(vp.sample_posts or []),
                )

        if sub_brand_id:
            vp = (
                db.query(MuseVoiceProfile)
                .filter(
                    MuseVoiceProfile.workspace_id == workspace_id,
                    MuseVoiceProfile.sub_brand_id == sub_brand_id,
                    MuseVoiceProfile.language == language,
                    MuseVoiceProfile.is_active.is_(True),
                )
                .order_by(desc(MuseVoiceProfile.version))
                .first()
            )
            if vp:
                sb = db.query(MuseSubBrand).filter(MuseSubBrand.id == sub_brand_id).first()
                return ResolvedBrandContext(
                    source="muse_voice",
                    sub_brand_id=vp.sub_brand_id,
                    voice_profile_id=vp.id,
                    voice_version=vp.version,
                    language=vp.language,
                    brand_name=sb.name if sb else "",
                    tone=vp.tone,
                    persona=vp.persona,
                    target_audience=vp.target_audience,
                    vocabulary=list(vp.vocabulary or []),
                    preferred_phrases=list(vp.preferred_phrases or []),
                    forbidden_phrases=list(vp.forbidden_phrases or []),
                    guidelines=vp.guidelines,
                    sample_posts=list(vp.sample_posts or []),
                )

        # Try Vistaro Clarity approved BrandProfile first
        clarity = (
            db.query(BrandProfile)
            .filter(BrandProfile.workspace_id == workspace_id)
            .order_by(desc(BrandProfile.is_approved), desc(BrandProfile.version))
            .first()
        )
        if clarity:
            return ResolvedBrandContext(
                source="clarity",
                voice_version=clarity.version,
                language=language,
                tone=clarity.voice or "Clear, helpful, authentic",
                target_audience=clarity.audience or "",
                preferred_phrases=list(clarity.words_to_use or []),
                forbidden_phrases=list(clarity.words_to_avoid or []),
                guidelines=clarity.mission or "",
            )

        # Fall back to latest local Muse active voice profile
        vp = (
            db.query(MuseVoiceProfile)
            .filter(MuseVoiceProfile.workspace_id == workspace_id, MuseVoiceProfile.is_active.is_(True))
            .order_by(desc(MuseVoiceProfile.updated_at))
            .first()
        )
        if vp:
            sb = db.query(MuseSubBrand).filter(MuseSubBrand.id == vp.sub_brand_id).first()
            return ResolvedBrandContext(
                source="muse_voice",
                sub_brand_id=vp.sub_brand_id,
                voice_profile_id=vp.id,
                voice_version=vp.version,
                language=vp.language,
                brand_name=sb.name if sb else "",
                tone=vp.tone,
                persona=vp.persona,
                target_audience=vp.target_audience,
                vocabulary=list(vp.vocabulary or []),
                preferred_phrases=list(vp.preferred_phrases or []),
                forbidden_phrases=list(vp.forbidden_phrases or []),
                guidelines=vp.guidelines,
                sample_posts=list(vp.sample_posts or []),
            )

        return ResolvedBrandContext(source="default", language=language)


brand_context_provider: BrandContextProvider = ClarityWithLocalFallbackProvider()
