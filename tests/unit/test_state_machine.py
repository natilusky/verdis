"""Tests for the finding state machine validator."""

from __future__ import annotations

from verdis.db.models import FindingState
from verdis.db.validation.state_machine import (
    TRANSITIONS,
    get_valid_transitions,
    is_terminal,
    validate_transition,
)


class TestValidateTransition:
    """Test validate_transition()."""

    def test_new_to_reviewed(self):
        assert validate_transition(FindingState.NEW, FindingState.REVIEWED) is True

    def test_new_to_acknowledged(self):
        assert validate_transition(FindingState.NEW, FindingState.ACKNOWLEDGED) is True

    def test_new_to_in_progress(self):
        assert validate_transition(FindingState.NEW, FindingState.IN_PROGRESS) is True

    def test_new_to_closed_invalid(self):
        assert validate_transition(FindingState.NEW, FindingState.CLOSED) is False

    def test_new_to_fixed_invalid(self):
        assert validate_transition(FindingState.NEW, FindingState.FIXED) is False

    def test_reviewed_to_acknowledged(self):
        assert validate_transition(FindingState.REVIEWED, FindingState.ACKNOWLEDGED) is True

    def test_reviewed_to_closed(self):
        assert validate_transition(FindingState.REVIEWED, FindingState.CLOSED) is True

    def test_acknowledged_to_in_progress(self):
        assert validate_transition(FindingState.ACKNOWLEDGED, FindingState.IN_PROGRESS) is True

    def test_acknowledged_to_fixed(self):
        assert validate_transition(FindingState.ACKNOWLEDGED, FindingState.FIXED) is True

    def test_in_progress_to_fixed(self):
        assert validate_transition(FindingState.IN_PROGRESS, FindingState.FIXED) is True

    def test_in_progress_to_verified(self):
        assert validate_transition(FindingState.IN_PROGRESS, FindingState.VERIFIED) is True

    def test_fixed_to_verified(self):
        assert validate_transition(FindingState.FIXED, FindingState.VERIFIED) is True

    def test_fixed_to_closed(self):
        assert validate_transition(FindingState.FIXED, FindingState.CLOSED) is True

    def test_verified_to_closed(self):
        assert validate_transition(FindingState.VERIFIED, FindingState.CLOSED) is True

    def test_closed_to_anything_invalid(self):
        for state in FindingState:
            assert validate_transition(FindingState.CLOSED, state) is False

    def test_self_transition_invalid(self):
        for state in FindingState:
            assert validate_transition(state, state) is False


class TestGetValidTransitions:
    """Test get_valid_transitions()."""

    def test_new_has_six_transitions(self):
        valid = get_valid_transitions(FindingState.NEW)
        assert len(valid) == 6  # Added DISMISSED, FALSE_POSITIVE, WONT_FIX triage states

    def test_closed_has_no_transitions(self):
        valid = get_valid_transitions(FindingState.CLOSED)
        assert valid == []

    def test_returns_sorted(self):
        valid = get_valid_transitions(FindingState.NEW)
        values = [s.value for s in valid]
        assert values == sorted(values)


class TestIsTerminal:
    """Test is_terminal()."""

    def test_closed_is_terminal(self):
        assert is_terminal(FindingState.CLOSED) is True

    def test_new_is_not_terminal(self):
        assert is_terminal(FindingState.NEW) is False

    def test_only_closed_is_terminal(self):
        terminal_states = [s for s in FindingState if is_terminal(s)]
        assert terminal_states == [FindingState.CLOSED]


class TestTransitionsCompleteness:
    """Verify the transition map covers all states."""

    def test_all_states_have_entries(self):
        for state in FindingState:
            assert state in TRANSITIONS

    def test_all_target_states_are_valid(self):
        for targets in TRANSITIONS.values():
            for target in targets:
                assert isinstance(target, FindingState)

    def test_closed_reachable_from_any_state(self):
        """From any non-terminal state, CLOSED should be reachable eventually."""
        for start in FindingState:
            if is_terminal(start):
                continue
            visited = {start}
            queue = [start]
            while queue:
                current = queue.pop(0)
                for target in TRANSITIONS.get(current, frozenset()):
                    if target not in visited:
                        visited.add(target)
                        queue.append(target)
            assert FindingState.CLOSED in visited, f"CLOSED not reachable from {start.value}"
