"""Finding state machine — allowed transitions and validation.

State diagram:
    NEW → REVIEWED, ACKNOWLEDGED, IN_PROGRESS, DISMISSED, FALSE_POSITIVE, WONT_FIX
    REVIEWED → ACKNOWLEDGED, IN_PROGRESS, CLOSED, DISMISSED, FALSE_POSITIVE, WONT_FIX
    ACKNOWLEDGED → IN_PROGRESS, FIXED, DISMISSED, FALSE_POSITIVE, WONT_FIX
    IN_PROGRESS → FIXED, VERIFIED
    FIXED → VERIFIED, CLOSED
    VERIFIED → CLOSED
    CLOSED → (terminal, no transitions)
    DISMISSED → NEW (reopen)
    FALSE_POSITIVE → NEW (reopen)
    WONT_FIX → NEW (reopen)
"""

from __future__ import annotations

from verdis.db.models import FindingState

# Mapping from each state to its allowed target states.
TRANSITIONS: dict[FindingState, frozenset[FindingState]] = {
    FindingState.NEW: frozenset(
        {
            FindingState.REVIEWED,
            FindingState.ACKNOWLEDGED,
            FindingState.IN_PROGRESS,
            FindingState.DISMISSED,
            FindingState.FALSE_POSITIVE,
            FindingState.WONT_FIX,
        }
    ),
    FindingState.REVIEWED: frozenset(
        {
            FindingState.ACKNOWLEDGED,
            FindingState.IN_PROGRESS,
            FindingState.CLOSED,
            FindingState.DISMISSED,
            FindingState.FALSE_POSITIVE,
            FindingState.WONT_FIX,
        }
    ),
    FindingState.ACKNOWLEDGED: frozenset(
        {
            FindingState.IN_PROGRESS,
            FindingState.FIXED,
            FindingState.DISMISSED,
            FindingState.FALSE_POSITIVE,
            FindingState.WONT_FIX,
        }
    ),
    FindingState.IN_PROGRESS: frozenset(
        {
            FindingState.FIXED,
            FindingState.VERIFIED,
        }
    ),
    FindingState.FIXED: frozenset(
        {
            FindingState.VERIFIED,
            FindingState.CLOSED,
        }
    ),
    FindingState.VERIFIED: frozenset(
        {
            FindingState.CLOSED,
        }
    ),
    FindingState.CLOSED: frozenset(),
    FindingState.DISMISSED: frozenset(
        {
            FindingState.NEW,
        }
    ),
    FindingState.FALSE_POSITIVE: frozenset(
        {
            FindingState.NEW,
        }
    ),
    FindingState.WONT_FIX: frozenset(
        {
            FindingState.NEW,
        }
    ),
}


def validate_transition(from_state: FindingState, to_state: FindingState) -> bool:
    """Check whether a state transition is allowed.

    Args:
        from_state: The current state.
        to_state: The desired target state.

    Returns:
        True if the transition is valid.
    """
    allowed = TRANSITIONS.get(from_state, frozenset())
    return to_state in allowed


def get_valid_transitions(from_state: FindingState) -> list[FindingState]:
    """Return the list of valid next states from the given state.

    Args:
        from_state: The current state.

    Returns:
        Sorted list of allowed target states.
    """
    allowed = TRANSITIONS.get(from_state, frozenset())
    return sorted(allowed, key=lambda s: s.value)


def is_terminal(state: FindingState) -> bool:
    """Check whether a state is terminal (no further transitions).

    Args:
        state: The state to check.

    Returns:
        True if the state is terminal.
    """
    return len(TRANSITIONS.get(state, frozenset())) == 0
