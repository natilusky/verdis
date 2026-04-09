"""Conftest for property-based tests — CWD isolation and shared strategies."""

from __future__ import annotations

import pytest
from hypothesis import strategies as st

from verdis.models.finding import Finding

# ---------------------------------------------------------------------------
# CWD isolation — prevents VerdisConfig from picking up project .verdis.toml
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolate_config_cwd(tmp_path, monkeypatch):
    """Change CWD to a temp dir so VerdisConfig() never picks up .verdis.toml."""
    monkeypatch.chdir(tmp_path)


# ---------------------------------------------------------------------------
# Shared Hypothesis strategies for Finding and config models
# ---------------------------------------------------------------------------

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
