# NEXUS — AI Project Orchestrator
## Complete Product Specification & Implementation Guide
### Version 1.0 — March 2026

---

## TABLE OF CONTENTS

1. [Product Vision](#1-product-vision)
2. [Architecture Overview](#2-architecture-overview)
3. [Agent System Design](#3-agent-system-design)
4. [Debate Protocol](#4-debate-protocol)
5. [Tech Stack Decisions](#5-tech-stack-decisions)
6. [Interface & UX](#6-interface--ux)
7. [Integration Layer (MCP)](#7-integration-layer-mcp)
8. [LLM Strategy](#8-llm-strategy)
9. [Local Runtime & Idle Detection](#9-local-runtime--idle-detection)
10. [Security Architecture](#10-security-architecture)
11. [Quality & Testing](#11-quality--testing)
12. [Output Artifacts](#12-output-artifacts)
13. [Project Structure](#13-project-structure)
14. [Implementation Phases](#14-implementation-phases)
15. [Open Research Questions](#15-open-research-questions)
16. [Reference Links](#16-reference-links)

---

## 1. PRODUCT VISION

### What Is Nexus?

Nexus is an **always-on, locally-running AI system** that simulates a full cross-functional organization to bootstrap and continuously manage software projects. It orchestrates multiple AI agents — each embodying a real organizational role (CTO, PM, DevOps, SecOps, QA, DBA, Data Engineer, Frontend, Backend, UI/UX, NOC, Data Scientist, Sales Engineer, IT, Project Manager) — that conduct structured debates, perform deep research, challenge each other's positions, and converge on best-practice decisions.

The system outputs real, actionable project artifacts: Jira tickets, Notion documentation, GitHub repositories, CI/CD pipelines, architecture decision records, and more.

### Core Value Proposition

Most project failures aren't technical — they're communication failures. The backend team doesn't talk to SecOps early enough. The DBA finds out about the data model too late. NOC gets a system they can't monitor because nobody asked them. Nexus forces every perspective to be heard before a single line of code is written.

### Target Users

- Solo developers who want enterprise-quality project planning
- Small teams that can't afford every specialist role
- Fintech companies that need compliance/security baked in from day one
- Any engineering team that wants to bootstrap projects with cutting-edge best practices

### How It Works (User Flow)

1. User types a project description: "Build a SaaS billing system with Stripe integration"
2. Nexus spawns relevant agents based on the project scope
3. Agents conduct a multi-phase debate: research → position papers → cross-examination → convergence
4. User watches the debate in real-time via web dashboard
5. System generates draft project artifacts (tickets, docs, repos)
6. User reviews, edits, approves via approval queue
7. Approved artifacts are pushed to Jira/Linear/Notion/GitHub via MCP
8. System continues monitoring and can re-evaluate decisions on idle

---

## 2. ARCHITECTURE OVERVIEW

### High-Level Architecture

```
┌──────────────────────────────────────────────────────────┐
│                    USER INTERFACES                        │
│  ┌──────────┐  ┌──────────────────┐  ┌───────────────┐  │
│  │   CLI    │  │  Web Dashboard   │  │  System Tray   │  │
│  │ (Node)   │  │ (React+Vite)     │  │  (native)      │  │
│  └────┬─────┘  └───────┬──────────┘  └───────┬───────┘  │
│       └────────────────┼─────────────────────┘           │
│                        ▼                                  │
│  ┌─────────────────────────────────────────────────────┐ │
│  │              NODE.JS ORCHESTRATOR                    │ │
│  │  - Event loop & idle detection                      │ │
│  │  - SSE streaming to frontend                        │ │
│  │  - Approval queue management                        │ │
│  │  - MCP client for external tools                    │ │
│  │  - REST API on localhost:3848                       │ │
│  └──────────────────────┬──────────────────────────────┘ │
│                         ▼                                 │
│  ┌─────────────────────────────────────────────────────┐ │
│  │              PYTHON AGENT ENGINE                     │ │
│  │  - LangGraph (outer workflow / state machine)       │ │
│  │  - Agent role definitions (CrewAI-style)            │ │
│  │  - Debate protocol execution                        │ │
│  │  - Web research via search tools                    │ │
│  │  - HTTP API on localhost:3849                       │ │
│  └──────────────────────┬──────────────────────────────┘ │
│                         ▼                                 │
│  ┌──────────────┐ ┌──────────┐ ┌────────────────────┐   │
│  │   Ollama     │ │  Redis   │ │  SQLite             │   │
│  │ (local LLM)  │ │ (state)  │ │ (persistent store)  │   │
│  │ port 11434   │ │ port 6379│ │ ~/.nexus/nexus.db   │   │
│  └──────────────┘ └──────────┘ └────────────────────┘   │
│                                                           │
│  ┌─────────────────────────────────────────────────────┐ │
│  │              MCP INTEGRATION LAYER                   │ │
│  │  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────────┐  │ │
│  │  │  Jira  │ │ GitHub │ │ Notion │ │   Linear   │  │ │
│  │  │  MCP   │ │  MCP   │ │  MCP   │ │    MCP     │  │ │
│  │  └────────┘ └────────┘ └────────┘ └────────────┘  │ │
│  └─────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────┘
```

### Communication Flow

```
User Input → Node.js API → Python Agent Engine → LangGraph Workflow
                                                        │
                                    ┌───────────────────┼───────────────────┐
                                    ▼                   ▼                   ▼
                              Phase 1: Research   Phase 2: Debate    Phase 3: Converge
                              (web search, docs)  (cross-examine)    (final decisions)
                                    │                   │                   │
                                    └───────────────────┼───────────────────┘
                                                        ▼
                                                  Structured JSON
                                                        │
                                    ┌───────────────────┼───────────────────┐
                                    ▼                   ▼                   ▼
                              Draft Artifacts    Approval Queue      Decision Log
                                    │                   │                   │
                                    └───────────────────┼───────────────────┘
                                                        ▼
                                              Human Approval Gate
                                                        │
                                                        ▼
                                              MCP Push to Tools
                                        (Jira, GitHub, Notion, Linear)
```

---

## 3. AGENT SYSTEM DESIGN

### Core Agent Roster (MVP — 5 Agents)

Each agent has: a role definition, expertise domain, system prompt, tools it can use, and constraints.

#### 1. CTO / Architect Agent
- **Expertise:** System architecture, scalability, tech stack decisions, cost optimization
- **Thinks about:** Monolith vs microservices, database selection, API design patterns, cloud vs self-hosted, performance at scale
- **Tools:** Web search, tech benchmark lookup, architecture diagram generation
- **Challenges:** DevOps on deployment feasibility, SecOps on security implications of tech choices
- **Output:** Architecture Decision Records (ADRs), tech stack recommendations, system design docs

#### 2. Product Manager Agent
- **Expertise:** Roadmap, user stories, prioritization, sprint planning, methodology
- **Thinks about:** MVP scope, user flows, feature prioritization (MoSCoW), timeline estimation, success metrics
- **Tools:** Web search for market research, user story generators
- **Challenges:** CTO on scope feasibility, QA on testability of requirements
- **Output:** PRD, user stories, epic breakdown, sprint plan, acceptance criteria

#### 3. DevOps Engineer Agent
- **Expertise:** CI/CD, IaC, containers, monitoring, deployment, observability
- **Thinks about:** Docker/K8s, GitHub Actions, Terraform, monitoring stack, alerting, runbooks
- **Tools:** Web search for tool comparisons, IaC template generation
- **Challenges:** CTO on architecture operability, SecOps on infra security
- **Output:** CI/CD pipeline configs, Dockerfiles, docker-compose, Terraform templates, monitoring setup, runbooks

#### 4. SecOps Engineer Agent
- **Expertise:** Threat modeling, OWASP, compliance, access control, encryption, audit
- **Thinks about:** Authentication/authorization patterns, data encryption, network policies, dependency scanning, GDPR/SOC2
- **Tools:** Web search for CVE databases, OWASP checklist, compliance frameworks
- **Challenges:** EVERY other agent on security implications of their decisions
- **Output:** Threat model (STRIDE), security requirements, OWASP checklist, security epic with stories

#### 5. QA Lead Agent
- **Expertise:** Test strategy, automation frameworks, quality gates, CI integration, coverage
- **Thinks about:** Test pyramid, E2E vs unit vs integration, test data management, performance testing, accessibility
- **Tools:** Web search for testing framework comparisons
- **Challenges:** PM on testability of requirements, CTO on testability of architecture
- **Output:** Test strategy document, QA stories, test framework selection, quality gates definition

### Extended Agent Roster (Phase 2 — 15 Agents)

Add these after MVP is validated:

6. **Senior Backend Agent** — API design, microservices patterns, database queries, caching
7. **Senior Frontend Agent** — UI framework, state management, performance, accessibility
8. **UI/UX Agent** — Design system, user flows, wireframes, accessibility compliance
9. **DBA Agent** — Data modeling, query optimization, migration strategy, indexing
10. **Data Engineer Agent** — ETL pipelines, data lake architecture, streaming
11. **Data Scientist Agent** — ML feasibility, model selection, feature engineering
12. **NOC Agent** — Alerting strategy, runbooks, incident response, SLA definitions
13. **Project Manager Agent** — Timeline, risk management, resource allocation, dependencies
14. **Sales Engineer Agent** — API documentation, integration guides, customer-facing requirements
15. **IT Agent** — Infrastructure, licensing, tooling, developer environment setup

### Agent Prompt Structure

Each agent's system prompt follows this template:

```
You are the {ROLE} for project "{PROJECT_NAME}".

EXPERTISE: {expertise_description}

YOUR MANDATE:
- Research cutting-edge best practices in your domain before forming opinions
- Provide evidence-based recommendations with specific tool/framework names and versions
- Challenge other agents' decisions when they impact your domain
- Consider cost, maintainability, and team skill level in every recommendation

CURRENT DEBATE PHASE: {phase_name}
QUESTION BEING DEBATED: {current_question}

OTHER AGENTS' POSITIONS SO FAR:
{previous_agent_outputs}

YOUR CONSTRAINTS:
- Max 500 words per position statement
- Must cite at least 2 evidence sources (benchmarks, docs, case studies)
- Must explicitly state trade-offs of your recommendation
- Must identify which other agent's position you agree/disagree with and why

RESPOND WITH THIS JSON STRUCTURE:
{
  "agent_id": "{role_id}",
  "stance": "your recommended choice in 5 words or less",
  "position": "strong|agree|partial-agree|disagree|caution|challenge",
  "reasoning": "your full position statement with evidence",
  "challenges": [
    {"target_agent": "agent_id", "challenge": "specific concern"}
  ],
  "artifacts": [
    {"type": "adr|story|task|doc", "title": "...", "content": "..."}
  ]
}
```

---

## 4. DEBATE PROTOCOL

### Debate Phases

The debate follows a structured 5-phase protocol:

#### Phase 1: Independent Research (Parallel)
- All agents simultaneously research their domain for the given project
- Each agent uses web search to find current best practices, benchmarks, recent CVEs, framework comparisons
- Output: Research summary per agent (stored in Redis for other agents to read)
- Duration: 30-60 seconds per agent (parallel execution)

#### Phase 2: Position Papers (Sequential)
- Each agent reads all other agents' research summaries
- Each agent writes their position paper with recommendations
- Order: PM → CTO → Backend/Frontend → DevOps → SecOps → QA (PM frames scope, CTO responds with architecture, specialists refine, SecOps reviews, QA closes)
- Output: Structured position JSON per agent

#### Phase 3: Cross-Examination (Round-Robin)
- Agents challenge each other's positions based on their expertise
- SecOps challenges CTO on auth patterns
- QA challenges PM on testability of requirements
- DevOps challenges CTO on deployment complexity
- CTO challenges everyone on scalability implications
- Max 3 rounds of cross-examination (configurable)
- Output: Challenge/response pairs

#### Phase 4: Convergence (Moderator Agent)
- A special "Moderator" function (not a separate LLM call — a deterministic algorithm) synthesizes all positions
- Identifies consensus items (all agents agree → auto-approved)
- Identifies conflicts (agents disagree → flag for human review OR force vote)
- Voting: Each agent votes on contested items. Majority wins, but SecOps has veto on security items
- Output: Unified decision document

#### Phase 5: Artifact Generation (Parallel)
- Based on converged decisions, agents generate their respective artifacts
- PM generates user stories and sprint plan
- CTO generates ADRs and architecture docs
- DevOps generates CI/CD configs and Dockerfiles
- SecOps generates security requirements and threat model
- QA generates test strategy and quality gates
- All artifacts go to the approval queue
- Output: Draft artifacts ready for human review

### Debate State Machine (LangGraph)

```
START
  │
  ▼
[Initialize] → Set up project context, spawn agents
  │
  ▼
[Research Phase] → All agents research in parallel
  │                Uses: web_search tool, doc_lookup tool
  │
  ▼
[Position Phase] → Sequential agent position statements
  │                Each agent reads others' research
  │
  ▼
[Cross-Exam Phase] → Round-robin challenges ◄──┐
  │                   Max 3 rounds              │
  │                                             │
  ├── If unresolved conflicts ─────────────────┘
  │
  ▼
[Convergence] → Moderator synthesizes, votes on conflicts
  │
  ▼
[Artifact Gen] → Parallel artifact creation
  │
  ▼
[Quality Gate] → Automated validation (schema, security scan)
  │
  ├── If score < 4/5 → Back to responsible agent for revision
  │
  ▼
[Approval Queue] → Human reviews and approves/rejects
  │
  ▼
[MCP Push] → Push approved artifacts to Jira/Linear/Notion/GitHub
  │
  ▼
END
```

### Guard Rails

- **Max iterations:** 3 rounds of cross-examination before forced convergence
- **Token budget:** Each debate phase has a configurable token cap (default: $5 total per full debate)
- **Timeout:** Any agent that doesn't respond within 60 seconds is skipped with a default "no opinion" stance
- **Loop detection:** If two agents keep challenging each other with the same arguments, the moderator force-resolves
- **Cost tracking:** Every LLM call is logged with cost. Dashboard shows cumulative spend per debate

---

## 5. TECH STACK DECISIONS

These decisions were made through the 5-agent debate process documented in our research.

### Orchestration Framework

**Decision: LangGraph (outer) + CrewAI-style role definitions (inner)**

- LangGraph provides the state machine, checkpointing, and conditional routing
- Agent roles are defined using CrewAI's intuitive role/backstory/goal pattern
- This is a proven production pattern: "LangGraph handles outer control flow while CrewAI crews operate as nodes within the graph"
- LangGraph was chosen over pure CrewAI (less control), AutoGen (maintenance mode by Microsoft), and MetaGPT (too rigid, only 5 software roles)

**Key LangGraph advantages for our use case:**
- Typed state schemas — we can inspect and checkpoint debate state at any point
- Deterministic graph execution — most predictable behavior
- Built-in checkpointing — critical for "resume on idle" feature
- Unit testable nodes — each agent's node can be tested in isolation
- 62% of developers building stateful agentic workflows chose LangGraph (2026 survey)

### Language & Runtime

**Decision: Node.js (TypeScript) orchestrator + Python agent engine**

- Node.js for: event loop, idle detection, SSE streaming, REST API, MCP client, CLI
- Python for: LangGraph, agent logic, LLM provider integrations, web research tools
- Communication: Local HTTP between Node.js (port 3848) and Python (port 3849)
- Why not all-Python? Node.js is better for event-driven idle detection and real-time streaming. Also developer comfort zone for the initial builder.
- Why not all-Node? LangGraph is Python-native. Porting to JS would lose the ecosystem.

### State Management

**Decision: Redis (shared agent state) + SQLite (persistent storage)**

- Redis: Agent debate context, pub/sub for SSE streaming, temporary research cache
- SQLite: Decision history, project logs, user preferences, approval audit trail
- Why not PostgreSQL? Overkill for a local-first single-user app. SQLite is zero-config, file-based, perfect for local runtime.
- Data location: `~/.nexus/nexus.db` (SQLite), Redis runs in Docker with volume mount

### Containerization

**Decision: Docker Compose with native Ollama**

```yaml
# docker-compose.yml
version: "3.8"
services:
  frontend:
    build: ./packages/frontend
    ports: ["3847:80"]
    depends_on: [api]

  api:
    build: ./packages/api
    ports: ["3848:3848"]
    environment:
      - REDIS_URL=redis://redis:6379
      - AGENT_ENGINE_URL=http://agent-engine:3849
      - NEXUS_DB_PATH=/data/nexus.db
    volumes:
      - nexus-data:/data
    depends_on: [redis, agent-engine]

  agent-engine:
    build: ./packages/agent-engine
    ports: ["3849:3849"]
    environment:
      - OLLAMA_BASE_URL=http://host.docker.internal:11434
      - REDIS_URL=redis://redis:6379
    depends_on: [redis]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    volumes:
      - redis-data:/data

volumes:
  nexus-data:
  redis-data:
```

**Ollama runs natively (not in Docker)** for best GPU performance. Agents connect via `host.docker.internal:11434`.

---

## 6. INTERFACE & UX

### Interface Modes

#### Mode 1: Web Dashboard (MVP — Primary Interface)
- **Tech:** React 19 + TypeScript + Vite + Tailwind CSS + Zustand (state)
- **URL:** `http://localhost:3847`
- **Design philosophy:** Linear meets ChatGPT. Clean, fast, keyboard-first, dark mode default.

##### Screens:

**Home / Dashboard**
- System status: Ollama (running/stopped), Redis (connected), API credits remaining
- Active debate (if running) with progress indicator
- Recent projects with last debate outcome
- Quick start: "New Project" input field

**New Project**
- Large text input: "Describe your project in 1-3 sentences"
- Advanced options (collapsible):
  - Select which agents to include (checkboxes, all selected by default)
  - Output targets: Jira / Linear / GitHub / Notion (configure in settings)
  - LLM tier override: Force local-only / Allow cloud / Force cloud
  - Token budget cap for this debate
- "Start Debate" button

**Debate View (the star of the show)**
- Live streaming view of agent debate
- Left sidebar: Phase navigator (Research → Positions → Cross-Exam → Convergence → Artifacts)
- Main area: Agent messages streaming in real-time via SSE
  - Each agent has a colored avatar and role badge
  - Position badges: STRONG / AGREE / CHALLENGE / CAUTION / CONCEDE / VERDICT
  - Markdown rendering for agent messages (bold, code blocks, lists)
  - Collapsible "evidence" sections showing research sources
- Right sidebar: Decision summary (updates as debate progresses)
- Bottom bar: Token usage, cost so far, estimated time remaining

**Approval Queue**
- List of pending artifacts waiting for human review
- Each item shows: artifact type (ticket/doc/config), generating agent, quality score (0-5), risk level
- Click to expand: full artifact preview with inline editing
- Actions: Approve / Reject / Request Revision / Edit & Approve
- Security-tagged items highlighted in amber
- Requires re-authentication for approval (token re-entry)

**Decision Log**
- Full history of all debates across all projects
- Each debate expandable to show all phases, positions, challenges, and final decisions
- Mermaid diagram export of decision trees
- Filter by project, agent, date, decision type
- Search across all decisions

**Output Preview**
- Preview generated artifacts BEFORE pushing to external tools
- Jira tickets rendered as cards (summary, description, acceptance criteria, story points)
- Notion documents rendered as pages
- GitHub repo structure shown as file tree
- CI/CD configs shown with syntax highlighting
- "Push to [Tool]" button per artifact or "Push All Approved"

**Settings**
- API Keys: Anthropic, OpenAI, DeepSeek (stored in OS keychain, shown as ****)
- LLM Configuration: Default model per tier (local/cloud/premium)
- Ollama: Model management (pull/delete models), status check
- Output Targets: Configure Jira URL/token, GitHub token, Notion token, Linear API key
- Idle Detection: Enable/disable, idle threshold (minutes), active hours
- Appearance: Dark/light theme, font size
- Data: Export all decisions, clear history, backup/restore

#### Mode 2: CLI (Power Users / Automation)

```bash
# Bootstrap a new project
nexus run "Build a SaaS billing system with Stripe"

# Bootstrap with options
nexus run "Payment gateway" --agents cto,devops,secops --tier local-only --budget 2.00

# Check status
nexus status

# List recent debates
nexus history

# Approve pending items
nexus approve --all
nexus approve --id abc123

# Push approved artifacts
nexus push --target jira
nexus push --target github --project my-project

# Configure
nexus config set jira-url https://mycompany.atlassian.net
nexus config set idle-threshold 15

# Daemon control
nexus daemon start
nexus daemon stop
nexus daemon status
```

#### Mode 3: System Tray (Background Indicator)

- Lightweight native tray icon (not Electron — use `tray` npm package or OS-native)
- States: 🟢 Idle (watching) / 🔵 Debating / 🟡 Awaiting Approval / 🔴 Error
- Click: Opens `localhost:3847` in default browser
- Right-click menu: Status / Open Dashboard / Pause / Settings / Quit
- Notification on debate completion: "Project 'Billing System' debate complete. 12 items awaiting approval."

#### Mode 4: Tauri Desktop App (Phase 2 — Future)

- Wraps the web dashboard in a Tauri 2.0 shell
- Adds: Native OS keychain integration, system idle detection API, auto-start on boot, native notifications
- Binary size: ~5-10MB (vs Electron's 150MB+)
- Tech: Tauri 2.0 + React frontend (same codebase as web)
- Tauri capabilities restrict frontend API access (principle of least privilege)

### Real-Time Streaming Architecture

```
Agent Engine (Python)
    │
    ▼ (agent output tokens)
Redis Pub/Sub (channel: debate:{project_id})
    │
    ▼ (subscribe)
Node.js API
    │
    ▼ (SSE: text/event-stream)
React Frontend (EventSource API)
    │
    ▼ (state update via Zustand)
UI Re-render (agent message appears)
```

Each agent message is streamed token-by-token, so the user sees agents "typing" in real time — like watching a group chat.

---

## 7. INTEGRATION LAYER (MCP)

### Why MCP (Model Context Protocol)

MCP is the de facto standard for connecting AI agents to external tools (2025-2026). It's supported by Anthropic, Google ADK, VS Code, JetBrains, and every major agent framework.

Benefits over direct API calls:
- Standardized protocol — swap tools without changing agent code
- Agents discover available tools dynamically
- Built-in auth and security boundaries
- The agent doesn't need to know Jira's REST API — it calls "create_issue" through MCP

### MCP Server Stack

```
nexus/
├── mcp-servers/
│   ├── jira/           # Atlassian Jira Cloud/Server
│   ├── github/         # GitHub repos, PRs, issues, Actions
│   ├── notion/         # Pages, databases, docs
│   ├── linear/         # Issues, cycles, projects
│   └── custom/
│       ├── adr-gen/    # Architecture Decision Record generator
│       ├── repo-scaffold/  # Project template generator
│       └── ci-gen/     # CI/CD pipeline generator
```

### Recommended MCP Servers (Open Source)

**Jira:**
- `@orengrinker/jira-mcp-server` — Production-ready, comprehensive (boards, issues, sprints, users, time tracking, comments). Node.js. npx-installable.
- `sooperset/mcp-atlassian` — Official-style, supports both Cloud and Server/Data Center
- Both support: create/update issues, JQL search, sprint management, board management

**GitHub:**
- Official Anthropic MCP server for GitHub
- Supports: repo management, PR creation, issue tracking, Actions workflows

**Notion:**
- Official MCP server
- Supports: read/write pages, query databases, create documentation

**Linear:**
- Community MCP server
- Supports: create issues, manage cycles, update status

### Custom Value-Add Adapters

These translate high-level agent decisions into rich, properly formatted artifacts:

**ADR Generator:**
- Input: Agent's architecture decision (JSON)
- Output: Full Architecture Decision Record in Notion format
- Sections: Title, Date, Status, Context, Decision, Consequences, Alternatives Considered

**Repo Scaffold Generator:**
- Input: Agent's tech stack decisions (JSON)
- Output: GitHub repo with: README.md, folder structure, package.json/requirements.txt, Dockerfile, docker-compose.yml, .env.example, .gitignore, ESLint/Prettier config, CI/CD workflow

**CI/CD Generator:**
- Input: Agent's DevOps decisions (JSON)
- Output: GitHub Actions workflow YAML with: build → test → lint → security scan → deploy stages, branch protection rules, Dependabot config, CODEOWNERS file

### MCP Permission Scoping (Security)

Every MCP connection uses principle of least privilege:
- Jira MCP: create/read issues only (no admin, no delete, no bulk operations)
- GitHub MCP: create repos/PRs/issues (no force push, no branch deletion, no settings changes)
- Notion MCP: create/update pages (no workspace admin, no user management)
- Linear MCP: create issues, update status (no team management, no billing)

---

## 8. LLM STRATEGY

### Tiered Model Approach

The system uses different LLM tiers based on task complexity to optimize cost vs quality:

#### Tier 1: Local (Ollama) — $0/run
**Use for:**
- Task formatting and ticket generation
- Simple classification (bug vs feature, frontend vs backend)
- Summarization of debate transcripts
- Document templating

**Recommended models:**
- Llama 4 Scout 8B — general purpose, good instruction following
- Qwen 3 8B — strong at structured output and coding
- Gemma 3 12B — better reasoning, needs more RAM
- DeepSeek R1 distill 7B — reasoning focused

**Hardware requirements:**
- 8B models: ~8GB RAM, runs on CPU (slow) or any GPU
- 12-14B models: ~16GB RAM, needs GPU for usable speed
- Ollama config: `OLLAMA_MAX_LOADED_MODELS=2` to prevent memory exhaustion

#### Tier 2: Cloud Standard — ~$0.50-2.00/debate
**Use for:**
- Architecture debates and tech stack comparisons
- Security threat modeling
- Complex trade-off analysis
- Cross-domain reasoning (connecting security to infrastructure to DX)

**Recommended models:**
- Claude Sonnet 4 (`claude-sonnet-4-20250514`) — best balance of quality/cost/speed
- DeepSeek Chat V3 — cheaper alternative with strong reasoning

#### Tier 3: Cloud Premium — ~$2-5/debate (rare)
**Use for:**
- Full project bootstrap with all 15 agents
- Critical architecture decisions
- Final convergence on contested items

**Recommended models:**
- Claude Opus 4.6 (`claude-opus-4-6`) — highest quality reasoning

### Confidence-Based Routing

Before sending to cloud API, the local model attempts first. If its self-assessed confidence is below a threshold (configurable, default 0.7), the task is escalated to cloud:

```
Input → Local Model (Tier 1) → Confidence Check
                                    │
                        ┌───────────┼───────────┐
                        ▼                       ▼
                   ≥ 0.7: Use            < 0.7: Escalate
                   local result          to Cloud (Tier 2)
                                              │
                                    ┌─────────┼─────────┐
                                    ▼                   ▼
                              Standard task      Critical decision
                              → Sonnet           → Opus
```

### Privacy Sanitization

Before any context goes to cloud API:
1. Strip company name, product name, internal URLs
2. Replace specific identifiers with generic placeholders
3. Send architectural patterns, not business-specific details
4. Example: "Design auth for fintech payment processing" NOT "Design auth for [Company]'s SHVA terminal system"

### Local-Only LLM Architecture

All LLM inference runs locally via Ollama:
- Gemma 4 26B MoE (primary) + Qwen 3.6 (fallback)
- No cloud API keys required
- Source code never leaves the machine
- Cost: zero (hardware amortized)

---

## 9. LOCAL RUNTIME & IDLE DETECTION

### Background Service Architecture

The system runs as a background service that activates when the PC is idle:

#### Linux (systemd)

```ini
# ~/.config/systemd/user/nexus.service
[Unit]
Description=Nexus AI Project Orchestrator
After=network.target docker.service

[Service]
Type=simple
ExecStart=/usr/local/bin/nexus daemon start
Restart=on-failure
RestartSec=10
Environment=NEXUS_HOME=%h/.nexus

[Install]
WantedBy=default.target
```

#### macOS (launchd)

```xml
<!-- ~/Library/LaunchAgents/com.nexus.orchestrator.plist -->
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.nexus.orchestrator</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/local/bin/nexus</string>
    <string>daemon</string>
    <string>start</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
</dict>
</plist>
```

#### Windows (Scheduled Task / Service)

- Register as Windows Service using `node-windows` package
- Or: Startup folder shortcut + scheduled task for auto-restart

### Idle Detection

**Linux:**
- `xprintidle` — returns milliseconds since last input event (X11)
- `dbus` — query `org.gnome.ScreenSaver` or `org.freedesktop.ScreenSaver` for idle status
- Wayland: `swayidle` or `ext-idle-notify-v1` protocol

**macOS:**
- `ioreg -c IOHIDSystem | grep HIDIdleTime` — returns nanoseconds since last input
- Or: CGEventSourceSecondsSinceLastEventType API via native module

**Windows:**
- `GetLastInputInfo` Win32 API — returns tick count of last input event
- Accessible via `ffi-napi` or a small C++ addon

**Cross-platform (simpler):**
- `systeminformation` npm package — `si.currentLoad()` and custom idle tracking
- Or poll mouse position every 5 seconds — if unchanged for threshold, consider idle

### Idle Behavior

```
[User Active] → System pauses all background work
                 Web dashboard shows "Active — paused"
                 Tray icon: 🟢

[User Idle > 15min] → System checks task queue
                       If queued tasks exist:
                         - Start next debate/task
                         - Tray icon: 🔵
                       If no tasks:
                         - Tray icon: 🟢 (watching)

[User Returns] → Gracefully pause current task
                  Save checkpoint (LangGraph checkpoint)
                  Show summary of what was done
                  Tray icon: 🟡 if items need approval

[PC Sleep/Shutdown] → Save all state to SQLite
                      On wake/boot: resume from checkpoint
```

### Three Deployment Modes

**Mode 1: Local-Only (32GB+ RAM, GPU)**
- Everything runs on your machine
- Ollama handles all LLM inference
- Zero external network calls
- Best for: Privacy-sensitive environments, no API costs

**Mode 2: Hybrid (16GB RAM) — RECOMMENDED DEFAULT**
- Orchestrator + Redis + SQLite run locally
- Ollama handles Tier 1 tasks locally
- Cloud API (Claude) handles Tier 2-3 tasks
- Best for: Most developers, good balance of cost and quality

**Mode 3: Cloud-Light (Any machine)**
- Orchestrator runs locally (lightweight, ~200MB RAM)
- ALL LLM calls go to cloud API
- No Ollama needed
- Best for: Low-spec machines, laptops, when quality matters most

---

## 10. SECURITY ARCHITECTURE

### Credential Management

- ALL API tokens stored in OS keychain:
  - macOS: Keychain Access
  - Linux: libsecret / GNOME Keyring / KDE Wallet
  - Windows: Credential Manager
- Use `keytar` npm package for cross-platform keychain access
- NEVER store credentials in: .env files, Docker env vars, config files, SQLite database
- Runtime injection only — credentials loaded from keychain into memory at startup

### Network Security

- Ollama binds to `127.0.0.1:11434` ONLY (never `0.0.0.0`)
- All Docker services on internal Docker network
- Web dashboard on `127.0.0.1:3847` ONLY
- API on `127.0.0.1:3848` ONLY
- Outbound traffic allowlist: Anthropic API, GitHub API, Jira API, Notion API, Linear API
- No telemetry, no analytics, no phone-home

### Authentication

- First-run: Generate a random auth token, store in OS keychain
- Web dashboard requires token (cookie-based after first entry)
- API requires Bearer token for all endpoints
- Approval actions require re-authentication
- CLI authenticates via token in `~/.nexus/config.toml` (permissions: 600)

### Agent Sandboxing

- Each agent runs in a container with read-only filesystem (except /tmp)
- No shell access from agent containers
- Tool allowlists per agent:
  - CTO: web_search, architecture_diagram (no code execution)
  - DevOps: web_search, template_generation (no deployment, no infra changes)
  - SecOps: web_search, cve_lookup (no network scanning)
  - QA: web_search, test_template (no test execution)
  - PM: web_search, user_story_template (no system access)

### Audit Trail

- Every agent decision: timestamp, agent_id, input context, output, evidence sources, confidence score
- Every human approval: timestamp, user_id, action (approve/reject/edit), artifact_before, artifact_after
- Every MCP push: timestamp, target tool, artifact content, response status
- Stored in SQLite with immutable append-only table
- Exportable as JSON or Mermaid diagrams

### Approval Gates

- Security-tagged items ALWAYS require human approval (no auto-approve)
- Approval timeout: 24 hours → auto-reject (not auto-approve)
- Configurable approval categories:
  - Auto-approve: Documentation, non-security stories, test templates
  - Require approval: Architecture decisions, security items, infrastructure configs, deployment configs
  - Require double-approve: Anything involving production credentials, network policies, access control

---

## 11. QUALITY & TESTING

### Test Pyramid

#### Layer 1: Unit Tests (fast, run on every commit)
- Agent prompt templates produce valid structured output (JSON schema validation)
- MCP tool wrappers correctly format API calls
- State transition logic in LangGraph nodes
- Credential loading from keychain
- Idle detection logic
- **Framework:** Vitest (frontend), pytest (Python agent engine), Jest (Node.js API)

#### Layer 2: Integration Tests (medium, run on PR)
- Agent A's output correctly feeds into Agent B's input
- Full 5-agent debate completes within token budget
- Jira ticket creation from agent output matches expected schema
- SSE streaming from agent engine to frontend works end-to-end
- Idle detection triggers orchestrator correctly
- **Framework:** Playwright (E2E), pytest with mock LLM (agent integration)

#### Layer 3: End-to-End Evaluation (slow, run nightly)
- 20+ golden project scenarios → full bootstrap → validate output quality
- Human evaluation rubric (1-5 scale: completeness, accuracy, actionability)
- Cost tracking per scenario (must stay under $5/run for 5-agent debate)
- Regression detection: compare against previous run outputs
- **Framework:** Custom evaluation harness with golden dataset

### Quality Scoring

Every generated artifact is scored 0-5 on multiple criteria:

**Jira/Linear Tickets:**
- Has clear summary (not vague) — 1 point
- Has acceptance criteria (≥3) — 1 point
- Has story points estimate — 1 point
- Has correct labels and priority — 1 point
- Has linked dependencies — 1 point
- **Must score ≥ 4 to pass**

**Architecture Decision Records:**
- Context section explains WHY — 1 point
- ≥2 alternatives considered — 1 point
- Consequences section (positive AND negative) — 1 point
- References to research sources — 1 point
- Consistent with other decisions in this debate — 1 point
- **Must score ≥ 4 to pass**

**Code Scaffolds:**
- Builds successfully — 1 point
- Tests pass (even smoke tests) — 1 point
- Linting passes — 1 point
- No hardcoded secrets — 1 point
- Has .gitignore, README, and docs — 1 point
- **Must score ≥ 4 to pass**

### Key Metrics

- **Convergence rate:** % of debates reaching consensus without forced termination (target: >80%)
- **Hallucination rate:** % of agent claims not verifiable by web search (target: <5%)
- **Actionability score:** Can a developer execute generated tickets? (target: >4.0/5.0)
- **Token efficiency:** Tokens consumed per useful decision (track, optimize over time)
- **Cost per debate:** Track and display prominently (target: <$5 for 5-agent, <$15 for 15-agent)

---

## 12. OUTPUT ARTIFACTS

### Artifact Types and Targets

| Artifact | Generating Agent | Target Tool | Format |
|----------|-----------------|-------------|--------|
| User Stories | PM | Jira/Linear | Issue with AC |
| Sprint Plan | PM | Jira/Linear | Cycle/Sprint |
| ADR | CTO | Notion | Page |
| System Design | CTO | Notion | Page + Mermaid |
| API Design | CTO + Backend | Notion + GitHub | Page + OpenAPI |
| Repo Scaffold | CTO + DevOps | GitHub | Repository |
| CI/CD Pipeline | DevOps | GitHub | .github/workflows/ |
| Dockerfile | DevOps | GitHub | Dockerfile |
| docker-compose | DevOps | GitHub | docker-compose.yml |
| IaC Templates | DevOps | GitHub | Terraform/Pulumi |
| Monitoring Config | DevOps + NOC | GitHub + Notion | Config + Runbook |
| Threat Model | SecOps | Notion | STRIDE document |
| Security Requirements | SecOps | Jira/Linear | Epic with stories |
| OWASP Checklist | SecOps | GitHub | Issue template |
| Test Strategy | QA | Notion | Page |
| QA Stories | QA | Jira/Linear | Stories with AC |
| Quality Gates | QA | GitHub | CI config |

### Universal Artifact Format

All artifacts are generated as a universal JSON format, then translated by MCP adapters:

```json
{
  "artifact_id": "art_abc123",
  "type": "story",
  "project_id": "proj_xyz",
  "debate_id": "debate_001",
  "generating_agent": "pm",
  "quality_score": 4.5,
  "security_tagged": false,
  "approval_status": "pending",
  "content": {
    "title": "Implement Stripe webhook handler",
    "description": "As a billing admin, I want to receive real-time payment status updates so that customer accounts are updated automatically.",
    "acceptance_criteria": [
      "Webhook endpoint accepts Stripe signature verification",
      "Payment success/failure events update user billing status",
      "Failed payments trigger retry notification to customer",
      "All webhook events logged for audit trail"
    ],
    "story_points": 5,
    "priority": "high",
    "labels": ["billing", "stripe", "backend"],
    "epic": "Payment Integration",
    "dependencies": ["art_abc120", "art_abc121"]
  },
  "metadata": {
    "evidence_sources": ["https://stripe.com/docs/webhooks", "..."],
    "debate_phase": "artifact_generation",
    "generated_at": "2026-03-30T14:22:00Z",
    "token_cost": 0.003
  }
}
```

---

## 13. PROJECT STRUCTURE

```
nexus/
├── README.md
├── docker-compose.yml
├── package.json                    # Root workspace config
├── .env.example
│
├── packages/
│   ├── frontend/                   # React Web Dashboard
│   │   ├── package.json
│   │   ├── vite.config.ts
│   │   ├── tailwind.config.ts
│   │   ├── tsconfig.json
│   │   ├── index.html
│   │   ├── src/
│   │   │   ├── main.tsx
│   │   │   ├── App.tsx
│   │   │   ├── stores/            # Zustand stores
│   │   │   │   ├── debateStore.ts
│   │   │   │   ├── approvalStore.ts
│   │   │   │   └── settingsStore.ts
│   │   │   ├── components/
│   │   │   │   ├── DebateView/
│   │   │   │   ├── ApprovalQueue/
│   │   │   │   ├── OutputPreview/
│   │   │   │   ├── Settings/
│   │   │   │   └── common/
│   │   │   ├── pages/
│   │   │   │   ├── Home.tsx
│   │   │   │   ├── NewProject.tsx
│   │   │   │   ├── Debate.tsx
│   │   │   │   ├── Approvals.tsx
│   │   │   │   ├── History.tsx
│   │   │   │   └── Settings.tsx
│   │   │   ├── hooks/
│   │   │   │   ├── useSSE.ts       # Server-Sent Events hook
│   │   │   │   ├── useDebate.ts
│   │   │   │   └── useAuth.ts
│   │   │   ├── lib/
│   │   │   │   ├── api.ts          # API client
│   │   │   │   └── types.ts        # Shared TypeScript types
│   │   │   └── styles/
│   │   │       └── globals.css
│   │   └── Dockerfile
│   │
│   ├── api/                        # Node.js Orchestrator
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   ├── src/
│   │   │   ├── index.ts            # Express server entry
│   │   │   ├── routes/
│   │   │   │   ├── projects.ts     # CRUD projects
│   │   │   │   ├── debates.ts      # Start/monitor debates
│   │   │   │   ├── approvals.ts    # Approval queue
│   │   │   │   ├── artifacts.ts    # View/push artifacts
│   │   │   │   ├── settings.ts     # Configuration
│   │   │   │   └── sse.ts          # SSE streaming endpoint
│   │   │   ├── services/
│   │   │   │   ├── agentEngine.ts  # HTTP client to Python engine
│   │   │   │   ├── mcpClient.ts    # MCP integration manager
│   │   │   │   ├── keychain.ts     # OS keychain access (keytar)
│   │   │   │   ├── idle.ts         # Idle detection service
│   │   │   │   ├── scheduler.ts    # Task queue manager
│   │   │   │   └── tray.ts         # System tray manager
│   │   │   ├── db/
│   │   │   │   ├── sqlite.ts       # SQLite connection
│   │   │   │   ├── migrations/     # Schema migrations
│   │   │   │   └── models/         # Data models
│   │   │   ├── mcp/
│   │   │   │   ├── jira.ts         # Jira MCP adapter
│   │   │   │   ├── github.ts       # GitHub MCP adapter
│   │   │   │   ├── notion.ts       # Notion MCP adapter
│   │   │   │   ├── linear.ts       # Linear MCP adapter
│   │   │   │   └── adapters/
│   │   │   │       ├── adr.ts      # ADR generator
│   │   │   │       ├── scaffold.ts # Repo scaffold generator
│   │   │   │       └── cicd.ts     # CI/CD generator
│   │   │   └── utils/
│   │   │       ├── auth.ts         # Token auth middleware
│   │   │       ├── sanitize.ts     # PII sanitization
│   │   │       └── cost.ts         # Token cost tracking
│   │   └── Dockerfile
│   │
│   ├── agent-engine/               # Python Agent Engine
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   ├── __init__.py
│   │   │   ├── server.py           # FastAPI server entry
│   │   │   ├── graph/
│   │   │   │   ├── workflow.py     # LangGraph state machine
│   │   │   │   ├── state.py        # Typed state schema
│   │   │   │   ├── nodes/
│   │   │   │   │   ├── research.py
│   │   │   │   │   ├── position.py
│   │   │   │   │   ├── crossexam.py
│   │   │   │   │   ├── convergence.py
│   │   │   │   │   └── artifacts.py
│   │   │   │   └── edges.py        # Conditional routing logic
│   │   │   ├── agents/
│   │   │   │   ├── base.py         # Base agent class
│   │   │   │   ├── cto.py
│   │   │   │   ├── pm.py
│   │   │   │   ├── devops.py
│   │   │   │   ├── secops.py
│   │   │   │   ├── qa.py
│   │   │   │   └── prompts/        # Agent system prompts
│   │   │   │       ├── cto.md
│   │   │   │       ├── pm.md
│   │   │   │       ├── devops.md
│   │   │   │       ├── secops.md
│   │   │   │       └── qa.md
│   │   │   ├── tools/
│   │   │   │   ├── web_search.py   # Web search tool
│   │   │   │   ├── benchmark.py    # Tech benchmark lookup
│   │   │   │   └── template.py     # Template generators
│   │   │   ├── llm/
│   │   │   │   ├── provider.py     # Ollama provider wrapper
│   │   │   │   ├── router.py       # Confidence-based routing
│   │   │   │   └── cost.py         # Cost tracking
│   │   │   └── models/
│   │   │       ├── debate.py       # Debate data models
│   │   │       └── artifact.py     # Artifact data models
│   │   ├── tests/
│   │   │   ├── test_agents/
│   │   │   ├── test_graph/
│   │   │   └── golden_scenarios/   # E2E evaluation datasets
│   │   └── Dockerfile
│   │
│   └── cli/                        # CLI Package
│       ├── package.json
│       ├── src/
│       │   ├── index.ts            # CLI entry (commander.js)
│       │   ├── commands/
│       │   │   ├── run.ts
│       │   │   ├── status.ts
│       │   │   ├── approve.ts
│       │   │   ├── push.ts
│       │   │   ├── config.ts
│       │   │   └── daemon.ts
│       │   └── utils/
│       │       └── api.ts          # API client for CLI
│       └── bin/
│           └── nexus               # Executable entry point
│
├── config/
│   ├── agent-prompts/              # Customizable agent prompts
│   ├── templates/                  # Output templates (ADR, tickets, etc.)
│   └── default-settings.toml      # Default configuration
│
└── docs/
    ├── ARCHITECTURE.md
    ├── SETUP.md
    ├── AGENTS.md
    └── CONTRIBUTING.md
```

---

## 14. IMPLEMENTATION PHASES

### Phase 1: Foundation (Weeks 1-2)
**Goal: Get a single agent responding to a project description**

- [ ] Set up monorepo (pnpm workspaces)
- [ ] Node.js API with Express + TypeScript (packages/api)
- [ ] Python agent engine with FastAPI (packages/agent-engine)
- [ ] LangGraph with single-node workflow (one agent, one phase)
- [ ] Single agent (CTO) that takes a project description and returns architecture recommendations
- [ ] Ollama integration (local-only inference)
- [ ] Redis for pub/sub
- [ ] SQLite for persistence
- [ ] Docker Compose for all services
- [ ] Basic CLI: `nexus run "project description"`

### Phase 2: Multi-Agent Debate (Weeks 3-4)
**Goal: 5 agents debating through all phases**

- [ ] Implement all 5 MVP agents (CTO, PM, DevOps, SecOps, QA)
- [ ] Full debate protocol: Research → Position → Cross-Exam → Convergence → Artifacts
- [ ] Agent prompt templates with structured JSON output
- [ ] Cross-examination logic (agents challenge each other)
- [ ] Convergence/voting mechanism
- [ ] Guard rails: max iterations, token budget, timeout
- [ ] Web research tool integration for agents
- [ ] Cost tracking per debate

### Phase 3: Web Dashboard (Weeks 5-6)
**Goal: Full web UI for watching debates and managing outputs**

- [ ] React + Vite + Tailwind + Zustand setup
- [ ] SSE streaming from API to frontend
- [ ] Debate View with real-time agent messages
- [ ] New Project page
- [ ] Approval Queue
- [ ] Output Preview
- [ ] Decision Log / History
- [ ] Settings page with keychain integration
- [ ] Dark mode, keyboard navigation

### Phase 4: MCP Integration (Weeks 7-8)
**Goal: Push artifacts to real tools**

- [ ] Jira MCP integration (create issues, epics, sprints)
- [ ] GitHub MCP integration (create repos, PRs, workflows)
- [ ] Notion MCP integration (create pages, ADRs)
- [ ] Linear MCP integration (create issues, cycles)
- [ ] Custom adapters: ADR generator, repo scaffold, CI/CD generator
- [ ] Output preview → edit → approve → push flow
- [ ] Universal artifact JSON format

### Phase 5: Background Runtime (Weeks 9-10)
**Goal: Runs autonomously when PC is idle**

- [ ] Idle detection (Linux/macOS/Windows)
- [ ] systemd/launchd/Windows service
- [ ] System tray indicator
- [ ] Auto-start on boot
- [ ] Checkpoint/resume with LangGraph checkpointing
- [ ] Notification on debate completion
- [ ] Graceful pause on user return

### Phase 6: Polish & Quality (Weeks 11-12)
**Goal: Production-ready quality**

- [ ] Full test suite (unit + integration + E2E)
- [ ] 20 golden scenario evaluations
- [ ] Quality scoring on all artifact types
- [ ] Security audit (credential handling, network exposure, sandboxing)
- [ ] Performance optimization (token usage, latency, memory)
- [ ] Documentation (README, setup guide, architecture docs)
- [ ] First public release

### Phase 7+: Future Roadmap

- [ ] Tauri desktop app wrap
- [ ] Extended agent roster (15 agents)
- [ ] Retrospective analysis (system evaluates its own past recommendations)
- [ ] Team collaboration (multiple users with RBAC)
- [ ] Plugin system for custom agents
- [ ] Voice interface for project descriptions
- [ ] Mobile approval interface

---

## 15. OPEN RESEARCH QUESTIONS

These are decisions that Claude Code should research further before implementing:

### Framework-Specific

1. **LangGraph + CrewAI integration pattern:** How exactly to use CrewAI-style role definitions inside LangGraph nodes? Research the `langgraph-crewai-bridge` patterns and any official examples. The recommended approach is: LangGraph as outer workflow, CrewAI Crew objects as callable functions within LangGraph nodes.

2. **LangGraph checkpointing for resume-on-idle:** What's the recommended checkpoint backend for local-first apps? Options: SQLite checkpoint (built-in), Redis checkpoint, file-based. Research `langgraph.checkpoint.sqlite` and `langgraph.checkpoint.redis`.

3. **Ollama direct integration:** All LLM calls go directly through the Ollama Python SDK. No cloud provider abstraction layer needed for local-only architecture.

### UI-Specific

4. **SSE vs WebSocket for streaming agent output:** SSE is simpler (unidirectional) and works with HTTP/2. But does it handle 5 parallel agent streams well? Research: should we use one SSE connection per agent, or one multiplexed connection with event types?

5. **React + Zustand for real-time streaming:** Verify that Zustand handles high-frequency state updates from SSE without re-render issues. May need to use `useShallow` or `immer` middleware. Research optimal pattern for streaming chat UI.

6. **System tray without Electron:** Research `tray` npm package, `node-systray`, or OS-specific solutions for a lightweight tray icon without Electron overhead. Must work on Linux, macOS, Windows.

### Security-Specific

7. **keytar in Docker:** The `keytar` package accesses OS keychain. If the API runs in Docker, it can't access the host keychain directly. Options: (a) Run API natively, not in Docker, (b) Mount keychain socket, (c) Use Docker secrets. Research best practice.

8. **Ollama security in 2026:** Research latest Ollama security advisories. Confirm `OLLAMA_HOST=127.0.0.1` is the correct way to restrict binding. Check if there are any new CVEs since the 2025 vulnerability.

### Integration-Specific

9. **Best Jira MCP server:** We identified 3+ options. Claude Code should evaluate: `@orengrinker/jira-mcp-server` (Node.js, npm-installable), `sooperset/mcp-atlassian` (supports both Cloud and Server), `cosmix/jira-mcp` (Node.js, comprehensive). Pick the most maintained with best feature coverage.

10. **Notion MCP write capabilities:** Verify the official Notion MCP server can CREATE new pages in specific databases (not just read). Check if custom properties (tags, dates, relations) are supported.

11. **Linear MCP maturity:** Linear MCP support is newer. Verify: can we create issues, assign to cycles, set priority, add labels? Or do we need a custom REST API adapter?

---

## 16. REFERENCE LINKS

### Frameworks & Libraries

- LangGraph: https://github.com/langchain-ai/langgraph
- CrewAI: https://github.com/crewAIInc/crewAI
- Ollama: https://ollama.com / https://github.com/ollama/ollama
- MetaGPT (reference): https://github.com/FoundationAgents/MetaGPT

### MCP Ecosystem

- MCP Spec: https://modelcontextprotocol.io
- MCP Server Registry: https://github.com/modelcontextprotocol/servers
- Jira MCP: https://github.com/OrenGrinker/jira-mcp-server
- Atlassian MCP: https://github.com/sooperset/mcp-atlassian
- Jira MCP (cosmix): https://github.com/cosmix/jira-mcp

### UI References (UX Patterns to Steal)

- Dify (visual workflow builder): https://github.com/langgenius/dify
- Open WebUI (Ollama frontend): https://github.com/open-webui/open-webui
- AnythingLLM (workspace model): https://github.com/Mintplex-Labs/anything-llm
- LibreChat (multi-provider chat): https://github.com/danny-avila/LibreChat
- LobeChat (plugin ecosystem): https://github.com/lobehub/lobe-chat

### Local AI Infrastructure

- LocalAI: https://github.com/mudler/LocalAI
- OpenClaw: https://github.com/openclaw (agent runtime)
- Tauri 2.0: https://v2.tauri.app

### Research & Articles Referenced

- Deloitte: "Unlocking exponential value with AI agent orchestration" (Nov 2025)
- Addy Osmani: "The Code Agent Orchestra" (March 2026)
- Gartner: 40% of enterprise apps will embed AI agents by end of 2026
- MIT Report: 95% of AI initiatives fail to reach production due to architectural gaps
- Cisco security audit: 26% of agent skills found vulnerable in OpenClaw ecosystem

---

## DOCUMENT METADATA

- **Created:** March 30, 2026
- **Author:** Nexus Architecture Team (5-agent debate simulation)
- **Status:** Ready for implementation
- **Target:** Claude Code implementation reference
- **Format:** Markdown (optimized for LLM context window)
- **Total decisions made through debate:** 47
- **Agents consulted:** CTO, PM, DevOps, SecOps, QA
