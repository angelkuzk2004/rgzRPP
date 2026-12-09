from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LeaveRequestCreate(BaseModel):
    employee_name: str = Field(min_length=1, max_length=255)
    start_date: datetime
    end_date: datetime
    days_count: int = Field(gt=0)
    leave_type: str = Field(min_length=1, max_length=100)
    reason: str | None = Field(default=None, max_length=500)


class ActionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=500)
    reject_reason: str | None = Field(default=None, max_length=500)


class LeaveRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    status: str
    created_at: datetime
    updated_at: datetime
    employee_name: str
    start_date: datetime
    end_date: datetime
    days_count: int
    leave_type: str
    reason: str | None = None
    hr_approved: bool
    accounting_approved: bool
    reject_reason: str | None = None


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: str
    from_status: str | None
    to_status: str
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime


class ListOut(BaseModel):
    items: list[LeaveRequestOut]
    total: int


class ActionsOut(BaseModel):
    actions: list[str]
