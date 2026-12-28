"""Post-generation brand voice validator & Clone-a-Post similarity guard."""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import re


@dataclass
class BrandValidationResult:
    score: int
    violations: list[str]
    matched_preferred: list[str]
    passed: bool


def find_forbidden_phrases(text: str, forbidden_phrases: list[str]) -> list[str]:
    """Enforce forbidden phrases strictly with word-boundary aware case-insensitive matching."""
    if not text or not forbidden_phrases:
        return []
    violations: list[str] = []
    for raw in forbidden_phrases:
        phrase = raw.strip()
        if not phrase:
            continue
        pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        if re.search(pattern, text, flags=re.IGNORECASE):
            violations.append(phrase)
    return violations


def validate_against_voice(
    text: str,
    *,
    preferred_phrases: list[str] | None = None,
    forbidden_phrases: list[str] | None = None,
) -> BrandValidationResult:
    preferred = [p.strip() for p in (preferred_phrases or []) if p.strip()]
    forbidden = [p.strip() for p in (forbidden_phrases or []) if p.strip()]

    lower = (text or "").lower()
    violations = find_forbidden_phrases(text, forbidden)
    matched = [p for p in preferred if p.lower() in lower]

    score = 80
    score += min(20, len(matched) * 5)
    score -= min(60, len(violations) * 20)
    score = max(0, min(100, score))

    return BrandValidationResult(
        score=score,
        violations=violations,
        matched_preferred=matched,
        passed=len(violations) == 0,
    )


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _shingles(words: list[str], k: int = 3) -> set[tuple[str, ...]]:
    if len(words) < k:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + k]) for i in range(len(words) - k + 1)}


def compute_similarity_score(source_text: str, candidate_text: str) -> float:
    """Return max of 3-gram Jaccard overlap and normalized sequence ratio in [0.0, 1.0]."""
    src_words = _tokenize_words(source_text)
    cand_words = _tokenize_words(candidate_text)
    if not src_words or not cand_words:
        return 0.0

    src_sh = _shingles(src_words, 3)
    cand_sh = _shingles(cand_words, 3)
    jaccard = len(src_sh & cand_sh) / len(src_sh | cand_sh) if (src_sh | cand_sh) else 0.0

    seq_ratio = SequenceMatcher(None, " ".join(src_words), " ".join(cand_words)).ratio()
    # Weighted so verbatim copying scores very high while structural inspiration stays low
    return round(max(jaccard, seq_ratio * 0.85), 3)


def check_originality(source_text: str, candidate_text: str, *, max_similarity: float = 0.55) -> tuple[bool, float]:
    """Return (is_original, similarity_score)."""
    score = compute_similarity_score(source_text, candidate_text)
    return score <= max_similarity, score
