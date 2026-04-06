"""Integration test: full analysis flow with real Ollama.

Requires Ollama running with a model available.
Run with: pytest tests/integration/ -v -m integration
"""

from __future__ import annotations

from pathlib import Path

import pytest

from verdis.llm.inference import InferenceEngine
from verdis.llm.ollama_client import OllamaClient
from verdis.utils.file_handler import detect_language, read_file


@pytest.fixture
def sample_file():
    return Path(__file__).parent.parent / "fixtures" / "sample.py"


@pytest.mark.integration
@pytest.mark.slow
class TestFullAnalysisFlow:
    @pytest.mark.asyncio
    async def test_analyze_sample_file(self, sample_file):
        """End-to-end: analyze fixture file and verify structured output."""
        client = OllamaClient(timeout=180.0)
        try:
            if not await client.health_check():
                pytest.skip("Ollama not running")

            engine = InferenceEngine(client)
            if not await engine.is_ready():
                pytest.skip("No suitable model available")

            code = read_file(sample_file)
            language = detect_language(str(sample_file))

            prompt_path = (
                Path(__file__).parent.parent.parent / "prompts" / "cto_advisor.md"
            )
            template = prompt_path.read_text(encoding="utf-8")
            prompt = engine.build_analysis_prompt(
                code=code,
                file_path=str(sample_file),
                language=language,
                template=template,
            )

            response = await engine.analyze(prompt)
            assert response.done is True
            assert len(response.response) > 0
        finally:
            await client.close()
