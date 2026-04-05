# Performance Benchmark

Run performance benchmarks and report results:

1. `uv run pytest tests/ --benchmark-only -v` — run benchmarks
2. Compare with previous results if available
3. Report: test name, mean time, std dev, iterations
4. Flag any regression > 10% from baseline
5. For LLM benchmarks, report tokens/sec and TTFT
