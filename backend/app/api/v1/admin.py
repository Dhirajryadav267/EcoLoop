"""Administration: overview, users, workflow monitoring, audit log, categories, settings."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_client, require_roles
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import as_utc, utcnow
from app.db.session import get_db
from app.models.enums import Role
from app.models.ewaste import EwasteCategoryRow, EwasteRequest
from app.models.food import FoodCategoryRow, FoodDonation, ImpactRecord
from app.models.identity import Profile, User, UserRole
from app.models.organization import Organization
from app.models.system import AuditLog, SystemSetting
from app.schemas.ewaste import EwasteRequestList
from app.schemas.food import DonationList
from app.services import accounts, ai_assist, audit, nvidia
from app.services import ewaste as ewaste_service
from app.services import food as food_service
from app.services.auth import Client, load_user, revoke_all_sessions
from app.services.notifications import notify

router = APIRouter(prefix="/admin", tags=["admin"])
Admin = Depends(require_roles(Role.ADMIN))


# --- Overview ------------------------------------------------------------------------------
class DayPoint(BaseModel):
    date: date
    food_completed: int
    ewaste_completed: int
    new_users: int


class Overview(BaseModel):
    users_total: int
    users_by_role: dict[str, int]
    users_disabled: int
    organizations: dict[str, int]
    donations_by_status: dict[str, int]
    ewaste_by_status: dict[str, int]
    food: Any
    ewaste: Any
    series: list[DayPoint]


def _daily(db: Session, column: Any, *where: Any, days: int) -> dict[date, int]:
    """Count rows per UTC day. Bucketed in Python: portable across databases
    and cheap for a 30-day window."""
    since = utcnow() - timedelta(days=days)
    out: dict[date, int] = {}
    for (ts,) in db.execute(select(column).where(column >= since, *where)).all():
        key = as_utc(ts).date()
        out[key] = out.get(key, 0) + 1
    return out


@router.get("/overview", response_model=Overview)
def overview(_admin: User = Admin, db: Session = Depends(get_db)) -> Overview:
    food_service.expire_due(db)
    by_role = dict(db.execute(select(UserRole.role, func.count()).group_by(UserRole.role)).all())
    orgs = {f"{k}_{s}": int(n) for k, s, n in db.execute(
        select(Organization.kind, Organization.verification_status, func.count()).group_by(Organization.kind, Organization.verification_status)).all()}
    days = 30
    food_days = _daily(db, ImpactRecord.completed_at, ImpactRecord.module == "food", days=days)
    ew_days = _daily(db, ImpactRecord.completed_at, ImpactRecord.module == "ewaste", days=days)
    user_days = _daily(db, User.created_at, days=days)
    today = utcnow().date()
    series = [DayPoint(date=d, food_completed=food_days.get(d, 0), ewaste_completed=ew_days.get(d, 0), new_users=user_days.get(d, 0))
              for d in (today - timedelta(days=i) for i in range(days - 1, -1, -1))]
    return Overview(
        users_total=int(db.scalar(select(func.count()).select_from(User)) or 0),
        users_by_role={k: int(v) for k, v in by_role.items()},
        users_disabled=int(db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(False))) or 0),
        organizations=orgs,
        donations_by_status={k: int(v) for k, v in db.execute(select(FoodDonation.status, func.count()).group_by(FoodDonation.status)).all()},
        ewaste_by_status={k: int(v) for k, v in db.execute(select(EwasteRequest.status, func.count()).group_by(EwasteRequest.status)).all()},
        food=food_service.summary(db).model_dump(), ewaste=ewaste_service.summary(db).model_dump(), series=series,
    )


class SummaryOut(BaseModel):
    summary: str
    source: Literal["ai", "rules"]


@router.post("/ai/summary", response_model=SummaryOut, summary="Plain-language summary of aggregate figures (no personal data)")
def ai_summary(admin: User = Admin, db: Session = Depends(get_db)) -> SummaryOut:
    o = overview(admin, db)
    week = o.series[-7:]
    facts = {
        "users_total": o.users_total, "users_by_role": o.users_by_role,
        "organizations": o.organizations, "donations_by_status": o.donations_by_status,
        "ewaste_by_status": o.ewaste_by_status,
        "food_completed_last_7_days": sum(p.food_completed for p in week),
        "ewaste_completed_last_7_days": sum(p.ewaste_completed for p in week),
        "new_users_last_7_days": sum(p.new_users for p in week),
        "estimated_meals_total": o.food["estimated_meals"], "ewaste_kg_recycled_total": o.ewaste["recycled_weight_kg"],
    }
    pending = sum(v for k, v in o.organizations.items() if k.endswith("_pending"))
    rules = (f"{o.users_total} users. {facts['new_users_last_7_days']} joined in the last 7 days. "
             f"{facts['food_completed_last_7_days']} food donations and {facts['ewaste_completed_last_7_days']} e-waste collections "
             f"were completed this week. {pending} organization(s) are waiting for verification.")
    settings = get_settings()
    if not settings.nvidia_configured:
        return SummaryOut(summary=rules, source="rules")
    prompt = ("Write 3 to 5 short bullet points for a platform administrator summarising these aggregate figures. "
              "Point out anything needing attention (for example pending verifications or expired donations). "
              "Use only these numbers; don't invent trends or causes.\n" + str(facts))
    try:
        res = nvidia.chat([{"role": "user", "content": prompt}], model=settings.NVIDIA_MODEL, max_tokens=400, temperature=0.2)
    except nvidia.NvidiaUnavailable as exc:
        ai_assist._log(db, admin.id, "admin_summary", "nvidia", settings.NVIDIA_MODEL, "error", error=str(exc))
        return SummaryOut(summary=rules, source="rules")
    ai_assist._log(db, admin.id, "admin_summary", "nvidia", res.model, "ok", res.latency_ms)
    return SummaryOut(summary=res.text.strip()[:2000] or rules, source="ai" if res.text.strip() else "rules")


# --- Users -------------------------------------------------------------------------------------
class AdminOrg(BaseModel):
    id: uuid.UUID
    name: str
    kind: str


class AdminUser(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    roles: list[str]
    is_active: bool
    email_verified: bool
    onboarding_completed: bool
    google_linked: bool
    created_at: datetime
    last_login_at: datetime | None
    deleted_at: datetime | None = None
    deleted_by_self: bool = False
    purge_on: datetime | None = None
    organizations: list[AdminOrg] = Field(default_factory=list)


class AdminUserList(BaseModel):
    items: list[AdminUser]
    total: int


def _admin_user(u: User) -> AdminUser:
    return AdminUser(id=u.id, email=u.email, name=u.profile.full_name if u.profile else "", roles=sorted(u.role_set),
                     is_active=u.is_active, email_verified=u.email_verified, onboarding_completed=u.onboarding_completed,
                     google_linked=any(a.provider == "google" for a in u.oauth_accounts), created_at=u.created_at,
                     last_login_at=u.last_login_at, deleted_at=u.deleted_at, deleted_by_self=u.deleted_by_self,
                     purge_on=accounts.purge_date(u),
                     organizations=[AdminOrg(id=o.id, name=o.name, kind=o.kind) for o in u.organizations])


@router.get("/users", response_model=AdminUserList)
def list_users(q: str | None = Query(default=None, max_length=100), role: Role | None = None, active: bool | None = None,
               deleted: bool | None = None,
               offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=200),
               _admin: User = Admin, db: Session = Depends(get_db)) -> AdminUserList:
    accounts.purge_due(db)
    stmt = select(User).outerjoin(Profile, Profile.user_id == User.id)
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(Profile.full_name).like(like)))
    if role:
        stmt = stmt.where(User.id.in_(select(UserRole.user_id).where(UserRole.role == role.value)))
    if active is not None:
        stmt = stmt.where(User.is_active.is_(active))
    if deleted is not None:
        stmt = stmt.where(User.deleted_at.is_not(None) if deleted else User.deleted_at.is_(None))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(stmt.options(selectinload(User.roles), selectinload(User.profile), selectinload(User.oauth_accounts),
                                      selectinload(User.organizations))
                      .order_by(User.created_at.desc()).offset(offset).limit(limit)).all()
    return AdminUserList(items=[_admin_user(u) for u in rows], total=total)


class StatusChange(BaseModel):
    active: bool
    reason: str | None = Field(default=None, max_length=300)


@router.post("/users/{user_id}/status", response_model=AdminUser, summary="Disable (signs out everywhere) or re-enable an account")
def set_status(user_id: uuid.UUID, body: StatusChange, admin: User = Admin, db: Session = Depends(get_db),
               client: Client = Depends(get_client)) -> AdminUser:
    if user_id == admin.id:
        raise AppError(422, "cannot_change_self", "You can't disable your own account.")
    u = load_user(db, user_id)
    if u is None:
        raise AppError(404, "not_found", "User not found.")
    u.is_active = body.active
    if not body.active:
        revoke_all_sessions(db, u.id)
    audit.record(db, "admin.user_enabled" if body.active else "admin.user_disabled", actor_id=admin.id, entity_type="user",
                 entity_id=u.id, details={"reason": body.reason}, ip=client.ip)
    db.commit()
    return _admin_user(load_user(db, user_id))  # type: ignore[arg-type]


class DeleteRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


@router.post("/users/{user_id}/delete", response_model=AdminUser, summary="Delete an account (restorable for 30 days)")
def delete_user(user_id: uuid.UUID, body: DeleteRequest, admin: User = Admin, db: Session = Depends(get_db),
                client: Client = Depends(get_client)) -> AdminUser:
    if user_id == admin.id:
        raise AppError(422, "cannot_change_self", "You can't delete your own account.")
    u = load_user(db, user_id)
    if u is None:
        raise AppError(404, "not_found", "User not found.")
    accounts.soft_delete(db, u, admin.id, by_self=False, reason=body.reason, ip=client.ip)
    db.commit()
    return _admin_user(load_user(db, user_id))  # type: ignore[arg-type]


@router.post("/users/{user_id}/restore", response_model=AdminUser, summary="Restore an account deleted in the last 30 days")
def restore_user(user_id: uuid.UUID, admin: User = Admin, db: Session = Depends(get_db),
                 client: Client = Depends(get_client)) -> AdminUser:
    u = load_user(db, user_id)
    if u is None:
        raise AppError(404, "not_found", "User not found (it may have been permanently erased).")
    accounts.restore(db, u, admin.id, client.ip)
    notify(db, [u.id], "account.restored", "Your EcoLoop account was restored", "You can sign in again.", "/dashboard")
    db.commit()
    return _admin_user(load_user(db, user_id))  # type: ignore[arg-type]


class RoleChange(BaseModel):
    add: list[Role] = Field(default_factory=list)
    remove: list[Role] = Field(default_factory=list)


@router.post("/users/{user_id}/roles", response_model=AdminUser)
def change_roles(user_id: uuid.UUID, body: RoleChange, admin: User = Admin, db: Session = Depends(get_db),
                 client: Client = Depends(get_client)) -> AdminUser:
    if user_id == admin.id and Role.ADMIN in body.remove:
        raise AppError(422, "cannot_change_self", "You can't remove your own administrator role.")
    u = load_user(db, user_id)
    if u is None:
        raise AppError(404, "not_found", "User not found.")
    current = u.role_set
    for role in body.add:
        if role not in current:
            u.roles.append(UserRole(role=role.value, granted_by_id=admin.id))
    for r in list(u.roles):
        if Role(r.role) in body.remove:
            u.roles.remove(r)
    if Role.ADMIN in body.add and Role.ADMIN not in current:
        u.onboarding_completed = True
    audit.record(db, "admin.roles_changed", actor_id=admin.id, entity_type="user", entity_id=u.id,
                 details={"add": [r.value for r in body.add], "remove": [r.value for r in body.remove]}, ip=client.ip)
    if body.add or body.remove:
        notify(db, [u.id], "account.roles_changed", "Your EcoLoop roles were updated",
               f"Your roles are now: {', '.join(sorted({*current, *body.add} - set(body.remove))) or 'none'}.", "/dashboard")
    db.commit()
    return _admin_user(load_user(db, user_id))  # type: ignore[arg-type]


# --- Workflow monitoring ------------------------------------------------------------------------
@router.get("/food/donations", response_model=DonationList)
def all_donations(status: str | None = None, limit: int = Query(default=50, ge=1, le=200), admin: User = Admin,
                  db: Session = Depends(get_db)) -> DonationList:
    food_service.expire_due(db)
    stmt = select(FoodDonation).options(selectinload(FoodDonation.requests), selectinload(FoodDonation.pickup))
    if status:
        stmt = stmt.where(FoodDonation.status == status)
    rows = db.scalars(stmt.order_by(FoodDonation.created_at.desc()).limit(limit)).all()
    viewer = food_service.Viewer(admin, "admin", None)
    items = [food_service.to_out(db, d, viewer, photo_url=False, detail=False) for d in rows]
    return DonationList(items=items, total=len(items))


@router.get("/ewaste/requests", response_model=EwasteRequestList)
def all_ewaste(status: str | None = None, limit: int = Query(default=50, ge=1, le=200), _admin: User = Admin,
               db: Session = Depends(get_db)) -> EwasteRequestList:
    stmt = select(EwasteRequest).options(selectinload(EwasteRequest.items), selectinload(EwasteRequest.pickup))
    if status:
        stmt = stmt.where(EwasteRequest.status == status)
    rows = db.scalars(stmt.order_by(EwasteRequest.created_at.desc()).limit(limit)).all()
    items = [ewaste_service.to_out(db, r, "admin", with_timeline=False) for r in rows]
    return EwasteRequestList(items=items, total=len(items))


# --- Audit log -----------------------------------------------------------------------------------
class AuditEntry(BaseModel):
    id: uuid.UUID
    at: datetime
    action: str
    actor_email: str | None
    entity_type: str | None
    entity_id: str | None
    details: dict[str, Any] | None
    ip_address: str | None


class AuditPage(BaseModel):
    items: list[AuditEntry]
    next_before: datetime | None


@router.get("/audit", response_model=AuditPage)
def audit_log(action: str | None = Query(default=None, max_length=100), actor: str | None = Query(default=None, max_length=320),
              entity_type: str | None = None, entity_id: str | None = None, before: datetime | None = None,
              limit: int = Query(default=50, ge=1, le=200), _admin: User = Admin, db: Session = Depends(get_db)) -> AuditPage:
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_user_id)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    if actor:
        stmt = stmt.where(func.lower(User.email).like(f"%{actor.lower()}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if before:
        stmt = stmt.where(AuditLog.created_at < before)
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit + 1)).all()
    page = rows[:limit]
    items = [AuditEntry(id=a.id, at=a.created_at, action=a.action, actor_email=email, entity_type=a.entity_type,
                        entity_id=a.entity_id, details=a.details, ip_address=a.ip_address) for a, email in page]
    return AuditPage(items=items, next_before=page[-1][0].created_at if len(rows) > limit else None)


# --- Categories ----------------------------------------------------------------------------------
class CategoryAdmin(BaseModel):
    slug: str
    label: str
    is_active: bool
    sort_order: int
    description: str | None = None


class CategoryCreate(BaseModel):
    slug: str = Field(pattern=r"^[a-z][a-z0-9_]{1,38}$")
    label: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class CategoryUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=80)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)
    description: str | None = Field(default=None, max_length=500)


def _cat_model(module: str) -> type[FoodCategoryRow] | type[EwasteCategoryRow]:
    if module == "food":
        return FoodCategoryRow
    if module == "ewaste":
        return EwasteCategoryRow
    raise AppError(404, "not_found", "Unknown category list.")


def _cat_out(row: Any) -> CategoryAdmin:
    return CategoryAdmin(slug=row.slug, label=row.label, is_active=row.is_active, sort_order=row.sort_order,
                         description=getattr(row, "description", None))


@router.get("/categories/{module}", response_model=list[CategoryAdmin])
def list_categories(module: str, _admin: User = Admin, db: Session = Depends(get_db)) -> list[CategoryAdmin]:
    model = _cat_model(module)
    return [_cat_out(r) for r in db.scalars(select(model).order_by(model.sort_order))]


@router.post("/categories/{module}", response_model=CategoryAdmin, status_code=201)
def create_category(module: str, body: CategoryCreate, admin: User = Admin, db: Session = Depends(get_db),
                    client: Client = Depends(get_client)) -> CategoryAdmin:
    model = _cat_model(module)
    if db.get(model, body.slug) is not None:
        raise AppError(409, "exists", "A category with that slug already exists.")
    order = int(db.scalar(select(func.coalesce(func.max(model.sort_order), 0))) or 0) + 1
    row = model(slug=body.slug, label=body.label, is_active=True, sort_order=order)
    if module == "ewaste":
        row.description = body.description  # type: ignore[union-attr]
    db.add(row)
    audit.record(db, "admin.category_created", actor_id=admin.id, entity_type=f"{module}_category", entity_id=body.slug, ip=client.ip)
    db.commit()
    return _cat_out(row)


@router.patch("/categories/{module}/{slug}", response_model=CategoryAdmin)
def update_category(module: str, slug: str, body: CategoryUpdate, admin: User = Admin, db: Session = Depends(get_db),
                    client: Client = Depends(get_client)) -> CategoryAdmin:
    model = _cat_model(module)
    row = db.get(model, slug)
    if row is None:
        raise AppError(404, "not_found", "Category not found.")
    changes = body.model_dump(exclude_unset=True)
    if module != "ewaste":
        changes.pop("description", None)
    for k, v in changes.items():
        if v is not None or k == "description":
            setattr(row, k, v)
    audit.record(db, "admin.category_updated", actor_id=admin.id, entity_type=f"{module}_category", entity_id=slug,
                 details={"fields": sorted(changes)}, ip=client.ip)
    db.commit()
    return _cat_out(row)


# --- Settings --------------------------------------------------------------------------------------
SETTINGS: dict[str, dict[str, float]] = {
    "food_matching_weights": food_service.DEFAULT_WEIGHTS,
    "ewaste_matching_weights": ewaste_service.DEFAULT_WEIGHTS,
}


class WeightsIn(BaseModel):
    value: dict[str, float]

    @field_validator("value")
    @classmethod
    def _range(cls, v: dict[str, float]) -> dict[str, float]:
        if any(not 0 <= x <= 10 for x in v.values()) or sum(v.values()) <= 0:
            raise ValueError("Weights must be between 0 and 10 and not all zero.")
        return v


class SettingOut(BaseModel):
    key: str
    value: dict[str, float]
    default: dict[str, float]
    updated_at: datetime | None


@router.get("/settings", response_model=list[SettingOut])
def list_settings(_admin: User = Admin, db: Session = Depends(get_db)) -> list[SettingOut]:
    out = []
    for key, default in SETTINGS.items():
        row = db.get(SystemSetting, key)
        out.append(SettingOut(key=key, value=row.value if row else default, default=default, updated_at=row.updated_at if row else None))
    return out


@router.put("/settings/{key}", response_model=SettingOut)
def put_setting(key: str, body: WeightsIn, admin: User = Admin, db: Session = Depends(get_db),
                client: Client = Depends(get_client)) -> SettingOut:
    if key not in SETTINGS:
        raise AppError(404, "not_found", "Unknown setting.")
    default = SETTINGS[key]
    if set(body.value) != set(default):
        raise AppError(422, "invalid_setting", f"Provide exactly these weights: {', '.join(default)}.")
    row = db.get(SystemSetting, key) or SystemSetting(key=key, value=body.value)
    row.value, row.updated_by_id = body.value, admin.id
    db.add(row)
    audit.record(db, "admin.setting_changed", actor_id=admin.id, entity_type="setting", entity_id=key, details={"value": body.value}, ip=client.ip)
    db.commit()
    return SettingOut(key=key, value=row.value, default=default, updated_at=row.updated_at)

