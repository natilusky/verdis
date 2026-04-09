"""RuleBasedStateMachine property tests for Finding state transitions.

Validates that the state machine never reaches invalid states
and that all transitions comply with TRANSITIONS constraints.
"""

from __future__ import annotations

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    Bundle,
    RuleBasedStateMachine,
    initialize,
    invariant,
    rule,
)
from verdis.db.models import FindingState
from verdis.db.validation.state_machine import (
    TRANSITIONS,
    get_valid_transitions,
    is_terminal,
    validate_transition,
)

ALL_STATES = list(FindingState)


class FindingStateMachine(RuleBasedStateMachine):
    """Property-based state machine test for finding lifecycle.

    Explores random valid and invalid transitions to ensure
    the state machine invariants always hold.
    """

    states = Bundle("states")

    @initialize(target=states)
    def init_state(self):
        """Start in NEW state."""
        return FindingState.NEW

    @rule(
        target=states,
        current=states,
        next_state=st.sampled_from(ALL_STATES),
    )
    def attempt_transition(self, current: FindingState, next_state: FindingState):
        """Attempt a transition and verify it matches the transition table."""
        is_valid = validate_transition(current, next_state)
        allowed = TRANSITIONS.get(current, frozenset())

        if next_state in allowed:
            assert is_valid, f"Expected valid: {current} → {next_state}"
            return next_state
        assert not is_valid, f"Expected invalid: {current} → {next_state}"
        return current  # Stay in current state

    @rule(current=states)
    def check_valid_transitions(self, current: FindingState):
        """get_valid_transitions must match TRANSITIONS table."""
        valid = get_valid_transitions(current)
        expected = sorted(TRANSITIONS.get(current, frozenset()), key=lambda s: s.value)
        assert valid == expected

    @invariant()
    def no_invalid_transitions(self):
        """All states in the transition table must be valid FindingState values."""
        for state in TRANSITIONS:
            assert state in ALL_STATES
            for target in TRANSITIONS[state]:
                assert target in ALL_STATES

    @invariant()
    def closed_is_terminal(self):
        """CLOSED state must be terminal — no outgoing transitions."""
        assert is_terminal(FindingState.CLOSED)

    @invariant()
    def reopen_states_go_to_new(self):
        """DISMISSED, FALSE_POSITIVE, WONT_FIX can only transition back to NEW."""
        for state in [FindingState.DISMISSED, FindingState.FALSE_POSITIVE, FindingState.WONT_FIX]:
            targets = TRANSITIONS.get(state, frozenset())
            assert targets == frozenset(
                {FindingState.NEW}
            ), f"{state} should only transition to NEW, got {targets}"


TestFindingStateMachine = FindingStateMachine.TestCase
TestFindingStateMachine.settings = settings(max_examples=200, stateful_step_count=20)
