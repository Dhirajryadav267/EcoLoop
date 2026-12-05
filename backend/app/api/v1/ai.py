from __future__ import annotations

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_onboarded_user, require_roles
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import utcnow
from app.db.session import get_db
from app.models.enums import Role
from app.models.ewaste import AiPredictionLog
from app.models.food import FoodCategoryRow
from app.models.identity import User
from app.services import ai_assist, rate_limit
from app.services import ewaste as ewaste_service
from app.services import food as food_service

router = APIRouter(tags=["ai"])


class ListingAssistIn(BaseModel):
    text: str = Field(min_length=10, max_length=2000)


class ListingAssistOut(BaseModel):
    source: Literal["ai", "rules"]
    title: str | None
    description: str | None
    category: str | None
    diet: str | None
    quantity: float | None
    quantity_unit: str | None
    missing: list[str]
    questions: list[str]
    notice: str | None
    disclaimer: str = "Suggestions only, based on your text. Check every field. Times, storage and safety details are never filled in for you."


@router.post("/ai/food-listing", response_model=ListingAssistOut, summary="Turn a free-text description into listing suggestions")
def food_listing(body: ListingAssistIn, user: User = Depends(require_roles(Role.FOOD_DONOR)), db: Session = Depends(get_db)) -> ListingAssistOut:
    rate_limit.hit(db, f"ai:listing:{user.id}", limit=20, window_seconds=3600)
    cats = {r.slug: r.label for r in db.scalars(select(FoodCategoryRow).where(FoodCategoryRow.is_active.is_(True)))}
    s = ai_assist.food_listing(db, user.id, body.text, cats)
    return ListingAssistOut(source=s.source, title=s.title, description=s.description, category=s.category, diet=s.diet,  # type: ignore[arg-type]
                            quantity=s.quantity, quantity_unit=s.quantity_unit, missing=s.missing, questions=s.questions, notice=s.notice)


class GuideOut(BaseModel):
    category: str
    why_recycle: str
    before_pickup: list[str]
    general: list[str]
    note: str


@router.get("/ewaste/guide/{slug}", response_model=GuideOut, tags=["ewaste"], summary="How to prepare an item for collection")
def guide(slug: str) -> GuideOut:
    g = ai_assist.ewaste_guide(slug)
    if g is None:
        raise AppError(404, "not_found", "No guide for that category.")
    return GuideOut(**g)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1000)


class AssistantIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=10)

    @field_validator("messages")
    @classmethod
    def _last_is_user(cls, v: list[ChatMessage]) -> list[ChatMessage]:
        if v[-1].role != "user":
            raise ValueError("The last message must be from the user.")
        return v


class AssistantOut(BaseModel):
    answer: str
    source: Literal["ai", "faq"]


@router.post("/ai/assistant", response_model=AssistantOut, summary="Ask the EcoLoop assistant (no access to personal data)")
def assistant(body: AssistantIn, user: User = Depends(get_onboarded_user), db: Session = Depends(get_db)) -> AssistantOut:
    rate_limit.hit(db, f"ai:assistant:{user.id}", limit=30, window_seconds=3600)
    food = food_service.summary(db)
    ew = ewaste_service.summary(db)
    facts = (f"{food.completed_donations} food donations completed, {food.open_donations} open now; "
             f"{ew.completed_collections} e-waste collections completed, {ew.recycled_weight_kg} kg recycled.")
    reply = ai_assist.assistant(db, user.id, [m.model_dump() for m in body.messages], facts)
    return AssistantOut(answer=reply.answer, source=reply.source)  # type: ignore[arg-type]


class TaskStats(BaseModel):
    task: str
    status: str
    count: int
    avg_latency_ms: float | None


class AiStatusOut(BaseModel):
    text_model: str | None
    vision_model: str | None
    text_configured: bool
    vision_configured: bool
    confidence_threshold: float
    window_days: int
    stats: list[TaskStats]


@router.get("/admin/ai/status", response_model=AiStatusOut, tags=["admin"], summary="AI configuration and recent call statistics")
def ai_status(_admin: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db),
              settings: Settings = Depends(get_settings)) -> AiStatusOut:
    since = utcnow() - timedelta(days=7)
    rows = db.execute(
        select(AiPredictionLog.task, AiPredictionLog.status, func.count(), func.avg(AiPredictionLog.latency_ms))
        .where(AiPredictionLog.created_at >= since).group_by(AiPredictionLog.task, AiPredictionLog.status)
        .order_by(AiPredictionLog.task, AiPredictionLog.status)
    ).all()
    return AiStatusOut(
        text_model=settings.NVIDIA_MODEL or None, vision_model=settings.NVIDIA_VISION_MODEL or None,
        text_configured=settings.nvidia_configured, vision_configured=settings.nvidia_vision_configured,
        confidence_threshold=settings.EWASTE_CONFIDENCE_THRESHOLD, window_days=7,
        stats=[TaskStats(task=t, status=s, count=int(c), avg_latency_ms=round(float(a), 1) if a is not None else None) for t, s, c, a in rows],
    )
