from fastapi import APIRouter

from . import (
    admin_accounts,
    admin_chat,
    admin_cron,
    admin_feeds,
    admin_editorial_runs,
    admin_indexing,
    admin_llm,
    admin_llm_routes,
    admin_mcp,
    admin_messages,
    admin_posts,
    admin_soul,
    admin_skills,
    admin_usage,
    admin_workspace_approvals,
    health,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(admin_accounts.router)
api_v1_router.include_router(admin_messages.router)
api_v1_router.include_router(admin_llm.router)
api_v1_router.include_router(admin_llm_routes.router)
api_v1_router.include_router(admin_feeds.router)
api_v1_router.include_router(admin_editorial_runs.router)
api_v1_router.include_router(admin_mcp.router)
api_v1_router.include_router(admin_posts.router)
api_v1_router.include_router(admin_usage.router)
api_v1_router.include_router(admin_chat.router)
api_v1_router.include_router(admin_cron.router)
api_v1_router.include_router(admin_soul.router)
api_v1_router.include_router(admin_skills.router)
api_v1_router.include_router(admin_indexing.router)
api_v1_router.include_router(admin_workspace_approvals.router)
