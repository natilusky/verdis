---
description: Work with Verdis multi-agent system (CrewAI + LangGraph)
---

# verdis-agent Skill

## When to Use
When creating or modifying CrewAI agents, LangGraph workflows, or agent memory.

## Steps
1. Agent definitions in `src/verdis/agents/`
2. System prompts in `prompts/` (version-controlled, not hardcoded)
3. Use CrewAI for agent orchestration, LangGraph for stateful workflows
4. All agent outputs must be validated via Outlines + Pydantic
5. Implement consensus voting for multi-agent findings

## Agent Types
- **CTO Advisor**: Architecture patterns, design decisions
- **SecOps Agent**: Security vulnerabilities, CVE checks
- **QA Agent**: Test coverage, code quality, best practices

## Rules
- Agents must use structured output (no free-form text responses)
- Memory stored via Zep (temporal reasoning)
- Implement weighted consensus voting (not equal weight)
- Add reflection loop: agent reviews its own output before returning
- All prompts in `prompts/` directory, loaded at runtime

## Key Files
- `src/verdis/agents/` — agent definitions
- `prompts/` — system prompt templates
- `src/verdis/validation/` — output validation
