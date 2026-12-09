from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, Header, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_session
from app.errors import EntityNotFoundError, ForbiddenActionError
from app.models import LeaveRequest, LeaveRequestHistory, generate_number
from app.schemas import (
    ActionRequest,
    ActionsOut,
    HistoryOut,
    LeaveRequestCreate,
    LeaveRequestOut,
    ListOut,
)
from app.states import get_state

router = APIRouter(tags=["leave-requests"])


def _get_entity(session: Session, request_id: uuid.UUID, lock: bool = False) -> LeaveRequest:
    stmt = select(LeaveRequest).where(LeaveRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update()
    entity = session.execute(stmt).scalar_one_or_none()
    if entity is None:
        raise EntityNotFoundError(f"Leave request {request_id} not found")
    return entity


@router.post("/leave-requests", status_code=201, response_model=LeaveRequestOut)
def create_leave_request(
    payload: LeaveRequestCreate,
    session: Session = Depends(get_session),
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
):
    if x_role != "employee":
        raise ForbiddenActionError(f"Role '{x_role}' cannot create leave requests")

    entity = LeaveRequest(
        number=generate_number(),
        status="draft",
        employee_name=payload.employee_name,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days_count=payload.days_count,
        leave_type=payload.leave_type,
        reason=payload.reason,
    )
    session.add(entity)
    session.flush()

    session.add(
        LeaveRequestHistory(
            leave_request_id=entity.id,
            action="create",
            from_status=None,
            to_status="draft",
            actor_role=x_role,
            actor=x_actor,
            comment=None,
        )
    )
    session.commit()
    session.refresh(entity)
    return entity


@router.get("/leave-requests", response_model=ListOut)
def list_leave_requests(
    status: list[str] | None = Query(default=None),
    employee_name: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    conditions = []
    if status:
        conditions.append(LeaveRequest.status.in_(status))
    if employee_name:
        conditions.append(LeaveRequest.employee_name.ilike(f"%{employee_name}%"))

    stmt = select(LeaveRequest)
    count_stmt = select(func.count()).select_from(LeaveRequest)
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    stmt = stmt.order_by(LeaveRequest.created_at.desc()).limit(limit).offset(offset)
    items = session.execute(stmt).scalars().all()
    total = session.execute(count_stmt).scalar_one()
    return ListOut(items=items, total=total)


@router.get("/leave-requests/{request_id}", response_model=LeaveRequestOut)
def get_leave_request(request_id: uuid.UUID, session: Session = Depends(get_session)):
    return _get_entity(session, request_id)


@router.get("/leave-requests/{request_id}/actions", response_model=ActionsOut)
def list_actions(
    request_id: uuid.UUID,
    session: Session = Depends(get_session),
    x_role: str = Header(..., alias="X-Role"),
):
    entity = _get_entity(session, request_id)
    state = get_state(entity.status)
    return ActionsOut(actions=state.list_actions(x_role))


@router.post("/leave-requests/{request_id}/actions/{action_code}", response_model=LeaveRequestOut)
def perform_action(
    request_id: uuid.UUID,
    action_code: str,
    payload: ActionRequest | None = Body(default=None),
    session: Session = Depends(get_session),
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
):
    body = (payload or ActionRequest()).model_dump()

    entity = _get_entity(session, request_id, lock=True)
    state = get_state(entity.status)
    action = state.get_action(action_code, x_role, entity, body)

    from_status = entity.status

    if action.effect is not None:
        action.effect(entity, body)

    if action.target_status is not None:
        entity.status = action.target_status

    entity.updated_at = datetime.now(UTC)

    session.add(
        LeaveRequestHistory(
            leave_request_id=entity.id,
            action=action_code,
            from_status=from_status,
            to_status=entity.status,
            actor_role=x_role,
            actor=x_actor,
            comment=(payload.comment if payload else None),
        )
    )
    session.commit()
    session.refresh(entity)
    return entity


@router.get("/leave-requests/{request_id}/history", response_model=list[HistoryOut])
def get_history(request_id: uuid.UUID, session: Session = Depends(get_session)):
    _get_entity(session, request_id)
    stmt = (
        select(LeaveRequestHistory)
        .where(LeaveRequestHistory.leave_request_id == request_id)
        .order_by(LeaveRequestHistory.occurred_at.asc())
    )
    return session.execute(stmt).scalars().all()
