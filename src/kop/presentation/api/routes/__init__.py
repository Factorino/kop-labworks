from fastapi import APIRouter

from kop.presentation.api.routes.admin.channels import router as admin_channels_router
from kop.presentation.api.routes.admin.delivery import router as admin_delivery_router
from kop.presentation.api.routes.admin.events import router as admin_events_router
from kop.presentation.api.routes.admin.media import router as admin_media_router
from kop.presentation.api.routes.admin.posts import router as admin_posts_router
from kop.presentation.api.routes.admin.users import router as admin_users_router
from kop.presentation.api.routes.auth import login_router as auth_login_router
from kop.presentation.api.routes.auth import router as auth_router
from kop.presentation.api.routes.health import router as health_router
from kop.presentation.api.routes.public.media import router as public_media_router
from kop.presentation.api.routes.public.posts import router as public_posts_router
from kop.presentation.api.routes.root import router as root_router


__all__: list[str] = ["router"]


router = APIRouter()
router.include_router(root_router)
router.include_router(health_router)
router.include_router(auth_login_router)
router.include_router(auth_router)
router.include_router(admin_users_router)
router.include_router(admin_posts_router)
router.include_router(admin_media_router)
router.include_router(admin_channels_router)
router.include_router(admin_delivery_router)
router.include_router(admin_events_router)
router.include_router(public_posts_router)
router.include_router(public_media_router)
