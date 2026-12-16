from __future__ import annotations

from enum import Enum

from backend.core.errors import ProcuraError


class TransactionState(str, Enum):
    CREATED = "CREATED"
    VALIDATING = "VALIDATING"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    AUTHORISED = "AUTHORISED"
    RESERVED = "RESERVED"
    READY_FOR_EXECUTION = "READY_FOR_EXECUTION"
    SUBMITTED = "SUBMITTED"
    PROCESSING = "PROCESSING"
    SETTLED = "SETTLED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    REVERSED = "REVERSED"
    REFUNDED = "REFUNDED"
    UNDER_INVESTIGATION = "UNDER_INVESTIGATION"


ALLOWED_TRANSITIONS: dict[TransactionState, frozenset[TransactionState]] = {
    TransactionState.CREATED: frozenset({TransactionState.VALIDATING, TransactionState.CANCELLED}),
    TransactionState.VALIDATING: frozenset(
        {
            TransactionState.PENDING_APPROVAL,
            TransactionState.AUTHORISED,
            TransactionState.REJECTED,
            TransactionState.UNDER_INVESTIGATION,
        }
    ),
    TransactionState.PENDING_APPROVAL: frozenset(
        {TransactionState.AUTHORISED, TransactionState.REJECTED, TransactionState.CANCELLED}
    ),
    TransactionState.AUTHORISED: frozenset(
        {TransactionState.RESERVED, TransactionState.FAILED, TransactionState.CANCELLED}
    ),
    TransactionState.RESERVED: frozenset(
        {TransactionState.READY_FOR_EXECUTION, TransactionState.CANCELLED, TransactionState.UNDER_INVESTIGATION}
    ),
    TransactionState.READY_FOR_EXECUTION: frozenset(
        {TransactionState.SUBMITTED, TransactionState.FAILED, TransactionState.CANCELLED}
    ),
    TransactionState.SUBMITTED: frozenset(
        {
            TransactionState.PROCESSING,
            TransactionState.SETTLED,
            TransactionState.FAILED,
            TransactionState.UNDER_INVESTIGATION,
        }
    ),
    TransactionState.PROCESSING: frozenset(
        {TransactionState.SETTLED, TransactionState.FAILED, TransactionState.UNDER_INVESTIGATION}
    ),
    TransactionState.SETTLED: frozenset(
        {TransactionState.REVERSED, TransactionState.REFUNDED, TransactionState.UNDER_INVESTIGATION}
    ),
    TransactionState.UNDER_INVESTIGATION: frozenset(
        {
            TransactionState.SETTLED,
            TransactionState.FAILED,
            TransactionState.REVERSED,
            TransactionState.CANCELLED,
        }
    ),
    TransactionState.FAILED: frozenset(),
    TransactionState.REJECTED: frozenset(),
    TransactionState.CANCELLED: frozenset(),
    TransactionState.REVERSED: frozenset(),
    TransactionState.REFUNDED: frozenset(),
}


def transition_state(current: str, target: TransactionState) -> str:
    cur_enum = TransactionState(current)
    allowed = ALLOWED_TRANSITIONS.get(cur_enum, frozenset())
    if target not in allowed:
        raise ProcuraError(
            "INVALID_STATE_TRANSITION",
            f"Cannot transition transaction from '{cur_enum.value}' to '{target.value}'",
            status_code=409,
        )
    return target.value
