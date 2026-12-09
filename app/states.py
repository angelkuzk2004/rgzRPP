from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.errors import ConditionFailedError, ForbiddenActionError, InvalidTransitionError
from app.models import LeaveRequest

Effect = Callable[[LeaveRequest, dict], None]
Condition = Callable[[LeaveRequest, dict], bool]


@dataclass
class Action:
    code: str
    allowed_roles: set[str]
    target_status: str | None = None
    condition: Condition | None = None
    effect: Effect | None = None


@dataclass
class State:
    code: str
    actions: dict[str, Action] = field(default_factory=dict)

    def get_action(self, action_code: str, role: str, entity: LeaveRequest, body: dict) -> Action:
        action = self.actions.get(action_code)
        if action is None:
            raise InvalidTransitionError(
                f"Action '{action_code}' is not allowed in state '{self.code}'"
            )
        if role not in action.allowed_roles:
            raise ForbiddenActionError(
                f"Role '{role}' cannot perform action '{action_code}' in state '{self.code}'"
            )
        if action.condition is not None and not action.condition(entity, body):
            raise ConditionFailedError(f"Condition for action '{action_code}' not met")
        return action

    def list_actions(self, role: str) -> list[str]:
        return [code for code, action in self.actions.items() if role in action.allowed_roles]


# --- Условия и эффекты ---
def _submit_condition(entity: LeaveRequest, body: dict) -> bool:
    return entity.start_date > datetime.now(UTC)


def _manager_condition(entity: LeaveRequest, body: dict) -> bool:
    # Пример условия: руководитель может одобрить только отпуск до 14 дней
    return entity.days_count <= 14


def _set_hr_approved(entity: LeaveRequest, body: dict) -> None:
    entity.hr_approved = True


def _set_acc_approved(entity: LeaveRequest, body: dict) -> None:
    entity.accounting_approved = True


def _rework(entity: LeaveRequest, body: dict) -> None:
    entity.hr_approved = False
    entity.accounting_approved = False
    entity.reject_reason = None


# --- Классы состояний ---
class DraftState(State):
    def __init__(self):
        super().__init__(
            code="draft",
            actions={
                "submit": Action(
                    "submit",
                    {"employee"},
                    target_status="pending_manager",
                    condition=_submit_condition,
                ),
                "cancel": Action("cancel", {"employee"}, target_status="cancelled"),
            },
        )


class PendingManagerState(State):
    def __init__(self):
        super().__init__(
            code="pending_manager",
            actions={
                "approve_manager": Action(
                    "approve_manager",
                    {"manager"},
                    target_status="pending_hr",
                    condition=_manager_condition,
                ),
                "reject_manager": Action("reject_manager", {"manager"}, target_status="rejected"),
                "return_for_revision": Action(
                    "return_for_revision", {"manager"}, target_status="draft", effect=_rework
                ),
                "cancel": Action("cancel", {"employee"}, target_status="cancelled"),
            },
        )


class PendingHRState(State):
    def __init__(self):
        super().__init__(
            code="pending_hr",
            actions={
                "approve_hr": Action(
                    "approve_hr",
                    {"hr"},
                    target_status="pending_accounting",
                    effect=_set_hr_approved,
                ),
                "reject_hr": Action("reject_hr", {"hr"}, target_status="rejected"),
                "cancel": Action("cancel", {"employee"}, target_status="cancelled"),
            },
        )


class PendingAccountingState(State):
    def __init__(self):
        super().__init__(
            code="pending_accounting",
            actions={
                "approve_accounting": Action(
                    "approve_accounting",
                    {"accounting"},
                    target_status="approved",
                    effect=_set_acc_approved,
                ),
                "reject_accounting": Action(
                    "reject_accounting", {"accounting"}, target_status="rejected"
                ),
                "cancel": Action("cancel", {"employee"}, target_status="cancelled"),
            },
        )


class ApprovedState(State):
    def __init__(self):
        super().__init__(code="approved", actions={})


class RejectedState(State):
    def __init__(self):
        super().__init__(code="rejected", actions={})


class CancelledState(State):
    def __init__(self):
        super().__init__(code="cancelled", actions={})


STATES: dict[str, State] = {
    "draft": DraftState(),
    "pending_manager": PendingManagerState(),
    "pending_hr": PendingHRState(),
    "pending_accounting": PendingAccountingState(),
    "approved": ApprovedState(),
    "rejected": RejectedState(),
    "cancelled": CancelledState(),
}


def get_state(status: str) -> State:
    state = STATES.get(status)
    if state is None:
        raise InvalidTransitionError(f"Unknown status '{status}'")
    return state
