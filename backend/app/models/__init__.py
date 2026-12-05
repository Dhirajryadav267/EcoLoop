"""Import every model here so Alembic autogenerate and ``Base.metadata`` see them."""

from app.models.ewaste import AiPredictionLog, EwasteCategoryRow, EwasteItem, EwastePickup, EwasteRequest
from app.models.files import StoredFile
from app.models.notification import Notification
from app.models.review import Review
from app.models.food import FoodCategoryRow, FoodDonation, FoodPickup, FoodRequest, ImpactRecord

from app.models.auth_support import EmailVerificationToken, PasswordResetToken, RateLimitBucket
from app.models.organization import GeocodeCache, Organization, VolunteerProfile
from app.models.identity import OAuthAccount, Profile, RefreshToken, User, UserRole
from app.models.system import AuditLog, SystemSetting

__all__ = [
    "Notification",
    "Review",
    "AiPredictionLog",
    "EwasteCategoryRow",
    "EwasteItem",
    "EwastePickup",
    "EwasteRequest",
    "FoodCategoryRow",
    "FoodDonation",
    "FoodPickup",
    "FoodRequest",
    "ImpactRecord",
    "StoredFile",
    "AuditLog",
    "EmailVerificationToken",
    "GeocodeCache",
    "Organization",
    "VolunteerProfile",
    "OAuthAccount",
    "PasswordResetToken",
    "Profile",
    "RateLimitBucket",
    "RefreshToken",
    "SystemSetting",
    "User",
    "UserRole",
]
