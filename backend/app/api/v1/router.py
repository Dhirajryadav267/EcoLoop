from fastapi import APIRouter

from app.api.v1 import admin, ai, auth, ewaste, feed, food, health, history, notifications, organizations, profiles, reviews

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profiles.router)
api_router.include_router(organizations.router)
# Before food/ewaste: their generic /{step} action routes would otherwise catch /reviews.
api_router.include_router(reviews.router)
api_router.include_router(food.router)
api_router.include_router(ewaste.router)
api_router.include_router(ai.router)
api_router.include_router(notifications.router)
api_router.include_router(admin.router)
api_router.include_router(feed.router)
api_router.include_router(history.router)
