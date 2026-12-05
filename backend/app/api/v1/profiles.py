from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_client, get_current_user
from app.db.session import get_db
from app.models.identity import Profile, User
from app.schemas.auth import MeResponse
from app.schemas.profile import ProfileUpdate
from app.services import audit
from app.services.auth import Client, load_user, to_me

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.patch("/me", response_model=MeResponse, summary="Update your own profile")
def update_my_profile(
    body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db),
    client: Client = Depends(get_client),
) -> MeResponse:
    # Only the caller's own profile can be changed here: there is no ID to tamper with.
    profile = user.profile or Profile(user_id=user.id, full_name="")
    if user.profile is None:
        db.add(profile)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("full_name") is None:
        changes.pop("full_name", None)  # name can be changed but not blanked
    for field, value in changes.items():
        setattr(profile, field, value)
    audit.record(db, "profile.updated", actor_id=user.id, entity_type="user", entity_id=user.id,
                 details={"fields": sorted(changes)}, ip=client.ip)
    db.commit()
    return to_me(load_user(db, user.id))  # type: ignore[arg-type]
