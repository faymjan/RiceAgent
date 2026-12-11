from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.agent_workspace import AgentWorkspaceContextResponse
from app.services import agent_workspace_service, auth_context_service

router = APIRouter(prefix="/agent/workspace")


@router.get("/context", response_model=AgentWorkspaceContextResponse)
def get_agent_workspace_context(
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> AgentWorkspaceContextResponse:
    return agent_workspace_service.build_workspace_context(
        current_user=current_user, db=db, farm_id=farm_id, field_id=field_id, season_id=season_id,
    )
