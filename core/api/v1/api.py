from fastapi import APIRouter
from core.api.v1.endpoints import auth, users, scope, chat, workflow, settings, system, projects, investigations

api_router = APIRouter()

api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(investigations.router, prefix="/investigations", tags=["investigations"])
api_router.include_router(scope.router, prefix="/scope", tags=["scope"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(workflow.router, prefix="/workflow", tags=["workflow"])
api_router.include_router(settings.router, prefix="/settings", tags=["settings"])
api_router.include_router(system.router, tags=["system"])
