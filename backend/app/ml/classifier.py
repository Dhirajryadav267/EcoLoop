"""E-waste photo classification.

Providers behind one interface:
- ``nvidia``: a hosted vision-language model on NVIDIA Build (when
  NVIDIA_API_KEY and NVIDIA_VISION_MODEL are set). It is asked for up to three
  categories with a likelihood each. These likelihoods are *reported by the
  model*, not calibrated probabilities; the UI says so, and the user always
  confirms or corrects the category.
- ``none``: no classifier configured; the user picks the category manually.

A locally trained model (MobileNetV3 / ResNet18, see ml/ and docs/ai-models.md)
can be added as another provider once a properly licensed dataset and a
measured evaluation exist. Nothing here makes hazard or disposal-safety
decisions from a photo.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.services import nvidia

logger = logging.getLogger(__name__)


@dataclass
class Candidate:
    category: str
    likelihood: float


@dataclass
class Prediction:
    provider: str
    model_version: str | None
    status: str  # ok | low_confidence | unavailable | error
    top: list[Candidate] = field(default_factory=list)
    latency_ms: int | None = None
    error: str | None = None

    @property
    def best(self) -> Candidate | None:
        return self.top[0] if self.top else None


def _prompt(categories: dict[str, str]) -> str:
    options = "\n".join(f"- {slug}: {label}" for slug, label in categories.items())
    return (
        "You are labelling a photo for an electronic-waste collection service.\n"
        "Choose the category of the MAIN electronic item from this list (use the slug):\n"
        f"{options}\n\n"
        "Answer with a single JSON object and nothing else, in exactly this shape:\n"
        '{"is_electronic": true, "predictions": [{"category": "laptops", "likelihood": 0.8}, '
        '{"category": "tablets", "likelihood": 0.15}]}\n'
        "Rules: at most 3 predictions, most likely first; each likelihood is a number from 0 to 1 "
        "(your own estimate); use only slugs from the list. If no electronic item is visible, answer "
        '{"is_electronic": false, "predictions": []}.'
    )


def classify(image: bytes, content_type: str, categories: dict[str, str]) -> Prediction:
    settings = get_settings()
    if not settings.nvidia_vision_configured:
        return Prediction(provider="none", model_version=None, status="unavailable")

    data_url = f"data:{content_type};base64,{base64.b64encode(image).decode()}"
    try:
        result = nvidia.chat(
            [{"role": "user", "content": [
                {"type": "text", "text": _prompt(categories)},
                {"type": "image_url", "image_url": {"url": data_url}},
            ]}],
            model=settings.NVIDIA_VISION_MODEL,
            # Reasoning models think before answering; too small a budget yields an empty reply.
            max_tokens=1500,
            temperature=0.1,
        )
    except nvidia.NvidiaUnavailable as exc:
        return Prediction(provider="nvidia", model_version=settings.NVIDIA_VISION_MODEL, status="error", error=str(exc))

    parsed = nvidia.extract_json_object(result.text, required_key="predictions")
    base = {"provider": "nvidia", "model_version": result.model, "latency_ms": result.latency_ms}
    if parsed is None:
        logger.warning("Unparseable classifier reply", extra={"model": result.model, "reply_start": result.text[:200]})
        return Prediction(**base, status="error", error="unparseable_response")
    if parsed.get("is_electronic") is False:
        return Prediction(**base, status="low_confidence", error="not_electronic")

    seen: set[str] = set()
    top: list[Candidate] = []
    for p in parsed.get("predictions") or []:
        if not isinstance(p, dict):
            continue
        cat = str(p.get("category", "")).strip()
        try:
            likelihood = float(p.get("likelihood", 0))
        except (TypeError, ValueError):
            continue
        if cat in categories and cat not in seen and 0 <= likelihood <= 1:
            seen.add(cat)
            top.append(Candidate(cat, round(likelihood, 3)))
    top.sort(key=lambda c: c.likelihood, reverse=True)
    top = top[:3]
    if not top:
        return Prediction(**base, status="error", error="no_valid_category")
    status = "ok" if top[0].likelihood >= settings.EWASTE_CONFIDENCE_THRESHOLD else "low_confidence"
    return Prediction(**base, status=status, top=top)
