"""CTO Advisor agent for architecture and code quality analysis."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import structlog

from nexus.agents.runner import AgentContext, AgentRunner
from nexus.models.finding import Finding

if TYPE_CHECKING:
    from pathlib import Path

    from nexus.llm.inference import InferenceEngine

logger = structlog.get_logger(__name__)

_PROMPT_FILE = "cto_advisor.md"


class CTOAdvisor(AgentRunner):
    """Chief Technology Officer Advisor agent.

    Identifies architectural improvements, tech debt, code quality issues,
    and performance concerns.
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
        return "cto"

    @property
    def role(self) -> str:
        return "Chief Technology Officer Advisor"

    async def run(self, context: AgentContext) -> list[Finding]:
        """Run CTO analysis on the given code context."""
        prompt = self._build_prompt(context)

        try:
            response = await self._inference.analyze(prompt)
        except Exception:
            logger.warning("cto_agent_llm_error", exc_info=True)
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
        """Parse LLM JSON response into Finding objects."""
        text = raw.strip()

        # Strip <think> blocks (Qwen-style)
        if "<think>" in text:
            think_end = text.rfind("</think>")
            if think_end != -1:
                text = text[think_end + 8 :].strip()

        # Strip markdown code blocks
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.index("```", start) if "```" in text[start:] else len(text)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start) if "```" in text[start:] else len(text)
            text = text[start:end].strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            bracket_start = text.find("[")
            bracket_end = text.rfind("]")
            if bracket_start != -1 and bracket_end != -1:
                try:
                    data = json.loads(text[bracket_start : bracket_end + 1])
                except json.JSONDecodeError:
                    logger.warning("cto_json_parse_failed", raw_len=len(raw))
                    return []
            else:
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
                item.pop("cwe_id", None)
                item.pop("suggested_test", None)
                findings.append(Finding(**item))
            except Exception:
                logger.debug("cto_finding_validation_failed", exc_info=True)
        return findings

    @staticmethod
    def _load_template(path: Path) -> str:
        if not path.exists():
            msg = f"CTO prompt template not found: {path}"
            raise FileNotFoundError(msg)
        return path.read_text(encoding="utf-8")
