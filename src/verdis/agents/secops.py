# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportPrivateUsage=false, reportUnknownArgumentType=false, reportMissingTypeArgument=false, reportUnknownParameterType=false
"""SecOps Advisor agent for security vulnerability analysis."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

import structlog

from verdis.agents.runner import AgentContext, AgentRunner
from verdis.models.finding import Finding

if TYPE_CHECKING:
    from pathlib import Path

    from verdis.llm.inference import InferenceEngine

logger = structlog.get_logger(__name__)

_PROMPT_FILE = "secops_advisor.md"
_CWE_PATTERN = re.compile(r"^CWE-\d+$")


class SecOpsAdvisor(AgentRunner):
    """Security Operations Advisor agent.

    Identifies security vulnerabilities, dependency risks,
    and authentication/authorization flaws.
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
        return "secops"

    @property
    def role(self) -> str:
        """Human-readable role description."""
        return "Security Operations Advisor"

    async def run(self, context: AgentContext) -> list[Finding]:
        """Analyze code for security vulnerabilities and risks.

        Args:
            context: Analysis context with code and file metadata.

        Returns:
            List of findings from security perspective, empty on LLM failure.
        """
        prompt = self._build_prompt(context)

        try:
            response = await self._inference.analyze(prompt)
        except Exception:
            logger.warning("secops_agent_llm_error", exc_info=True)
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
                logger.warning("secops_json_parse_failed", raw_len=len(raw))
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

                # Move cwe_id to metadata if valid
                cwe_id = item.pop("cwe_id", "")
                if cwe_id and _CWE_PATTERN.match(cwe_id):
                    item.setdefault("metadata", {})["cwe_id"] = cwe_id

                item.pop("suggested_test", None)
                findings.append(Finding(**item))
            except Exception:
                logger.debug("secops_finding_validation_failed", exc_info=True)
        return findings

    @staticmethod
    def _load_template(path: Path) -> str:
        if not path.exists():
            msg = f"SecOps prompt template not found: {path}"
            raise FileNotFoundError(msg)
        return path.read_text(encoding="utf-8")


def _strip_llm_wrapping(text: str) -> str:
    """Strip <think> blocks and markdown code fences from LLM output."""
    text = text.strip()
    if "<think>" in text:
        think_end = text.rfind("</think>")
        if think_end != -1:
            text = text[think_end + 8 :].strip()
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.index("```", start) if "```" in text[start:] else len(text)
        text = text[start:end].strip()
    elif "```" in text:
        start = text.index("```") + 3
        end = text.index("```", start) if "```" in text[start:] else len(text)
        text = text[start:end].strip()
    return text


def _extract_json_array(text: str) -> list | None:
    """Try to find a JSON array in text."""
    bracket_start = text.find("[")
    bracket_end = text.rfind("]")
    if bracket_start != -1 and bracket_end != -1:
        try:
            return json.loads(text[bracket_start : bracket_end + 1])
        except json.JSONDecodeError:
            return None
    return None
