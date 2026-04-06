# NEXUS Comprehensive Test Plan

## Current State

- **763 tests passing** across 43 test files (60s runtime)
- **21 tests broken** across 4 CLI test files (stale after CLI rewrite in Sprint 6)
- **1 test skipped** (integration test requiring live Ollama)

### Test Distribution by Module

| Module | Test Files | Test Count | Status |
|--------|-----------|------------|--------|
| **Agents** | test_agents, test_secops_qa_agents, test_consensus, test_crew, test_workflow, test_agent_memory, test_multi_agent | 33 | All passing |
| **Search** | test_bm25, test_vector_search, test_embedding_service, test_rrf_fusion, test_chunking, test_indexer, test_search_pipeline, test_benchmark | 193 | All passing |
| **Database** | test_database_models, test_db_repos, test_sqlite_store, test_state_machine, test_db_recovery | 106 | All passing |
| **Resilience** | test_circuit_breaker, test_fallback, test_retry, test_degradation, test_memory_monitor, test_resilience_properties, test_resilience_integration | 168 | All passing |
| **Engine** | test_analysis_engine, test_prompt_builder, test_finding_validator | 93 | All passing |
| **LLM** | test_ollama_client, test_inference_engine, test_generate_stream | 26 | All passing |
| **Output** | test_terminal_formatter, test_sarif_writer, test_output_formatters | 55 | All passing |
| **Models** | test_finding_model, test_exceptions | 53 | All passing |
| **Utils** | test_file_handler, test_notifier, test_version | 36 | All passing |
| **CLI** | test_review_command, test_cli_commands, test_cli_search, test_findings_command | 0/~30 | **BROKEN** |

---

## Phase 1: Fix Broken CLI Tests (Priority: BLOCKING)

The CLI was rewritten in Sprint 6 (multi-agent review). Four test files reference the old CLI structure.

### 1.1 Delete or Rewrite `tests/unit/test_review_command.py`

**Problem:** Imports `_parse_findings` from `nexus.cli.main` — function was removed in the rewrite.

**Action:** Rewrite to test the new `_run_review` function with mocked agents.

**Tests to write:**
- [ ] `test_review_single_file_with_mock_agents` — Mock InferenceEngine, verify crew runs and findings are produced
- [ ] `test_review_directory_with_mock_agents` — Mock InferenceEngine, verify multiple files analyzed
- [ ] `test_review_single_agent_flag` — Verify `--single-agent` passes only CTO to NexusCrew
- [ ] `test_review_agents_flag_filtering` — Verify `--agents cto,secops` creates only 2 agents
- [ ] `test_review_invalid_agents_flag` — Verify `--agents unknown` exits with error
- [ ] `test_review_offline_mode_skips_health_check` — Verify `--offline` skips Ollama check
- [ ] `test_review_json_output` — Verify `--output json` writes JSON file
- [ ] `test_review_markdown_output` — Verify `--output markdown` writes MD file
- [ ] `test_review_no_files_found` — Verify empty directory exits gracefully
- [ ] `test_review_cancel_signal` — Verify SIGINT sets `_cancel_requested` and stops analysis

**Approach:** Use `typer.testing.CliRunner` with mocked Ollama and DB components.

### 1.2 Fix `tests/unit/test_cli_commands.py`

**Problem:** Tests reference old `init` command structure.

**Tests to verify/rewrite:**
- [ ] `test_version_flag` — `nexus --version` prints version
- [ ] `test_doctor_command` — `nexus doctor` runs health checks
- [ ] `test_init_command` — `nexus init .` scans project (may need mock)

### 1.3 Fix `tests/unit/test_cli_search.py`

**Problem:** Tests reference old `_run_review` with `AnalysisEngine`, `PromptBuilder`, `FindingValidator` which were replaced by `NexusCrew`.

**Tests to rewrite:**
- [ ] `test_index_command_basic` — `nexus index .` runs indexer
- [ ] `test_index_force_flag` — `nexus index . --force` rebuilds
- [ ] `test_review_with_search_context` — Review uses search pipeline for context
- [ ] `test_review_search_failure_continues` — Search failure doesn't block review

### 1.4 Fix `tests/unit/test_findings_command.py`

**Problem:** Tests reference old CLI structure for `findings` and `history` commands.

**Tests to verify/rewrite:**
- [ ] `test_findings_list` — `nexus findings .` lists findings
- [ ] `test_findings_filter_severity` — `--severity HIGH` filters
- [ ] `test_findings_json_output` — `--format json` outputs JSON
- [ ] `test_history_list` — `nexus history .` lists sessions
- [ ] `test_findings_no_project` — Error for unanalyzed path

---

## Phase 2: Strengthen Sprint 6 Agent Tests (Priority: HIGH)

Current Sprint 6 tests are functional but thin. Add edge cases and error paths.

### 2.1 Agent Parsing Edge Cases (`tests/unit/test_agents.py`)

- [ ] `test_cto_agent_handles_think_blocks` — Verify `<think>...</think>` stripping works
- [ ] `test_cto_agent_handles_markdown_fences` — Verify ` ```json ``` ` stripping works
- [ ] `test_cto_agent_handles_partial_json` — Verify bracket-extraction fallback
- [ ] `test_secops_agent_multiple_cwe_ids` — Verify multiple CWE IDs in one response
- [ ] `test_qa_agent_empty_suggested_test` — Verify empty `suggested_test` not in metadata
- [ ] `test_agent_llm_timeout` — Verify agents return `[]` on `asyncio.TimeoutError`
- [ ] `test_agent_llm_connection_error` — Verify agents return `[]` on connection failure
- [ ] `test_agent_missing_prompt_file` — Verify `FileNotFoundError` on missing prompt

### 2.2 Consensus Edge Cases (`tests/unit/test_consensus.py`)

- [ ] `test_consensus_same_agent_duplicate_not_consensus` — Same agent, same finding, should NOT be consensus
- [ ] `test_consensus_different_files_not_grouped` — Same rule at same line but different files
- [ ] `test_consensus_line_tolerance_boundary` — Exactly at tolerance boundary (e.g., ±2)
- [ ] `test_consensus_line_tolerance_exceeded` — Just beyond tolerance (e.g., ±3)
- [ ] `test_merger_keeps_highest_severity` — CRITICAL > HIGH > MEDIUM ordering
- [ ] `test_merger_concatenates_suggestions` — Two different suggestions joined
- [ ] `test_merger_single_finding_group` — Single finding gets `agents_found_by=[agent]`
- [ ] `test_consensus_all_same_severity` — Tied severity picks first

### 2.3 Crew Orchestration (`tests/unit/test_crew.py`)

- [ ] `test_crew_timeout_on_slow_agent` — Agent exceeding 120s timeout is skipped
- [ ] `test_crew_all_agents_fail` — All agents fail, returns empty findings
- [ ] `test_crew_findings_from_multiple_files` — Run crew on multiple files sequentially
- [ ] `test_parse_agent_names_whitespace` — `" cto , secops "` handles whitespace
- [ ] `test_parse_agent_names_case_insensitive` — `"CTO,SecOps"` lowercased

### 2.4 Workflow Edge Cases (`tests/unit/test_workflow.py`)

- [ ] `test_workflow_persist_error_sets_state_error` — DB write failure sets `state.error`
- [ ] `test_workflow_empty_files_list` — No files to analyze returns empty findings
- [ ] `test_workflow_failed_files_tracked` — `state.failed_files` populated correctly

### 2.5 Memory Manager (`tests/unit/test_agent_memory.py`)

- [ ] `test_eviction_no_old_memories` — Nothing evicted when all recent
- [ ] `test_eviction_all_old` — All memories evicted
- [ ] `test_save_episodic_serializes_rule_ids` — Rule IDs deduplicated in content
- [ ] `test_recall_semantic_empty` — No memories returns empty dict
- [ ] `test_save_episodic_empty_findings` — Empty findings list produces count=0

---

## Phase 3: Integration Tests (Priority: HIGH)

### 3.1 Multi-Agent End-to-End (`tests/integration/test_multi_agent.py`)

Existing: 3 tests. Add:

- [ ] `test_two_agent_subset` — Run with `--agents cto,secops` only
- [ ] `test_agent_failure_partial_results` — One agent throws, others succeed
- [ ] `test_workflow_with_mock_db` — Full workflow with SQLite in-memory DB
- [ ] `test_memory_persistence_across_runs` — Save memory, recall in second run

### 3.2 Full Pipeline Integration (`tests/integration/test_full_pipeline.py`)

New file — test the complete flow with mocked Ollama:

- [ ] `test_review_to_db_roundtrip` — Review → DB save → findings query → verify data matches
- [ ] `test_consensus_persisted_to_db` — Consensus fields survive DB roundtrip
- [ ] `test_review_with_search_context` — Indexing + search + review pipeline

---

## Phase 4: Existing Module Gap Filling (Priority: MEDIUM)

### 4.1 Output Formatters (`tests/unit/test_output_formatters.py`)

Existing: 4 tests. Add:

- [ ] `test_json_writer_writes_valid_json` — Output is parseable JSON
- [ ] `test_json_writer_includes_consensus_fields` — `agents_found_by` and `consensus` in JSON
- [ ] `test_markdown_writer_formats_severity` — Severity displayed correctly
- [ ] `test_markdown_writer_handles_empty_findings` — No findings produces clean output

### 4.2 Database Models (`tests/unit/test_database_models.py`)

Existing: 12 tests. Add:

- [ ] `test_finding_record_agents_found_by_column` — Text column stores comma-separated names
- [ ] `test_finding_record_consensus_column` — Boolean column stores True/False
- [ ] `test_finding_record_defaults` — New columns default to `""` and `False`

### 4.3 SQLite Store (`tests/unit/test_sqlite_store.py`)

Existing: 17 tests. Add:

- [ ] `test_save_findings_with_consensus_fields` — `agents_found_by` and `consensus` persisted
- [ ] `test_save_findings_agents_found_by_serialized` — List serialized to comma-separated string
- [ ] `test_save_findings_deduplication_with_consensus` — Fingerprint dedup works with new fields

### 4.4 Inference Engine (`tests/unit/test_inference_engine.py`)

Existing: 9 tests. Add:

- [ ] `test_analyze_with_empty_model_uses_default` — Empty string model falls back to default
- [ ] `test_circuit_breaker_per_model_isolation` — Different models have separate breakers

---

## Phase 5: Property-Based Tests (Priority: LOW)

### 5.1 Consensus Properties (`tests/property/test_consensus_properties.py`)

New file:

- [ ] `test_consensus_idempotent` — Voting on already-voted findings produces same result
- [ ] `test_consensus_preserves_all_findings` — No findings lost (output count >= input groups)
- [ ] `test_merger_severity_ordering` — Merged finding always has highest severity from group
- [ ] `test_fuzzy_matching_symmetric` — If A matches B, B matches A

### 5.2 Finding Model Properties (`tests/property/test_finding_properties.py`)

New file:

- [ ] `test_fingerprint_deterministic` — Same inputs always produce same fingerprint
- [ ] `test_to_dict_roundtrip` — `Finding(**f.to_dict())` reconstructs the finding

---

## Execution Commands

```bash
# Run all passing tests (excludes broken CLI tests)
uv run pytest tests/ --ignore=tests/unit/test_review_command.py \
  --ignore=tests/unit/test_cli_commands.py \
  --ignore=tests/unit/test_cli_search.py \
  --ignore=tests/unit/test_findings_command.py -v

# Run Sprint 6 agent tests only
uv run pytest tests/unit/test_agents.py tests/unit/test_secops_qa_agents.py \
  tests/unit/test_consensus.py tests/unit/test_crew.py \
  tests/unit/test_workflow.py tests/unit/test_agent_memory.py \
  tests/integration/test_multi_agent.py -v

# Run by marker
uv run pytest -m unit tests/         # all unit tests
uv run pytest -m integration tests/  # integration tests (may need Ollama)
uv run pytest -m "not slow" tests/   # skip slow tests

# Coverage report (target: 80% core modules)
uv run pytest --cov=nexus --cov-report=term-missing tests/ \
  --ignore=tests/unit/test_review_command.py \
  --ignore=tests/unit/test_cli_commands.py \
  --ignore=tests/unit/test_cli_search.py \
  --ignore=tests/unit/test_findings_command.py
```

---

## Priority Summary

| Phase | Scope | Tests | Priority | Effort |
|-------|-------|-------|----------|--------|
| 1 | Fix broken CLI tests | ~25 | BLOCKING | 3-4h |
| 2 | Strengthen Sprint 6 agent tests | ~30 | HIGH | 4-5h |
| 3 | Integration tests | ~7 | HIGH | 2-3h |
| 4 | Existing module gap filling | ~12 | MEDIUM | 2-3h |
| 5 | Property-based tests | ~6 | LOW | 1-2h |
| **Total** | | **~80** | | **12-17h** |

## Coverage Targets

| Module | Current | Target |
|--------|---------|--------|
| `nexus.agents.*` | ~60% | 85% |
| `nexus.cli.*` | 0% (broken) | 75% |
| `nexus.db.*` | ~70% | 80% |
| `nexus.search.*` | ~75% | 80% |
| `nexus.engine.*` | ~80% | 85% |
| `nexus.resilience.*` | ~80% | 85% |
| `nexus.output.*` | ~65% | 80% |
| **Overall** | ~65% | **80%** |
