"""Import every model here so Alembic autogenerate and ``Base.metadata`` see them."""

from app.models.auth_support import PasswordResetToken, RateLimitBucket
from app.models.identity import OAuthAccount, Profile, RefreshToken, User, UserRole
from app.models.system import AuditLog, SystemSetting

__all__ = [
    "AuditLog",
    "OAuthAccount",
    "PasswordResetToken",
    "Profile",
    "RateLimitBucket",
    "RefreshToken",
    "SystemSetting",
    "User",
    "UserRole",
]
