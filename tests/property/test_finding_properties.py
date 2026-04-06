"""Property-based tests for the Finding model."""

from __future__ import annotations

from datetime import datetime

from hypothesis import given, settings, strategies as st

from verdis.models.finding import Finding

severities = st.sampled_from(["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"])
confidences = st.sampled_from(["Verified", "Likely", "Possible", "Uncertain"])
agent_names = st.sampled_from(["cto", "secops", "qa"])
rule_ids = st.from_regex(r"[A-Z]{2,5}\d{3}", fullmatch=True)


@st.composite
def finding_strategy(draw: st.DrawFn) -> Finding:
    """Generate a valid Finding with constrained fields."""
    line_start = draw(st.integers(min_value=1, max_value=1000))
    return Finding(
        file_path=draw(st.sampled_from(["app.py", "util.py", "main.py"])),
        line_start=line_start,
        line_end=draw(st.integers(min_value=line_start, max_value=line_start + 50)),
        severity=draw(severities),
        confidence=draw(confidences),
        title=draw(
            st.text(
                min_size=1,
                max_size=50,
                alphabet=st.characters(whitelist_categories=("L", "N", "Z")),
            )
        ),
        description="Test finding",
        agent_name=draw(agent_names),
        rule_id=draw(rule_ids),
    )


@given(f=finding_strategy())
@settings(max_examples=200)
def test_fingerprint_deterministic(f: Finding) -> None:
    """Same Finding inputs always produce the same fingerprint.

    Calling fingerprint() multiple times on the same instance
    must return identical results.
    """
    fp1 = f.fingerprint()
    fp2 = f.fingerprint()
    assert fp1 == fp2
    assert len(fp1) == 16  # SHA256 truncated to 16 hex chars


@given(f=finding_strategy())
@settings(max_examples=200)
def test_to_dict_roundtrip(f: Finding) -> None:
    """A Finding can be serialized to dict and reconstructed.

    Excludes 'id' since it is auto-generated, and converts
    timestamp back from ISO string.
    """
    d = f.to_dict()
    # Remove auto-generated id so reconstruction gets a fresh one
    d.pop("id", None)
    # Convert ISO timestamp string back to datetime
    if isinstance(d.get("timestamp"), str):
        d["timestamp"] = datetime.fromisoformat(d["timestamp"])

    reconstructed = Finding(**d)

    assert reconstructed.file_path == f.file_path
    assert reconstructed.line_start == f.line_start
    assert reconstructed.line_end == f.line_end
    assert reconstructed.severity == f.severity
    assert reconstructed.confidence == f.confidence
    assert reconstructed.title == f.title
    assert reconstructed.description == f.description
    assert reconstructed.rule_id == f.rule_id
    assert reconstructed.agent_name == f.agent_name


@given(f=finding_strategy())
@settings(max_examples=200)
def test_finding_severity_always_valid(f: Finding) -> None:
    """Generated findings always have a valid severity value."""
    valid_severities = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}
    assert f.severity in valid_severities
