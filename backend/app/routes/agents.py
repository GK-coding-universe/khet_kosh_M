from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.security import get_current_active_user, require_roles
from app.database import get_db
from app.models.user import Agent, User, UserRole
from app.schemas.agent import AgentResponse, AgentUpdateRequest

router = APIRouter(prefix="/agents", tags=["Village Agents"])


@router.get("/me", response_model=AgentResponse)
def get_my_agent_profile(current_user: User = Depends(require_roles(UserRole.AGENT.value))):
    if not current_user.agent_profile:
        raise HTTPException(status_code=404, detail="Agent profile not found.")
    return current_user.agent_profile


@router.patch("/me", response_model=AgentResponse)
def update_my_agent_profile(
    payload: AgentUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.AGENT.value)),
):
    agent = current_user.agent_profile
    if not agent:
        raise HTTPException(status_code=404, detail="Agent profile not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(agent, field, value)
    if payload.full_name:
        current_user.full_name = payload.full_name
    db.commit()
    db.refresh(agent)
    return agent


@router.get("", response_model=list[AgentResponse])
def list_agents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if current_user.role not in {UserRole.ADMIN.value, UserRole.AGENT.value}:
        raise HTTPException(status_code=403, detail="Restricted to agents and administrators.")
    return db.query(Agent).order_by(Agent.id.desc()).all()
