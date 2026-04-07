# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportPrivateUsage=false, reportUnknownArgumentType=false
"""QA Advisor agent for quality assurance and testing analysis."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import structlog

from verdis.agents.runner import AgentContext, AgentRunner
from verdis.agents.secops import _extract_json_array, _strip_llm_wrapping
from verdis.models.finding import Finding

if TYPE_CHECKING:
    from pathlib import Path

    from verdis.llm.inference import InferenceEngine

logger = structlog.get_logger(__name__)

_PROMPT_FILE = "qa_advisor.md"


class QAAdvisor(AgentRunner):
    """Quality Assurance Advisor agent.

    Identifies test coverage gaps, error handling weaknesses,
    and edge case scenarios.
    """

    def __init__(
        self,
        inference_engine: InferenceEngine,
        prompts_dir: Path,
    ) -> None:
        self._inference = inference_engine
        self._template = self._load_template(prompts_dir / _PROMPT_FILE)

    @property
    def name(self) -> str:
        """Short identifier for this agent."""
        return "qa"

    @property
    def role(self) -> str:
        """Human-readable role description."""
        return "Quality Assurance Advisor"

    async def run(self, context: AgentContext) -> list[Finding]:
        """Analyze code for test coverage gaps and quality issues.

        Args:
            context: Analysis context with code and file metadata.

        Returns:
            List of findings from QA perspective, empty on LLM failure.
        """
        prompt = self._build_prompt(context)

        try:
            response = await self._inference.analyze(prompt)
        except Exception:
            logger.warning("qa_agent_llm_error", exc_info=True)
            return []

        return self._parse_findings(response.response, context.file_path)

    def _build_prompt(self, context: AgentContext) -> str:
        return self._template.format(
            file_path=context.file_path,
            language=context.language,
            code_snippet=context.code,
            project_context=context.project_context or "No additional context.",
        )

    def _parse_findings(self, raw: str, file_path: str) -> list[Finding]:
        text = _strip_llm_wrapping(raw)

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = _extract_json_array(text)
            if data is None:
                logger.warning("qa_json_parse_failed", raw_len=len(raw))
                return []

        if not isinstance(data, list):
            data = [data]

        findings: list[Finding] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                item.setdefault("file_path", file_path)
                item.setdefault("agent_name", self.name)

                # Move suggested_test to metadata
                suggested_test = item.pop("suggested_test", "")
                if suggested_test:
                    item.setdefault("metadata", {})["suggested_test"] = suggested_test

                item.pop("cwe_id", None)
                findings.append(Finding(**item))
            except Exception:
                logger.debug("qa_finding_validation_failed", exc_info=True)
        return findings

    @staticmethod
    def _load_template(path: Path) -> str:
        if not path.exists():
            msg = f"QA prompt template not found: {path}"
            raise FileNotFoundError(msg)
        return path.read_text(encoding="utf-8")
