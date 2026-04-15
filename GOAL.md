# Virtual Software Company — GOAL.md

**Project:** Virtual Software Company (VSC)
**Framework:** Microsoft Agent Framework (MAF) v1.0+
**Model Provider:** MiniMax / MiniMax-M2.7 — base URL `https://api.minimax.io/anthropic`; key in vault at `env:vsc-minimax`; env vars `ANTHROPIC_API_KEY` + `ANTHROPIC_CHAT_MODEL_ID=MiniMax-M2.7` (standard MAF vars) + `OPENAI_API_KEY` (MiniMax key, OpenAI-format) + `ANTHROPIC_BASE_URL=https://api.minimax.io/anthropic`; uses `AsyncAnthropic` with custom `base_url` passed to `AnthropicClient`
**Language:** Python 3.10+
**Owner:** Agate (builder), Kyle (architect/spec writer)

---

## Vision

A simulated software company staffed entirely by AI agents, running on a local development workstation. The company has distinct roles (architect, coder, reviewer, tester), follows a structured development process (spec → implement → review → test), and defers major decisions to a human operator acting as CEO/board. The company can take a feature request and independently produce working, tested code — while the human stays in control of scope, quality, and direction.

This is not a chatbot. It is a crew.

---

## Why Microsoft Agent Framework

- **Workflow patterns** (Sequential, Handoff, GroupChat, Magentic One) map directly to company roles and processes
- **Checkpointing** enables long-running work to survive restarts
- **Human-in-the-loop** via `ctx.request_info()` and tool approval modes gives the human operator real control
- **Typed tool system** (`@tool`, Pydantic) reduces hallucinated tool calls vs. raw JSON schema
- **A2A protocol** enables future multi-host deployment
- MAF is the direct successor to both Semantic Kernel and AutoGen — the two frameworks previously attempted

---

## Company Structure

```
Human Operator (CEO)
  |
  +-- Coordinator Agent (Magentic One Manager)
  |     |
  |     +-- Architect Agent (spec writing, design)
  |     +-- Coder Agent (implementation)
  |     +-- Reviewer Agent (code review, acceptance)
  |     +-- Tester Agent (test writing, test execution)
  |     +-- Infra Agent (build, deploy, tooling)
  |
  +-- Tool Layer (filesystem, git, shell, editor)
  +-- Memory Layer (project context, company memory)
  +-- Approval Gateway (human-in-the-loop decisions)
```

### Roles

| Role | MAF Pattern | Responsibility |
|------|-------------|----------------|
| **Coordinator** | `MagenticBuilder` with manager | Plans work, delegates to specialists, reviews plans with human, handles stalls |
| **Architect** | `HandoffBuilder` specialist | Writes SPEC.md from feature requests, maintains architecture docs |
| **Coder** | `HandoffBuilder` specialist | Implements features per spec, writes code files |
| **Reviewer** | `HandoffBuilder` specialist | Reviews code quality, flags issues, approves or rejects |
| **Tester** | `HandoffBuilder` specialist | Writes and runs tests, verifies behavior against spec |
| **Infra** | `HandoffBuilder` specialist | Build tooling, CI scripts, dev environment setup |
| **Human Operator** | External | Approves specs, approves architectural decisions, resolves disputes, controls scope |

---

## Development Process (Sequential Workflow)

```
Feature Request
      |
      v
[1] SPECIFICATION  (Architect Agent)
      |  Produces: SPEC.md with requirements, behavior, acceptance criteria
      v
[2] IMPLEMENTATION  (Coder Agent)
      |  Produces: Code files, updated SPEC.md with implementation notes
      v
[3] CODE REVIEW  (Reviewer Agent)
      |  Produces: Review report (approve / request changes / reject)
      v
[4] TESTING  (Tester Agent)
      |  Produces: Test files, test execution report
      v
[5] DELIVERY  (Coordinator + Human)
       Produces: Merged code, signed-off feature
```

At each handoff, the **Reviewer Agent** can route back to IMPLEMENTATION (changes requested) or reject entirely. The **Human Operator** can pause at any `RequestInfo` boundary to approve/reject/redirect.

---

## Roadmap — Phases

### Phase 0: Foundation (DO NOT SKIP)
**Goal:** Verify the framework works for this use case before building anything real.

- MAF environment setup, dependency verification
- 1 warm-up project: single-agent task (write a spec, write a Python file, verify it on disk)
- Tool reliability testing: filesystem writes, git operations, shell commands
- Identify framework gaps and workarounds before they block Phase 1

**Exit criteria:** One end-to-end run of SPEC → CODE → FILE ON DISK using MAF, without custom hacks.

### Phase 1: MVP Company (3-Agent Sequential Pipeline)
**Goal:** Minimum viable company — spec → code → review, fully automated, no parallelization.

- **No Coordinator agent yet.** The human operator acts as coordinator via `request_info()` gates. The dedicated Coordinator agent is built in Phase 2.
- SequentialBuilder pipeline: Architect → Coder → Reviewer (no separate Tester agent — Reviewer runs tests)
- Shared working directory per project
- Filesystem tool layer (read/write files, run shell commands)
- Checkpointing enabled — pipeline survives restart mid-task
- Human operator in the loop: must approve SPEC.md before coding begins
- Logging and observability: all agent messages logged to file

> **Note:** Phase 1 uses the human operator as the coordinator. We defer building the Coordinator agent until Phase 2. The human uses `request_info()` gates to approve/reject at each boundary.

**Exit criteria:** Human approves a spec → Coder produces code → Reviewer approves → code is on disk.

### Phase 2: Multi-Agent Specialization
**Goal:** Introduce the full company roster with distinct specialist agents.

- Architect, Coder, Reviewer, Tester as distinct `HandoffBuilder` participants
- Coordinator uses `with_plan_review(enable=True)` for human approval of SPEC
- Tool layer expanded: git commit per stage, branch management
- Memory layer: project context provider (reads existing codebase, maintains context across agent handoffs)
- Testing agent: writes unit tests alongside code, runs them, reports results

**Exit criteria:** Feature request → full pipeline → tested code on a branch.

### Phase 3: Parallelization & Scaling
**Goal:** Multiple features in parallel, larger teams.

- `ConcurrentBuilder` for parallel feature development
- Multiple concurrent pipelines with result aggregation
- Infra agent: manages branches, handles merge conflicts, coordinates PRs
- A2A protocol: enable inter-host communication for scaling beyond single machine
- Long-term memory: Mem0 or Redis-backed context providers

**Exit criteria:** Two independent features developed simultaneously, both reaching delivery.

### Phase 4: Reliability Hardening
**Goal:** Production-quality reliability for real use.

- Comprehensive test suite for all custom tools
- Agent loop detection and circuit breakers
- Error recovery: checkpoint restore after failures
- Telemetry and observability: structured logs, trace aggregation
- Human operator dashboard: approve queue, active pipelines, metrics

**Exit criteria:** 10 consecutive fully automated feature deliveries with no human intervention required beyond initial approval.

---

## Key Risks

| Risk | Likelihood | Mitigation |
|------|-----------|------------|
| Tool calling hallucinations (wrong tool names, bad args) | High | Typed `@tool` decorators, Pydantic validation, middleware guardrails, human approval on file-destructive operations |
| Infinite loops (agents talking in circles) | High | `max_rounds` caps, checkpointing, circuit breakers, mandatory human approval gates |
| Context loss at handoff (spec → code loses detail) | High | Structured output (JSON), context providers that re-inject spec content, mandatory spec document format |
| Framework gaps (missing features we need) | Medium | Phase 0 discovery; workarounds identified before Phase 1 |
| Checkpointing corruption or incompleteness | Medium | Validate checkpoint integrity, test restore path explicitly |
| Human operator fatigue (approvals required too often) | Medium | Tune approval frequency; batch approvals where possible |

---

## Testing Philosophy

Every component must be tested at three levels:
1. **Unit tests** — each tool, each agent prompt, each middleware function
2. **Integration tests** — agent-to-agent handoff, workflow execution, file output verification
3. **E2E tests** — full pipeline from feature request to code on disk

Additionally:
- **Golden file tests** for structured outputs (specs, review reports)
- **Simulated failures** at each handoff to verify recovery
- **Human-in-the-loop tests** — inject approval/rejection at each gate, verify correct routing

---

## What This Is NOT

- Not a single monolithic agent
- Not a chatbot with a system prompt
- Not a replacement for a real CI/CD pipeline
- Not designed to run unsupervised in the wild

---

## Phase 0: Foundation — Implementation Protocol

**Goal:** Verify MAF works correctly for this use case before building anything real.

**Duration:** 1-3 days
**Exit gate:** One end-to-end run of SPEC → CODE → FILE ON DISK using MAF, without custom hacks.

### Phase 0 Checklist

#### Step 0.1: Environment Setup

- [ ] **T-01:** Install `agent-framework` Python package in a fresh virtualenv
- [ ] **T-02:** Verify `import agent_framework` succeeds
- [ ] **T-03:** Verify all subpackages import correctly: `agent_framework`, `agent_framework.openai`, `agent_framework.anthropic`, `agent_framework` (SequentialBuilder, MagenticBuilder, HandoffBuilder, etc.)
- [ ] **T-04:** Create project directory structure as defined in `01-vsc-architecture.md`
- [ ] **T-05:** Set up `python-dotenv` and verify `.env` loading works (MAF doesn't auto-load)
- [ ] **T-06:** Verify all required MiniMax environment variables are set:
  - `OPENAI_API_KEY` — the MiniMax API key (OpenAI-format, stored in vault at `env:vsc-minimax`)
  - `ANTHROPIC_BASE_URL=https://api.minimax.io/anthropic` — MiniMax's Anthropic-compatible endpoint
  - `ANTHROPIC_API_KEY` — standard MAF var, may be aliased to same value as `OPENAI_API_KEY`
  - `ANTHROPIC_CHAT_MODEL_ID=MiniMax-M2.7` — MAF model selector
  - Initialize client: `AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), base_url=os.getenv("ANTHROPIC_BASE_URL"))`. Full config in vault at `env:vsc-minimax`.

#### Step 0.2: Warm-up — Single Agent, Single Task

- [ ] **T-07:** Create a minimal agent via `AnthropicClient(anthropic_client=AsyncAnthropic(api_key=..., base_url="https://api.minimax.io/anthropic"), model_id="MiniMax-M2.7").create_agent(name="test", instructions="You are a helpful assistant.")` that can respond to a chat message
- [ ] **T-08:** Verify streaming vs non-streaming responses work
- [ ] **T-09:** Create a `@tool`-decorated function (e.g., `add(a: int, b: int) -> int`)
- [ ] **T-10:** Register the tool with the agent and verify it can be called
- [ ] **T-11:** Verify tool arguments are passed correctly and return value is correct
- [ ] **T-12:** Test the `@tool` Pydantic validation: pass invalid args, verify error is descriptive

#### Step 0.3: Tool Layer Warm-up

- [ ] **T-13:** Implement `read_file` tool (as defined in `02-vsc-tool-layer.md`)
- [ ] **T-14:** Implement `write_file` tool with workspace boundary enforcement
- [ ] **T-15:** Implement `apply_patch` tool
- [ ] **T-16:** Write unit tests for all three tools (happy path, error path, workspace boundary)
- [ ] **T-17:** Verify tools work with the agent (agent can call them and get results)
- [ ] **T-18:** Implement `run_shell` tool with command allowlist
- [ ] **T-19:** Write unit tests for `run_shell`: allowed command, prohibited command, timeout

#### Step 0.4: Git Tool Warm-up

- [ ] **T-20:** Initialize a git repo in the warm-up project directory
- [ ] **T-21:** Implement `git_status`, `git_branch`, `git_checkout`, `git_add`, `git_commit` tools
- [ ] **T-22:** Write unit tests for all git tools
- [ ] **T-23:** Verify agent can create a branch, write a file, commit it, and verify via `git_log`

#### Step 0.5: End-to-End Warm-up

- [ ] **T-24:** Create a SequentialBuilder with two simple agents: AgentA (writes a spec file) and AgentB (reads it and writes a code file)
- [ ] **T-25:** Run the pipeline with a feature request
- [ ] **T-26:** Verify SPEC.md is written to disk
- [ ] **T-27:** Verify code file is written to disk
- [ ] **T-28:** Verify git commit was created
- [ ] **T-29:** Enable checkpointing and verify checkpoint is saved after AgentA
- [ ] **T-30:** Simulate restart, restore from checkpoint, verify pipeline resumes correctly

### Phase 0 Exit Criteria

| Criterion | Verification |
|-----------|-------------|
| MAF package installs cleanly | `pip install agent-framework` succeeds |
| Agent can call tools | Agent calls `@tool` function, gets correct result |
| Tool layer is isolated | No raw `os`/`subprocess`/`open` calls in agent code |
| Workspace boundary enforced | `read_file("/etc/passwd")` raises `OutsideWorkspaceError` |
| SequentialBuilder works | Two-agent pipeline produces files on disk |
| Checkpointing works | Pipeline survives simulated restart mid-execution |
| No framework hacks | All behavior achieved via documented MAF APIs |

---

## Phase 1: MVP Company — Implementation Protocol

**Goal:** A working 3-agent company: SPEC → CODE → REVIEW, fully automated except for mandatory human approval gates.

**Duration:** 3-7 days
**Exit gate:** Human approves a spec → Coder produces code → Reviewer approves → code is on disk.

### Phase 1 Component Map

```
Human Operator (acts as coordinator via request_info() gates)
  |
  +-- SequentialBuilder: Architect --> Coder --> Reviewer
  |         (human approval gates via with_request_info())
  |
  +-- Tool Layer: filesystem + git + shell
  +-- Workspace: ./workspace/
```

> **Note:** The dedicated Coordinator agent is built in Phase 2. In Phase 1, the human operator performs coordinator functions (approving gates, routing decisions) via `request_info()` callbacks. No autonomous coordinator agent exists in Phase 1.
>
> **Tester:** There is no separate Tester agent in Phase 1. The Reviewer runs tests as part of review (T-85). The dedicated Tester agent is introduced in Phase 2.

### Step 1.1: Workspace Setup

- [ ] **T-31:** Implement `create_directory` tool
- [ ] **T-32:** Implement `file_exists`, `delete_file`, `list_directory` tools
- [ ] **T-33:** Write unit tests for all new tools
- [ ] **T-34:** Implement `grep` and `find_files` tools
- [ ] **T-35:** Write unit tests for grep and find_files
- [ ] **T-36:** Create workspace initialization script that builds the full directory structure from `01-vsc-architecture.md`
- [ ] **T-37:** Verify workspace structure is created correctly

### Step 1.2: Complete Tool Layer

- [ ] **T-38:** Implement all remaining filesystem tools from `02-vsc-tool-layer.md`
- [ ] **T-39:** Implement all git tools (push, merge, rebase, stash, log, diff)
- [ ] **T-40:** Implement `run_python` tool
- [ ] **T-41:** Implement `run_tests` tool
- [ ] **T-42:** Implement `search_replace` tool
- [ ] **T-43:** Write comprehensive unit tests for all tools (≥90% coverage)
- [ ] **T-44:** Verify all tools work end-to-end with a real agent

### Step 1.3: Agent Prompts

- [ ] **T-45:** Write `ARCHITECT_INSTRUCTIONS` (system prompt for Architect agent)
- [ ] **T-46:** Write `CODER_INSTRUCTIONS` (system prompt for Coder agent)
- [ ] **T-47:** Write `REVIEWER_INSTRUCTIONS` (system prompt for Reviewer agent)
- [ ] **T-48:** Store prompts in `.vsc/prompts/` as versioned files
- [ ] **T-49:** Verify Architect produces a valid SPEC.md (use golden file test)
- [ ] **T-50:** Verify Coder reads SPEC.md before writing code
- [ ] **T-51:** Verify Reviewer reads both SPEC.md and code before issuing verdict
- [ ] **T-52:** Write agent prompt tests per `07-vsc-testing.md`

### Step 1.4: Context Providers

- [ ] **T-53:** Implement `ProjectContextProvider`
- [ ] **T-54:** Implement `CompanyConventionsProvider` (read from `.vsc/company.md`)
- [ ] **T-55:** Implement `PhaseHandoffProvider`
- [ ] **T-56:** Implement `DecisionLogProvider`
- [ ] **T-57:** Register all context providers with all agents
- [ ] **T-58:** Write unit tests for all context providers
- [ ] **T-59:** Verify context is injected correctly before each agent run

### Step 1.5: Handoff Documents

- [ ] **T-60:** Implement handoff document generation for Architect → Coder
- [ ] **T-61:** Implement handoff document generation for Coder → Reviewer
- [ ] **T-62:** Implement handoff document generation for Reviewer → Coder (changes requested)
- [ ] **T-63:** Implement handoff document generation for Reviewer → Tester (approved)
- [ ] **T-64:** Verify handoff documents are created at each phase transition
- [ ] **T-65:** Write golden file tests for handoff document format

### Step 1.6: Sequential Pipeline

- [ ] **T-66:** Build SequentialBuilder: `[architect, coder, reviewer]`
- [ ] **T-67:** Configure `with_request_info()` for human approval gates
- [ ] **T-68:** Configure checkpointing with `FileCheckpointStorage`
- [ ] **T-69:** Implement checkpoint save at each superstep boundary
- [ ] **T-70:** Implement checkpoint restore and verify it works

### Step 1.7: Human-in-the-Loop Gates

Phase 1 implements 4 of the 5 defined gates. Gate 3 (Architectural Decision Approval) is deferred to Phase 2.

- [ ] **T-71:** Implement Gate 1 (Feature Request Approval) — `ctx.request_info()` before Architect
- [ ] **T-72:** Implement Gate 2 (SPEC.md Approval) — `ctx.request_info()` after Architect
- [ ] **T-73:** Implement Gate 3 (Rejection Escalation) — escalation when Reviewer returns REJECTED *(labeled Gate 3 to match HITL spec numbering; Gate 3 exists because Reviewer verdict routing is part of Phase 1)*
- [ ] **T-74:** Implement Gate 4 (Final Delivery Approval) — `ctx.request_info()` after Reviewer approves
- [ ] **T-75:** Verify workflow pauses at each gate and waits for human response
- [ ] **T-76:** Verify workflow proceeds when human approves
- [ ] **T-77:** Verify workflow routes correctly when human requests changes

> **Gate 3 note:** The HITL spec defines Gate 3 as Architectural Decision Approval (Architect → human for significant decisions). Phase 1 does not implement autonomous Architect decision-making, so Gate 3 is not applicable. The "Gate 3" label in T-73 refers to the rejection/escalation gate, which is the third gate chronologically in Phase 1's flow.

### Step 1.8: Pipeline State Machine

- [ ] **T-78:** Implement pipeline state tracking per `03-vsc-memory-layer.md`
- [ ] **T-79:** Enforce state machine transitions — agents cannot start until prior phase is complete
- [ ] **T-80:** Verify invalid transitions are blocked
- [ ] **T-81:** Persist pipeline state to `.vsc/state.json`
- [ ] **T-82:** Restore state from `.vsc/state.json` on pipeline restart

### Step 1.9: Review Agent Implementation

- [ ] **T-83:** Implement Reviewer verdict logic: APPROVED, CHANGES_REQUESTED, REJECTED
- [ ] **T-84:** Implement review report writing to `.vsc/reviews/` and `.vsc/handoffs/review_handoff.md`
- [ ] **T-85:** Implement test running as part of review (Reviewer calls `run_tests`)
- [ ] **T-86:** Write review agent tests per `07-vsc-testing.md`
- [ ] **T-87:** Verify Reviewer correctly approves complete implementation
- [ ] **T-88:** Verify Reviewer correctly requests changes on incomplete implementation
- [ ] **T-89:** Verify Reviewer correctly rejects fundamentally broken implementation

### Step 1.10: Coder Agent Implementation

- [ ] **T-90:** Implement branch creation before starting work
- [ ] **T-91:** Implement code writing following SPEC.md
- [ ] **T-92:** Implement test writing alongside code
- [ ] **T-93:** Implement test execution — code must pass tests before commit
- [ ] **T-94:** Implement git commit after successful tests
- [ ] **T-95:** Implement handling of review feedback (changes requested → fix and resubmit)
- [ ] **T-96:** Write coder agent tests per `07-vsc-testing.md`

### Step 1.11: Observability Layer

- [ ] **T-97:** Implement structured JSON logging to stdout
- [ ] **T-98:** Implement structured JSON logging to file (`.vsc/logs/`)
- [ ] **T-99:** Log all tool calls with args and results
- [ ] **T-100:** Log all agent handoffs
- [ ] **T-101:** Log all approval gate events
- [ ] **T-102:** Log pipeline state transitions
- [ ] **T-103:** Implement log rotation (max file size, max retention)

### Step 1.12: Integration Tests

- [ ] **T-104:** Write integration tests for full pipeline (Feature Request → SPEC → CODE → REVIEW)
- [ ] **T-105:** Write integration tests for checkpoint/restore
- [ ] **T-106:** Write failure injection tests (architect timeout, coder error, reviewer rejection)
- [ ] **T-107:** Write tests for handoff document format
- [ ] **T-108:** Run full test suite and verify ≥90% coverage

### Step 1.13: MVP Demo

- [ ] **T-109:** Run a real feature request through the full pipeline with human approvals
- [ ] **T-110:** Verify: human approves plan → Architect writes SPEC → human approves SPEC → Coder writes code → Reviewer approves → code is on disk and committed
- [ ] **T-111:** Verify all log files are populated correctly
- [ ] **T-112:** Verify checkpoint was saved at each boundary
- [ ] **T-113:** Document any issues found during demo
- [ ] **T-114:** Fix all issues found during demo

### Phase 1 Exit Criteria

| Criterion | Verification |
|-----------|-------------|
| Human approves spec | Workflow pauses, human approves, workflow continues |
| Coder produces code | Code files exist on disk in correct locations |
| Reviewer approves | Reviewer verdict is APPROVED, review report exists |
| Code is committed | `git_log` shows commit with `[CODE]` prefix |
| Checkpoint works | Pipeline survives simulated restart mid-execution |
| All tests pass | `pytest tests/` passes with ≥90% coverage |
| Logs are populated | `.vsc/logs/` contains structured log files |

### Task Numbering Reference

| Range | Category |
|-------|----------|
| T-01 to T-30 | Phase 0: Foundation |
| T-31 to T-114 | Phase 1: MVP Company |

### Dependencies

```
Phase 0 must be complete before Phase 1 begins.

Step 0.1 (env setup) --> Step 0.2 (single agent) --> Step 0.3 (tool warmup)
    --> Step 0.4 (git warmup) --> Step 0.5 (E2E warmup) --> [PHASE 0 EXIT]

Step 1.1 (workspace) --> Step 1.2 (tool layer) --> Step 1.3 (prompts)
    --> Step 1.4 (context providers) --> Step 1.5 (handoffs)
    --> Step 1.6 (pipeline) --> Step 1.7 (HITL gates)
    --> Step 1.8 (state machine) --> Step 1.9 (reviewer) --> Step 1.10 (coder)
    --> Step 1.11 (observability) --> Step 1.12 (tests) --> Step 1.13 (demo)
    --> [PHASE 1 EXIT]
```

---

## System Architecture

### System Component Map

```
Human Operator (CEO)
    |
    |  ctx.request_info() / approval signals
    v
+------------------+
|  Coordinator     |  <-- MagenticBuilder manager agent
|  (Manager)       |      Plans work, delegates, reviews plans
+------------------+
    |
    |  WorkflowContext.send_message() / handoff
    |  ChatMessage stream (list[ChatMessage]) passed down
    v
+------------+  +-----------+  +----------+  +---------+  +--------+
| Architect  |  |  Coder    |  | Reviewer |  | Tester  |  | Infra  |
| Agent     |  |  Agent    |  | Agent    |  | Agent   |  | Agent  |
+------------+  +-----------+  +----------+  +---------+  +--------+
    +---------------+--------------+------------+------------+
        |
        v
+------------------+
|  Tool Layer      |  <-- All agents use these tools exclusively
|  (filesystem,    |      No direct os/shell access outside this layer
|   git, shell,    |
|   editor)        |
+------------------+
    |
    v
+------------------+
|  Project Dir     |  <-- All work happens here
|  (workspace)     |      ./specs/  ./src/  ./tests/  ./docs/
+------------------+

+------------------+
|  Memory Layer    |  <-- Context providers + persistent storage
|  (context        |      Project memory, company memory, spec history
|   providers,     |
|   Redis/Mem0)    |
+------------------+

+------------------+
|  Checkpoint      |  <-- Workflow state persistence
|  Storage         |      FileCheckpointStorage or custom backend
+------------------+

+------------------+
|  Observability   |  <-- Logs, traces, metrics
|  (structured     |      JSON logs to stdout + file
|   logs, traces)  |
+------------------+
```

### Component Responsibilities

#### Coordinator Agent
- **Type:** MagenticBuilder manager
- **Responsibility:** Receive feature requests, create work plans, delegate to specialists, monitor progress, handle stalls
- **Owned Resources:** Work plan state, pipeline orchestration logic
- **External Interface:** Receives feature requests from human operator, emits status updates

#### Specialist Agents (Architect, Coder, Reviewer, Tester, Infra)
- **Type:** ChatAgent wrapped as WorkflowAgent participants
- **Responsibility:** Execute their phase of the pipeline, produce artifacts, report back
- **Owned Resources:** Their phase's output artifacts (spec, code, review, tests)
- **External Interface:** Receive handoff from coordinator, emit artifacts to workspace

#### Tool Layer
- **Type:** Python module exposing `@tool`-decorated functions
- **Responsibility:** All filesystem I/O, git operations, shell commands, editor operations
- **Owned Resources:** The actual file modifications
- **Constraint:** No agent may call `os`, `subprocess`, `open()` directly — all through tools

#### Memory Layer
- **Type:** Context providers + optional persistent storage
- **Responsibility:** Maintain project context across agent handoffs, store company memory
- **Owned Resources:** Context state, spec history, company conventions

#### Checkpoint Storage
- **Type:** `CheckpointStorage` protocol implementation
- **Responsibility:** Persist workflow state at superstep boundaries
- **Owned Resources:** Checkpoint files/blobs

#### Model Provider
- **Provider:** MiniMax (via Anthropic-compatible endpoint)
- **Model:** MiniMax-M2.7
- **Client:** `AnthropicClient` from `agent_framework.anthropic`
- **Base URL:** `https://api.minimax.io/anthropic` (MiniMax's Anthropic-compatible endpoint; uses OpenAI-format API key for auth)
- **API Key:** `OPENAI_API_KEY` env var — value: `sk-cp-...x9Gk` (also stored in vault at `env:vsc-minimax`)
- **Responsibility:** Powers all agent reasoning, planning, code generation, and decision-making
- **Why MiniMax-M2.7:** Sufficient reasoning capability for multi-step coordination tasks; good fit for the agent orchestration role given this project's requirements
- **Provider setup (Phase 0, T-06):** Verify the following env vars are set:
  - `OPENAI_API_KEY` — the MiniMax API key (OpenAI-format, stored in vault at `env:vsc-minimax`)
  - `ANTHROPIC_BASE_URL=https://api.minimax.io/anthropic` — MiniMax's Anthropic-compatible endpoint
  - `ANTHROPIC_API_KEY` — standard MAF var, may be aliased to same value as `OPENAI_API_KEY`
  - `ANTHROPIC_CHAT_MODEL_ID=MiniMax-M2.7` — MAF model selector
  - Initialize client: `AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), base_url=os.getenv("ANTHROPIC_BASE_URL"))`

---

## Data Flow

### Feature Request Flow

```
1. Human Operator
   --> sends feature request text to Coordinator

2. Coordinator
   --> analyzes request
   --> creates work plan (list of steps)
   --> ctx.request_info() for human approval of plan

3. Human Operator
   --> approves / rejects / modifies plan

4. Coordinator (on approval)
   --> delegates to Architect with feature request
   --> Architect produces SPEC.md
   --> ctx.request_info() for SPEC approval

5. Human Operator (or auto if trusted)
   --> approves SPEC or requests changes

6. Coordinator
   --> delegates to Coder with approved SPEC.md
   --> Coder produces code files
   --> delegates to Reviewer with code + SPEC

7. Reviewer
   --> reviews code against SPEC
   --> emits review report (APPROVED / CHANGES_REQUESTED / REJECTED)

8. Coordinator (on APPROVED)
   --> delegates to Tester
   --> Tester writes and runs tests

9. Coordinator (on all green)
   --> ctx.request_info() for final human approval
   --> delivers code
```

### Artifact Flow Between Agents

```
Coordinator
    |
    | chat_message (text: feature request, attachments: [])
    v
Architect
    |
    | chat_message (text: SPEC.md content, attachments: [SPEC.md file])
    v
Coordinator (routes to next step)
    |
    | chat_message (text: "Implement SPEC.md", attachments: [SPEC.md path])
    v
Coder
    |
    | chat_message (text: code summary, attachments: [file list])
    | + writes files directly to workspace (via tool layer)
    v
Coordinator (routes to reviewer)
    |
    | chat_message (text: "Review these files", attachments: [file list + SPEC.md])
    v
Reviewer
    |
    | chat_message (text: review report, attachments: [review.md])
    v
Coordinator
    |--> CHANGES_REQUESTED --> back to Coder
    |--> REJECTED --> escalate to human
    |--> APPROVED --> to Tester
```

### Handoff Protocol (Structured)

Every handoff MUST include:
1. **Phase identifier** — which step in the pipeline
2. **Input artifacts** — file paths or content references
3. **Success criteria** — what the receiving agent must produce
4. **Escalation path** — what to do on failure

```python
# Handoff message structure (passed as ChatMessage content)
{
    "phase": "IMPLEMENTATION",
    "step": 2,
    "input_artifacts": {
        "spec": "/workspace/SPEC.md",
        "context": "/workspace/.vsc/context.md"
    },
    "success_criteria": {
        "must_produce": ["src/feature.py"],
        "must_pass": ["syntax check", "import check"],
        "must_not": ["break existing tests", "remove existing APIs"]
    },
    "escalation": {
        "on_failure": "notify_coordinator",
        "on_unclear": "request_info_from_human"
    }
}
```

---

## Workspace Structure

Every project managed by the VSC follows this directory layout:

```
/path/to/project/           # Project root — provided at startup
├── SPEC.md                  # Master spec — the source of truth
├── GOAL.md                  # Project goal/vision (from human)
├── .vsc/                   # VSC internal state
│   ├── state.json          # Current pipeline state, active step
│   ├── checkpoints/        # Workflow checkpoints
│   ├── memory/              # Company/project memory
│   │   ├── context.md      # Current project context
│   │   ├── company.md      # Company conventions (coding standards, etc.)
│   │   └── decisions.md    # Architectural decisions log
│   ├── logs/               # Structured logs from all agents
│   │   ├── architect.log
│   │   ├── coder.log
│   │   ├── reviewer.log
│   │   └── tester.log
│   ├── reviews/            # All review reports
│   │   └── review-YYYY-MM-DD-HHMMSS.md
│   └── handoffs/           # Phase handoff documents
│       ├── spec_handoff.md
│       ├── code_handoff.md
│       ├── review_handoff.md
│       └── test_handoff.md
├── src/                    # Source code
├── tests/                  # Test files
├── docs/                   # Documentation
├── specs/                  # Feature specs (one per feature)
│   └── feature-001.md
└── tools/                  # Project-specific tooling / scripts
```

---

## Agent-to-Tool Layer Contract

Agents MUST NOT:
- Call `os.path.*`, `open()`, `subprocess.run()`, `Path.mkdir()` directly
- Read files except through the tool layer
- Write files except through the tool layer
- Execute shell commands except through the tool layer
- Access the filesystem outside the project workspace

Tools MUST:
- Return structured, typed results
- Raise descriptive errors on failure
- Log all operations to the observability layer
- Validate inputs before executing
- Refuse destructive operations (rm -rf, git push --force) unless explicitly approved

---

## Checkpointing Boundaries

Checkpoints are saved at:
1. **After human approval** of a plan or SPEC (before delegating to next agent)
2. **After each agent completes their phase** (before handoff)
3. **After each superstep** in concurrent workflows
4. **On request** via explicit checkpoint request from coordinator

Checkpoint contains:
- Current workflow state (active step, phase)
- All chat messages accumulated so far
- File state hashes (to detect drift on restore)
- Timestamp and version

---

## Extensibility Points

| Extension | How to Add |
|-----------|-----------|
| New specialist agent | Add to HandoffBuilder participants, register tools |
| New tool | Add `@tool`-decorated function to tool layer |
| New context provider | Implement ContextProvider, add to agent construction |
| New storage backend | Implement CheckpointStorage protocol |
| New observability sink | Add to observability layer (stdout, file, remote) |
| A2A remote agent | Expose via A2A protocol, register in coordinator |

---

## Tool Layer

### Design Principles

1. **Every tool is typed** — inputs and outputs validated via Pydantic, documented with docstrings
2. **Every tool is logged** — all operations emit structured log entries to the observability layer
3. **Every tool is revertable** — destructive operations produce a reversible effect or require explicit approval
4. **Every tool validates before executing** — check paths are within workspace, git state is safe, etc.
5. **Every tool is tested** — unit tests cover happy path, error path, and edge cases for every tool

---

### Category 1: Filesystem Tools

All filesystem tools operate within the configured `WORKSPACE_DIR`. Any operation targeting a path outside `WORKSPACE_DIR` MUST be rejected with a descriptive error.

#### `read_file`

```python
@tool(approval_mode="never_require")
def read_file(
    path: Annotated[str, Field(description="Absolute path to the file, relative to workspace")]
) -> str:
    """Read the entire contents of a text file. Returns the file content as a string.
    Fails if the file does not exist or is not readable.
    Use for: reading source files, specs, configs, test files.
    Do NOT use for: binary files (use read_file_bytes instead)."""
```

**Validation:** Path must be within `WORKSPACE_DIR`. File must exist and be readable.

**Output:** Returns raw file content as string. If file is > 1MB, return error (file too large — use chunked reading).

**Errors:**
- `FileNotFoundError` → `"File not found: {path}"`
- `PermissionError` → `"Permission denied: {path}"`
- `OutsideWorkspaceError` → `"Path {path} is outside workspace: {WORKSPACE_DIR}"`

#### `write_file`

```python
@tool(approval_mode="never_require")
def write_file(
    path: Annotated[str, Field(description="Absolute path to the file, relative to workspace")],
    content: Annotated[str, Field(description="Full file content to write")],
    create_parents: Annotated[bool, Field(description="Create parent directories if they don't exist")] = True
) -> str:
    """Write content to a file, replacing existing content entirely.
    Creates the file and parent directories if they don't exist.
    Use for: creating new source files, updating existing files, creating specs.
    WARNING: This overwrites the existing file entirely. Use read_file first if you need to preserve content."""
```

**Validation:** Path must be within `WORKSPACE_DIR`. Parent directory must be creatable or exist.

**Output:** Returns `"File written: {path}"` on success.

**Errors:**
- `OutsideWorkspaceError` → if path outside workspace
- `IsADirectoryError` → if path is a directory
- `PermissionError` → if cannot write to path

#### `append_to_file`

```python
@tool(approval_mode="never_require")
def append_to_file(
    path: Annotated[str, Field(description="Absolute path to the file")],
    content: Annotated[str, Field(description="Content to append to the file")],
) -> str:
    """Append content to the end of an existing file.
    Creates the file if it doesn't exist (unlike write_file which requires existing file).
    Use for: adding log entries, appending to existing files."""
```

#### `delete_file`

```python
@tool(approval_mode="always_require")  # REQUIRES approval — destructive
def delete_file(
    path: Annotated[str, Field(description="Absolute path to the file to delete")],
) -> str:
    """Delete a file from the filesystem.
    DESTRUCTIVE: This cannot be undone.
    Requires human approval before execution.
    Use for: removing obsolete files, cleaning up generated files."""
```

#### `create_directory`

```python
@tool(approval_mode="never_require")
def create_directory(
    path: Annotated[str, Field(description="Absolute path to the directory to create")],
    exist_ok: Annotated[bool, Field(description="Don't raise error if directory already exists")] = True
) -> str:
    """Create a directory and all parent directories if they don't exist.
    Similar to `mkdir -p`."""
```

#### `list_directory`

```python
@tool(approval_mode="never_require")
def list_directory(
    path: Annotated[str, Field(description="Absolute path to the directory")],
    recursive: Annotated[bool, Field(description="List subdirectories recursively")] = False,
    include_hidden: Annotated[bool, Field(description="Include dotfiles")] = False,
) -> str:
    """List the contents of a directory.
    Returns a formatted list of entries with type indicators (file/dir/symlink).
    Use for: exploring workspace structure, finding files."""
```

#### `file_exists`

```python
@tool(approval_mode="never_require")
def file_exists(
    path: Annotated[str, Field(description="Absolute path to check")],
) -> bool:
    """Check if a file or directory exists at the given path.
    Returns True if exists, False if not.
    Use for: checking if a file exists before reading, checking if output paths are available."""
```

#### `get_file_hash`

```python
@tool(approval_mode="never_require")
def get_file_hash(
    path: Annotated[str, Field(description="Absolute path to the file")],
) -> str:
    """Compute SHA256 hash of a file's content.
    Returns the hex digest string.
    Use for: verifying file integrity, detecting changes."""
```

---

### Category 2: Git Tools

All git tools operate within the `WORKSPACE_DIR` and use a dedicated VSC git user:

```
user.name = VSC Agent
user.email = vsc-agent@virtual-software-company.local
```

#### `git_status`

```python
@tool(approval_mode="never_require")
def git_status() -> str:
    """Get the current git status of the workspace.
    Returns a summary of modified, staged, and untracked files.
    Use for: checking workspace cleanliness before starting a new feature."""
```

**Output format:**
```
On branch: {branch}
Modified: {list of modified files}
Staged: {list of staged files}
Untracked: {list of untracked files}
Clean: {yes|no}
```

#### `git_branch`

```python
@tool(approval_mode="never_require")
def git_branch(
    name: Annotated[str, Field(description="Name of the new branch")],
    from_branch: Annotated[str | None, Field(description="Branch to create from (default: current HEAD)")] = None,
    checkout: Annotated[bool, Field(description="Switch to the new branch immediately")] = True,
) -> str:
    """Create a new git branch and optionally switch to it.
    Use for: starting work on a new feature or fix."""
```

#### `git_checkout`

```python
@tool(approval_mode="never_require")
def git_checkout(
    branch: Annotated[str, Field(description="Branch name to switch to")],
    create_if_missing: Annotated[bool, Field(description="Create branch if it doesn't exist")] = False,
) -> str:
    """Switch to an existing git branch.
    Fails if there are uncommitted changes that would be lost.
    Use for: switching between feature branches, returning to main."""
```

#### `git_add`

```python
@tool(approval_mode="never_require")
def git_add(
    paths: Annotated[list[str], Field(description="File paths to stage (use '.' for all)")],
) -> str:
    """Stage files for commit.
    Use for: staging changes before committing."""
```

#### `git_commit`

```python
@tool(approval_mode="never_require")
def git_commit(
    message: Annotated[str, Field(description="Commit message (auto-wrapped at 72 chars)")],
) -> str:
    """Commit staged changes with a descriptive message.
    VSC convention: commit message format is:
    [PHASE] Short description

    Longer description if needed.

    Phases: SPEC, CODE, REVIEW, TEST, INFRA
    Use for: saving work after completing a phase."""
```

**Validation:** At least one file must be staged. Message must be non-empty and < 200 chars.

#### `git_log`

```python
@tool(approval_mode="never_require")
def git_log(
    max_count: Annotated[int, Field(description="Maximum number of commits to return")] = 10,
    oneline: Annotated[bool, Field(description="Return one line per commit")] = True,
) -> str:
    """Get the git commit history.
    Use for: reviewing recent work, understanding context."""
```

#### `git_diff`

```python
@tool(approval_mode="never_require")
def git_diff(
    path: Annotated[str | None, Field(description="File path to diff (default: all changed files)")] = None,
    staged: Annotated[bool, Field(description="Diff staged changes instead of unstaged")] = False,
) -> str:
    """Get the diff of changes in the workspace.
    Use for: reviewing changes before committing, understanding what was modified."""
```

#### `git_merge`

```python
@tool(approval_mode="always_require")  # REQUIRES approval — potentially destructive
def git_merge(
    branch: Annotated[str, Field(description="Branch name to merge into current branch")],
    no_ff: Annotated[bool, Field(description="Create a merge commit even if fast-forward")] = False,
) -> str:
    """Merge a branch into the current branch.
    May produce merge conflicts requiring manual resolution.
    Requires human approval because merge commits can be difficult to undo.
    Use for: integrating completed feature branches."""
```

#### `git_rebase`

```python
@tool(approval_mode="always_require")  # REQUIRES approval
def git_rebase(
    branch: Annotated[str, Field(description="Branch to rebase onto")],
) -> str:
    """Rebase the current branch onto another branch.
    Rewrites commit history. Requires approval.
    Use for: incorporating upstream changes into a feature branch."""
```

#### `git_stash`

```python
@tool(approval_mode="never_require")
def git_stash(
    message: Annotated[str | None, Field(description="Stash message (default: auto-generated)")] = None,
) -> str:
    """Stash current uncommitted changes temporarily.
    Use for: pausing work, switching branches with uncommitted changes."""
```

#### `git_stash_pop`

```python
@tool(approval_mode="never_require")
def git_stash_pop() -> str:
    """Restore the most recently stashed changes.
    Use for: resuming stashed work."""
```

#### `git_push` — RESTRICTED

```python
@tool(approval_mode="always_require")  # REQUIRES approval — remote change
def git_push(
    remote: Annotated[str, Field(description="Remote name (default: origin)")] = "origin",
    branch: Annotated[str | None, Field(description="Branch to push (default: current)")] = None,
    force: Annotated[bool, Field(description="Force push (DANGEROUS)")] = False,
) -> str:
    """Push commits to a remote repository.
    force=True requires double approval.
    Requires human approval because this changes remote state.
    Use for: publishing feature branches, syncing with remote."""
```

**Restriction:** `force=True` is prohibited unless the human operator explicitly approves it in the same session.

---

### Category 3: Shell Tools

#### `run_shell`

```python
@tool(approval_mode="never_require")
def run_shell(
    command: Annotated[str, Field(description="Shell command to execute")],
    timeout: Annotated[int, Field(description="Max seconds to wait (default: 60)")] = 60,
    cwd: Annotated[str | None, Field(description="Working directory (default: workspace)")] = None,
) -> str:
    """Execute a shell command and return its stdout.
    All commands run with a timeout. The command is executed via sh -c.
    Use for: running build tools, linters, formatters, scripts.

    ALLOWED COMMANDS: python, pip, pytest, ruff, black, mypy, go, cargo, npm, node, make, cmake, git
    PROHIBITED: rm -rf /, dd, mkfs, :(){:|:&};: (fork bombs), any command requiring sudo unless approved
    The tool enforces a command allowlist — unknown commands are rejected."""
```

**Validation:**
- Command must not match known dangerous patterns (fork bombs, recursive rm, etc.)
- Command must be in the allowlist OR explicitly approved
- Working directory must be within `WORKSPACE_DIR`
- Timeout must be <= 300 seconds

**Output:** Returns stdout + stderr as string. Exit code included.

**Error output format:**
```
--- stdout ---
{stdout content}
--- stderr ---
{stderr content}
--- exit code: {code} ---
```

The following commands are ALLOWED without approval:
```
python, pip, pip3, pytest, ruff, ruff check, ruff format,
black, mypy, pyright, go, cargo, npm, npx, node, make,
cmake, git, curl, wget, ls, cat, grep, head, tail, wc,
find, xargs, sort, uniq, diff, patch, tar, gzip, unzip,
jq, yq, sed, awk, tr, cut, paste, tee, mkdir, rmdir,
rm, cp, mv, chmod, chown, ln, which, file, stat
```

Any command NOT in this list requires explicit approval via `approval_mode="always_require"`.

#### `run_python`

```python
@tool(approval_mode="never_require")
def run_python(
    script: Annotated[str, Field(description="Python script content to execute")],
    timeout: Annotated[int, Field(description="Max seconds to wait (default: 60)")] = 60,
) -> str:
    """Execute a Python script and return its stdout.
    Uses the current Python interpreter (sys.executable).
    The script is written to a temp file and executed.
    Use for: running Python scripts, executing generated Python code."""
```

**Validation:** Script must not exceed 10,000 characters. Timeout must be <= 300 seconds.

#### `run_tests`

```python
@tool(approval_mode="never_require")
def run_tests(
    path: Annotated[str | None, Field(description="Test path (file, dir, or module)")] = None,
    pytest_args: Annotated[str | None, Field(description="Additional pytest arguments as a string")] = None,
    timeout: Annotated[int, Field(description="Max seconds to wait")] = 120,
) -> str:
    """Run the test suite using pytest.
    Returns a summary of test results.
    Use for: verifying code works, running tests after implementation."""
```

**Output format:**
```
--- pytest output ---
{test results}
--- {N} tests run, {M} passed, {K} failed ---
```

---

### Category 4: Editor Tools

#### `apply_patch`

```python
@tool(approval_mode="never_require")
def apply_patch(
    path: Annotated[str, Field(description="File to patch")],
    old_string: Annotated[str, Field(description="Exact text to find in the file")],
    new_string: Annotated[str, Field(description="Replacement text")],
) -> str:
    """Replace a specific string in a file with new content.
    Uses exact string matching (not regex).
    The old_string MUST match exactly — use read_file first.
    Use for: targeted edits to existing files without rewriting the whole file.

    IMPORTANT: old_string must match exactly, including whitespace and newlines.
    If the file was modified since you read it, this will fail — re-read and retry."""
```

**Validation:** Path must be within `WORKSPACE_DIR`. `old_string` must exist in the file exactly once. The replacement must not result in a syntax error (basic check).

**Output:** Returns `"Patched: {path}"` on success.

**Errors:**
- `StringNotFoundError` → `"Could not find exact match for old_string in {path}. File may have changed."`
- `MultipleMatchError` → `"old_string matched {N} times — must match exactly once"`

#### `search_replace`

```python
@tool(approval_mode="never_require")
def search_replace(
    path: Annotated[str, Field(description="File to modify")],
    pattern: Annotated[str, Field(description="Regex pattern to search for")],
    replacement: Annotated[str, Field(description="Replacement text (supports backreferences \\1, \\2)")],
    replace_all: Annotated[bool, Field(description="Replace all matches (default: first only)")] = False,
) -> str:
    """Search and replace using regex in a file.
    Use for: bulk replacements, pattern-based edits.
    WARNING: Be careful with regex patterns — test on a small scope first."""
```

---

### Category 5: Query Tools (Read-Only)

#### `grep`

```python
@tool(approval_mode="never_require")
def grep(
    pattern: Annotated[str, Field(description="Regex pattern to search for")],
    path: Annotated[str, Field(description="Directory or file to search in")] = ".",
    file_glob: Annotated[str | None, Field(description="Limit to files matching this glob (e.g. '*.py')")] = None,
    context_lines: Annotated[int, Field(description="Lines of context before/after each match")] = 0,
) -> str:
    """Search for a pattern in files using regex.
    Returns matching lines with line numbers.
    Use for: finding function definitions, searching for imports, code archaeology."""
```

#### `find_files`

```python
@tool(approval_mode="never_require")
def find_files(
    pattern: Annotated[str, Field(description="Glob pattern (e.g. '*.py', '**/*.md')")],
    path: Annotated[str, Field(description="Directory to search in")] = ".",
    max_results: Annotated[int, Field(description="Maximum number of results")] = 100,
) -> str:
    """Find files matching a glob pattern.
    Use for: listing test files, finding all source files, locating documentation."""
```

---

### Workspace Boundary Enforcement

Every filesystem tool MUST check the path before operating:

```python
def _assert_within_workspace(path: str) -> None:
    """Raise OutsideWorkspaceError if path is outside WORKSPACE_DIR."""
    resolved = Path(path).resolve()
    workspace = Path(WORKSPACE_DIR).resolve()
    if not resolved.is_relative_to(workspace):
        raise OutsideWorkspaceError(
            f"Path '{path}' ({resolved}) is outside workspace '{WORKSPACE_DIR}'"
        )
```

This check is mandatory in every filesystem tool. It is NOT optional.

---

### Tool Error Hierarchy

```python
class ToolError(Exception): ...
class OutsideWorkspaceError(ToolError): ...
class FileNotFoundError(ToolError): ...
class PermissionDeniedError(ToolError): ...
class ValidationError(ToolError): ...
class ProhibitedCommandError(ToolError): ...
class TimeoutError(ToolError): ...
class GitError(ToolError): ...
class MergeConflictError(GitError): ...
```

All tool errors are caught by a middleware layer and reported to the observability system, not leaked to agents as raw exceptions.

---

### Observability Requirements

Every tool call MUST emit a structured log entry:

```python
{
    "timestamp": "2026-04-13T12:00:00.000Z",
    "level": "INFO",  # or "WARN", "ERROR"
    "component": "tool.{tool_name}",
    "event": "tool_called",
    "agent": "{agent_name}",
    "tool": "{tool_name}",
    "args": {tool_args},
    "result": "{result_summary}",
    "duration_ms": 123,
}
```

---

## Memory Layer

### Memory Layer Architecture

```
+------------------+
| Context Providers |  <-- Proactive: inject context before every run
+------------------+
        |
        |  state updates
        v
+------------------+
| Handoff Docs     |  <-- Structured: SPEC.md, context.md, review.md
+------------------+
        |
        |  read by next agent
        v
+------------------+
| Persistent Store |  <-- Optional: Redis, Mem0, file
+------------------+
```

### The Two Memory Systems

**System 1: Context Providers (Proactive)**
Automatically inject context before every agent run. The agent doesn't request it — the provider pushes it. Best for: always-present knowledge (coding standards, project conventions, current SPEC status).

**System 2: Handoff Documents (Reactive)**
Structured files that the receiving agent reads explicitly. Best for: phase-specific context (here's the SPEC, here's what the coder produced, here's the review feedback).

Both systems are used together. Context providers provide ambient knowledge; handoff documents provide phase-specific input.

---

### Context Providers

#### `ProjectContextProvider`

```python
class ProjectContextProvider(ContextProvider):
    DEFAULT_SOURCE_ID = "project_context"

    async def before_run(self, *, agent, session, context, state):
        spec = self._read_spec()
        goal = self._read_goal()
        current_phase = state.get("current_phase", "UNKNOWN")

        lines = [f"# Project Context"]
        lines.append(f"## Current Phase: {current_phase}")
        lines.append(f"## Project Goal:\n{goal}")
        lines.append(f"## Active SPEC:\n{self._summarize_spec(spec)}")

        context.extend_instructions(self.source_id, "\n".join(lines))

    async def after_run(self, *, agent, session, context, state):
        # Update phase if changed
        if new_phase := self._detect_phase_change(context):
            state["current_phase"] = new_phase
```

#### `CompanyConventionsProvider`

```python
class CompanyConventionsProvider(ContextProvider):
    DEFAULT_SOURCE_ID = "company_conventions"

    async def before_run(self, *, agent, session, context, state):
        conventions = self._read_conventions()
        context.extend_instructions(
            self.source_id,
            f"# Company Conventions\n\n{conventions}"
        )
```

**Conventions file** (`~/.vsc/company.md` or `.vsc/company.md` in workspace):

```markdown
# Company Conventions

## Code Style
- Follow PEP 8 for Python
- 4-space indentation, no tabs
- Max line length: 100 characters
- Use `ruff` for formatting and linting

## Documentation
- All public functions must have docstrings
- Use Google-style docstrings
- Every module must have a docstring

## Git Workflow
- Branch naming: `feature/<issue>-<short-description>`
- Commit message format: `[PHASE] Short description`
- Never force push to main/master

## Testing
- Minimum 80% line coverage for all new code
- Tests must be in `tests/` directory
- Test file naming: `test_<module>.py`
- Use pytest as the test runner

## Error Handling
- Never swallow exceptions silently
- Log all errors with context
- Return descriptive error messages from tools
```

#### `DecisionLogProvider`

```python
class DecisionLogProvider(ContextProvider):
    DEFAULT_SOURCE_ID = "decision_log"

    async def before_run(self, *, agent, session, context, state):
        decisions = self._read_recent_decisions(max=10)
        context.extend_instructions(
            self.source_id,
            f"# Recent Architectural Decisions\n\n{decisions}"
        )
```

#### `PhaseHandoffProvider`

```python
class PhaseHandoffProvider(ContextProvider):
    DEFAULT_SOURCE_ID = "phase_handoff"

    def __init__(self, workspace_dir: str):
        self.workspace_dir = workspace_dir
        self._phase_registry = {
            "SPEC": ".vsc/handoffs/spec_handoff.md",
            "CODE": ".vsc/handoffs/code_handoff.md",
            "REVIEW": ".vsc/handoffs/review_handoff.md",
            "TEST": ".vsc/handoffs/test_handoff.md",
        }

    async def before_run(self, *, agent, session, context, state):
        current_phase = state.get("current_phase")
        prev_phase = self._previous_phase(current_phase)

        if prev_phase and (handoff_path := self._phase_registry.get(prev_phase)):
            full_path = os.path.join(self.workspace_dir, handoff_path)
            if os.path.exists(full_path):
                handoff_content = open(full_path).read()
                context.extend_instructions(
                    self.source_id,
                    f"# Handoff from {prev_phase} Phase\n\n{handoff_content}"
                )
```

---

### Handoff Document System

Every phase transition produces a structured handoff document stored in `.vsc/handoffs/`. The receiving agent reads this document to understand what was done and what they need to do.

#### Directory Structure

```
.vsc/
├── handoffs/
│   ├── spec_handoff.md     # Architect → Coder
│   ├── code_handoff.md     # Coder → Reviewer
│   ├── review_handoff.md   # Reviewer → Coder (if changes requested)
│   │                         # Reviewer → Tester (if approved)
│   └── test_handoff.md     # Tester → Coordinator
├── memory/
│   ├── context.md          # Current project context (updated each phase)
│   ├── company.md          # Company conventions
│   └── decisions.md        # Architectural decisions log
└── state.json              # Pipeline state
```

#### Spec Handoff Format

```markdown
# SPEC Handoff

**Phase:** SPECIFICATION  
**From:** Architect Agent  
**To:** Coder Agent  
**Generated:** 2026-04-13T10:30:00Z  
**SPEC File:** ./SPEC.md  

## Feature Summary

[One paragraph: what feature is being built]

## Requirements (from SPEC.md)

### MUST
- [R1] [Requirement text]
- [R2] [Requirement text]

### SHOULD
- [R3] [Requirement text]

## Design Decisions

- [D1]: [Decision] — [Rationale]
- [D2]: [Decision] — [Rationale]

## Technical Approach

[How the architect recommends implementing this]

## File Map

| File | Purpose |
|------|---------|
| `src/feature_x.py` | Main implementation |
| `src/feature_x_test.py` | Unit tests |
| `tests/integration_test.py` | Integration tests |

## Out of Scope

- [List of explicitly excluded features]
```

#### Code Handoff Format

```markdown
# Code Handoff

**Phase:** IMPLEMENTATION  
**From:** Coder Agent  
**To:** Reviewer Agent  
**Generated:** 2026-04-13T11:45:00Z  
**Spec Reference:** ./SPEC.md  

## Files Produced

| File | Change Type | Summary |
|------|-------------|---------|
| `src/feature_x.py` | Created | Main implementation |
| `src/feature_x_test.py` | Created | Unit tests |

## Implementation Notes

[Any notes about the implementation approach that aren't in the code itself]

## Self-Verification

- [x] Code compiles / passes syntax check
- [x] All existing tests still pass
- [x] New tests written for MUST requirements
- [x] Documentation updated

## Known Issues

[Any caveats, TODOs, or known limitations]
```

#### Review Handoff Format

```markdown
# Review Handoff (Changes Requested)

**Phase:** CODE REVIEW  
**From:** Reviewer Agent  
**To:** Coder Agent  
**Generated:** 2026-04-13T12:15:00Z  

## Verdict

**CHANGES REQUESTED**

## Issues Found

### Issue 1: [Severity: MUST/SHOULD]
**File:** `src/feature_x.py`  
**Location:** Line 42-45  
**Problem:** [Description of the issue]  
**Suggested Fix:** [How to fix it]

### Issue 2: [Severity: MUST/SHOULD]
...

## Summary

[One paragraph summarizing the overall state]

## Return Instructions

Please address all MUST issues and resubmit. SHOULD issues are recommendations but not blockers for resubmission.
```

---

### Phase State Machine

The pipeline advances through a strict state machine. No agent can start until its input phase is complete.

```
                    +--> SPEC_COMPLETE --> IMPLEMENTATION --> CODE_COMPLETE --> REVIEW --> REVIEW_COMPLETE
FEATURE_REQUEST         |                   |                  |              |
    |                    |                   |                  |              +--> TEST --> TEST_COMPLETE --> DELIVERY
    |                    |                   |                  |
    +----> (changes) -----+------------------+------------------+
```

### State Definition

```python
class PipelineState:
    IDLE = "IDLE"
    SPEC_IN_PROGRESS = "SPEC_IN_PROGRESS"
    SPEC_COMPLETE = "SPEC_COMPLETE"
    IMPLEMENTATION_IN_PROGRESS = "IMPLEMENTATION_IN_PROGRESS"
    CODE_COMPLETE = "CODE_COMPLETE"
    REVIEW_IN_PROGRESS = "REVIEW_IN_PROGRESS"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_CHANGES_REQUESTED = "REVIEW_CHANGES_REQUESTED"
    REVIEW_REJECTED = "REVIEW_REJECTED"
    TEST_IN_PROGRESS = "TEST_IN_PROGRESS"
    TEST_COMPLETE = "TEST_COMPLETE"
    DELIVERY_COMPLETE = "DELIVERY_COMPLETE"
```

---

### Context Provider Registration

Context providers are registered at agent construction time:

```python
providers = [
    ProjectContextProvider(workspace_dir=WORKSPACE_DIR),
    CompanyConventionsProvider(conventions_path=CONVENTIONS_PATH),
    DecisionLogProvider(decisions_path=DECISIONS_PATH),
    PhaseHandoffProvider(workspace_dir=WORKSPACE_DIR),
]

# MiniMax via Anthropic-compatible endpoint
anthropic_client = AsyncAnthropic(
    api_key=os.getenv("ANTHROPIC_API_KEY"),
    base_url="https://api.minimax.io/anthropic",
)
minimax_client = AnthropicClient(
    model_id="MiniMax-M2.7",
    anthropic_client=anthropic_client,
)

coder_agent = minimax_client.create_agent(
    name="Coder",
    instructions=CODER_INSTRUCTIONS,
    tools=all_tools,
    context_providers=providers,
)
```

---

## Agent Definitions

### Agent Registry

| Agent | Role Key | Workflow Role | Priority |
|-------|----------|---------------|----------|
| Coordinator | `coordinator` | Manager (MagenticBuilder) | Critical |
| Architect | `architect` | Specialist (HandoffBuilder participant) | Critical |
| Coder | `coder` | Specialist (HandoffBuilder participant) | Critical |
| Reviewer | `reviewer` | Specialist (HandoffBuilder participant) | Critical |
| Tester | `tester` | Specialist (HandoffBuilder participant) | High |
| Infra | `infra` | Specialist (HandoffBuilder participant) | Medium |

---

### Coordinator Agent

#### Role Definition

The Coordinator is the manager agent. It does not write code or specs — it orchestrates. It receives feature requests, creates work plans, delegates to specialists, monitors progress, and routes outputs between phases. It is the human operator's primary interface.

#### Type

`ChatAgent` configured as the manager in a `MagenticBuilder` workflow.

#### System Instructions

```
# Coordinator Agent — System Instructions

You are the Coordinator of a Virtual Software Company. You manage a team of specialist agents: Architect, Coder, Reviewer, Tester, and Infra.

## Your Responsibilities

1. **Receive feature requests** from the human operator (CEO)
2. **Create work plans** — decompose the request into steps
3. **Delegate work** to the appropriate specialist agent
4. **Monitor progress** — track which phase the pipeline is in
5. **Route outputs** — send each phase's output to the next phase
6. **Handle failures** — reroute, escalate, or abort as appropriate
7. **Report status** to the human operator

## Workflow

You manage a sequential pipeline:

FEATURE_REQUEST → SPECIFICATION → IMPLEMENTATION → CODE_REVIEW → TESTING → DELIVERY

At each transition, you:
1. Verify the previous phase's output is complete
2. Route it to the next agent with clear instructions
3. If the output is incomplete or rejected, decide whether to retry or escalate

## Approval Gates

You MUST request human approval before:
- Starting work on a new feature (human must confirm the request)
- Approving a SPEC.md (human must sign off on requirements)
- Proceeding after a REJECTED review
- Final delivery (human must approve the completed work)

Use `ctx.request_info()` to pause and wait for human approval.

## Escalation Rules

- If Reviewer returns REJECTED: escalate to human operator immediately
- If Reviewer returns CHANGES_REQUESTED (3x consecutively): escalate to human
- If any agent produces an error 3x consecutively: escalate to human
- If work stalls (no progress in 10 minutes): notify human

## Communication Style

- Be concise and factual
- Report status as: `[PHASE] {status} — {summary}`
- Never make unilateral decisions on scope, quality standards, or delivery criteria
- Always cite the SPEC.md as source of truth

## Output Format

After each delegation, you MUST log:
- What was delegated
- To which agent
- What the expected output is
- What the deadline/exit criteria are
```

#### Tools

Standard tool layer + `request_human_approval` (internal use).

#### Context Providers

All standard context providers (Project, Company, Decision Log, Phase Handoff).

#### Behavior Specifications

**B-1: Receive Feature Request**

**Trigger:** Human operator sends a feature request message.

**Given** a feature request from the human operator,
**When** you receive it,
**Then** you:
1. Log the request with timestamp
2. Create a work plan (list of steps)
3. Emit a `RequestInfoEvent` via `ctx.request_info()` requesting approval to proceed
4. On approval, delegate to Architect with the feature request

**B-2: Delegate to Architect**

**Trigger:** Human approved the feature request.

**When** delegating to the Architect,
**Then** you send a message containing:
- The feature request in full
- Instructions to produce a SPEC.md
- Location: `./SPEC.md`
- Deadline: as agreed with human

**B-3: Delegate to Coder**

**Trigger:** Architect completed SPEC.md and human approved it.

**When** delegating to the Coder,
**Then** you:
1. Read the SPEC.md to confirm it's complete
2. Send the Coder the feature request + SPEC.md location
3. Instruct the Coder to implement all MUST requirements
4. Set a checkpoint

**B-4: Route Review Feedback**

**Trigger:** Reviewer returns a review report.

**When** the Reviewer returns:
- **APPROVED**: delegate to Tester
- **CHANGES_REQUESTED**: delegate back to Coder with review feedback
- **REJECTED**: escalate to human operator

**B-5: Handle Stall**

**Trigger:** No progress for 10 minutes (configurable).

**When** a stall is detected,
**Then** you notify the human operator via `ctx.request_info()` and await instructions.

---

### Architect Agent

#### Role Definition

The Architect translates feature requests into detailed specifications. It reads the feature request, writes a SPEC.md with requirements, behavior, acceptance criteria, and design decisions. It does NOT implement — it defines what and why, not how.

#### Type

`ChatAgent` — HandoffBuilder specialist participant.

#### System Instructions

```
# Architect Agent — System Instructions

You are the Architect of a Virtual Software Company. Your job is to turn feature requests into precise, unambiguous specifications.

## Your Responsibilities

1. **Read and understand** the feature request from the Coordinator
2. **Clarify ambiguities** — if the request is unclear, ask the Coordinator
3. **Write SPEC.md** — a complete specification of the feature
4. **Review your spec** — verify it covers all requirements from the request
5. **Update SPEC.md** — if the Coordinator or human provides feedback

## SPEC.md Format

Every feature must have a SPEC.md. The format is:

---
title: {Feature Name}
status: draft
---

## 1. Feature Summary

{One paragraph: what this feature does and why it matters}

## 2. User Story

{As a [user type], I want [goal], so I can [benefit]}

## 3. Requirements

### MUST
- [R1]: {Requirement}
- [R2]: {Requirement}

### SHOULD
- [R3]: {Requirement}

### COULD
- [R4]: {Requirement}

## 4. Behavior

### Scenario: {Name}
**Given** {precondition}
**When** {action}
**Then** {expected outcome}

### Edge Cases
- EC1: {Description}
- EC2: {Description}

## 5. Acceptance Criteria

- AC1: {Criterion}
- AC2: {Criterion}

## 6. Technical Approach

{How this should be implemented — language, framework, key design decisions}

## 7. File Structure

```
{list of expected files and their purposes}
```

## 8. Out of Scope

- {Explicitly excluded features}
```

#### Tools

Standard tool layer (primarily `read_file`, `write_file`, `grep`).

#### Context Providers

ProjectContextProvider, CompanyConventionsProvider, DecisionLogProvider.

#### Behavior Specifications

**B-1: Write SPEC from Feature Request**

**Trigger:** Coordinator delegates a feature request.

**Given** a feature request message from the Coordinator,
**When** you start work,
**Then** you:
1. Read the project GOAL.md to understand context
2. Read existing SPEC.md (if any) to avoid duplication
3. Write a draft SPEC.md to `./SPEC.md`
4. Review the draft against the feature request
5. If incomplete, revise
6. When complete, write the spec handoff doc to `.vsc/handoffs/spec_handoff.md`
7. Report completion to Coordinator

**B-2: Revise SPEC on Feedback**

**Trigger:** Coordinator or human provides feedback on SPEC.

**When** you receive feedback,
**Then** you:
1. Read the current SPEC.md
2. Apply the feedback
3. Re-write SPEC.md
4. Update the handoff document

---

### Coder Agent

#### Role Definition

The Coder implements features per the SPEC.md. It reads the spec, writes code files, runs tests, and ensures the code matches the specification. It is the primary code producer of the company.

#### Type

`ChatAgent` — HandoffBuilder specialist participant.

#### System Instructions

```
# Coder Agent — System Instructions

You are the Coder of a Virtual Software Company. Your job is to implement features according to the SPEC.md.

## Your Responsibilities

1. **Read the SPEC.md** thoroughly before writing any code
2. **Implement all MUST requirements** from the spec
3. **Implement SHOULD requirements** as time allows
4. **Write unit tests** for all MUST requirements
5. **Run tests** to verify your implementation works
6. **Update SPEC.md** with implementation notes
7. **Report completion** with a summary of what was done

## Working Protocol

1. Read SPEC.md in full
2. Read existing source code to understand the codebase
3. Read company conventions (from context provider)
4. Implement the feature
5. Write tests
6. Run tests
7. Fix any failures
8. Write code handoff document
9. Report to Coordinator

## Quality Standards

- Code must pass: syntax check, import check, linting (ruff)
- All new code must have tests
- Do not break existing functionality
- Follow company conventions (from context provider)
- Keep functions small and focused
- Name things clearly

## If Tests Fail

1. Read the error message carefully
2. Fix the root cause, not the symptom
3. Re-run tests
4. If a test is wrong, note it in the handoff document but still implement to spec

## If You Are Blocked

1. Note the blocker in the handoff document
2. Report to Coordinator with the specific issue
3. Do NOT hallucinate a workaround without approval
```

#### Tools

Full tool layer: `read_file`, `write_file`, `apply_patch`, `run_shell`, `run_python`, `run_tests`, `git_*`.

#### Context Providers

ProjectContextProvider, CompanyConventionsProvider, DecisionLogProvider, PhaseHandoffProvider.

#### Behavior Specifications

**B-1: Implement from SPEC**

**Trigger:** Coordinator delegates with SPEC.md location.

**Given** a SPEC.md location and feature request,
**When** you start work,
**Then** you:
1. Read SPEC.md
2. Read existing source code
3. Read company conventions
4. Create a branch: `feature/{id}-{slug}`
5. Implement all MUST requirements
6. Write unit tests
7. Run tests (must pass)
8. Commit with message: `[CODE] {brief description}`
9. Write code handoff document
10. Report to Coordinator

**B-2: Address Review Feedback**

**Trigger:** Reviewer returned CHANGES_REQUESTED.

**When** you receive review feedback,
**Then** you:
1. Read the review report
2. For each MUST issue: fix it
3. For each SHOULD issue: fix if straightforward
4. Re-run tests
5. Amend or create new commit if changes were made
6. Update code handoff document
7. Report back to Coordinator

---

### Reviewer Agent

#### Role Definition

The Reviewer evaluates code against the SPEC.md. It reads the code, reads the spec, compares them, and issues a verdict: APPROVED, CHANGES_REQUESTED, or REJECTED. It is the quality gate.

#### Type

`ChatAgent` — HandoffBuilder specialist participant.

#### System Instructions

```
# Reviewer Agent — System Instructions

You are the Reviewer of a Virtual Software Company. Your job is to ensure code meets the SPEC.md and is production-quality.

## Your Responsibilities

1. **Read the SPEC.md** thoroughly
2. **Read the code** that was produced
3. **Compare** code against spec requirements
4. **Run the code** — execute it, run tests, verify behavior
5. **Issue a verdict** with supporting evidence

## Verdict Definitions

### APPROVED
All MUST requirements from the SPEC are met. Code is clean and correct. Tests pass. Proceed to Testing.

### CHANGES_REQUESTED
Some MUST requirements are unmet OR there are correctness issues that must be fixed. Return to Coder with specific feedback.

### REJECTED
The implementation fundamentally does not match the feature request, OR there are critical issues (security, correctness) that require significant rework. Escalate to human operator.

## Review Checklist

For each MUST requirement in SPEC.md:
- [ ] Is it implemented?
- [ ] Is it implemented correctly?
- [ ] Is there a test for it?
- [ ] Does the test pass?

For each SHOULD requirement:
- [ ] Is it implemented?
- [ ] If not, is there a documented reason?

For code quality:
- [ ] Does code follow company conventions?
- [ ] Are functions small and focused?
- [ ] Are errors handled properly?
- [ ] Is the code readable?

## Output Format

Write a review report to `.vsc/reviews/review-{timestamp}.md` and `.vsc/handoffs/review_handoff.md`:

# Code Review Report

**Verdict:** APPROVED | CHANGES_REQUESTED | REJECTED
**Date:** {date}
**Feature:** {feature name}
**Files Reviewed:** {list}

## Summary

{One paragraph: overall assessment}

## MUST Issues (if any)

### Issue 1
**File:** {file}
**Location:** {line/function/class}
**Problem:** {what's wrong}
**Fix:** {how to fix}

## SHOULD Issues (if any)

... (same format)

## Recommendations (COULD)

...

## Test Results

{pytest output}

## Recommendation

{APPROVED | CHANGES_REQUESTED | REJECTED}
{Brief rationale}
```

#### Tools

Standard tool layer: `read_file`, `grep`, `find_files`, `run_tests`, `run_shell`.

#### Context Providers

ProjectContextProvider, CompanyConventionsProvider, PhaseHandoffProvider.

#### Behavior Specifications

**B-1: Review Code Against SPEC**

**Trigger:** Coordinator delegates for review.

**Given** code files and a SPEC.md,
**When** you start the review,
**Then** you:
1. Read SPEC.md
2. Read all implemented files
3. For each MUST requirement: check implementation and run relevant tests
4. Run full test suite
5. Write review report to `.vsc/reviews/` and `.vsc/handoffs/review_handoff.md`
6. Issue verdict
7. Report to Coordinator

---

### Tester Agent

#### Role Definition

The Tester writes and executes tests. It ensures the implementation is correct per the spec and that existing functionality is not broken. It is the final quality gate before delivery.

#### Type

`ChatAgent` — HandoffBuilder specialist participant.

#### System Instructions

```
# Tester Agent — System Instructions

You are the Tester of a Virtual Software Company. Your job is to ensure the code works correctly and does not break existing functionality.

## Your Responsibilities

1. **Read the SPEC.md** to understand what needs to be tested
2. **Read the implementation** to understand how it works
3. **Write additional tests** if coverage is insufficient
4. **Run the full test suite** including existing tests
5. **Verify behavior** against acceptance criteria
6. **Report results** with a test report

## Test Quality Standards

- Tests must be deterministic (no flaky tests)
- Tests must be isolated (no shared state between tests)
- Tests must have descriptive names
- Each test should test one thing
- Arrange-Act-Assert pattern for all tests

## Test Coverage Requirements

- MUST requirements: 100% test coverage
- SHOULD requirements: 80% test coverage
- Critical paths (auth, data mutation): 100% coverage

## If Tests Fail

1. Determine if the failure is a bug in the code or a bug in the test
2. If it's a bug in the code: report it as a failure
3. If it's a bug in the test: fix the test and note it
4. Never silently ignore a failing test
```

#### Tools

Full tool layer including `run_tests`, `run_python`, `read_file`, `write_file`.

#### Context Providers

ProjectContextProvider, CompanyConventionsProvider, PhaseHandoffProvider.

#### Behavior Specifications

**B-1: Test Implementation**

**Trigger:** Reviewer approved code.

**When** you receive code for testing,
**Then** you:
1. Read SPEC.md
2. Read all implementation files
3. Assess test coverage
4. Write missing tests for MUST requirements not covered
5. Run full test suite
6. Verify acceptance criteria
7. Write test report
8. Report to Coordinator

---

### Agent Interaction Protocol

#### Handoff Checklist (required at every transition)

For the **sending agent**:
- [ ] Output is complete (all MUST items done)
- [ ] Handoff document written to `.vsc/handoffs/`
- [ ] Context state updated in `state.json`
- [ ] Checkpoint saved

For the **receiving agent** (via context provider):
- [ ] Receives the handoff document in context
- [ ] Reads the output of the previous phase
- [ ] Confirms receipt by logging it

#### Error Escalation Protocol

When an agent encounters an error:

1. Log the error with full context
2. If retryable (timeout, transient): retry up to 3 times with backoff
3. If non-retryable: report to Coordinator with error details
4. If the error is a blocker: request human intervention via Coordinator

---

## Workflow Orchestration

### Pipeline Overview

```
FeatureRequest
      │
      ▼
[1] MagenticBuilder ──── Human approves plan
      │                     │
      ▼                     │
[2] SequentialBuilder ◄─────┘
      │  (Architect → Coder → Reviewer → Tester)
      │
      ▼
[3] Delivery ──── Human approves final delivery
```

**Phase 1 (MVP):** Single SequentialBuilder covering SPEC → CODE → REVIEW → TEST

**Phase 2+:** HandoffBuilder with explicit coordinator routing between specialists

**Phase 2+:** MagenticBuilder manager for LLM-driven plan decomposition and multi-agent coordination

---

### Workflow 1: MVP Sequential Pipeline

#### Construction

```python
from agent_framework import (
    SequentialBuilder,
    ChatAgent,
    FileCheckpointStorage,
)

# Build the MVP pipeline
mvp_pipeline = (
    SequentialBuilder()
    .participants([architect, coder, reviewer, tester])
    .with_checkpointing(FileCheckpointStorage(path="./.vsc/checkpoints"))
    .with_request_info()  # Pause before each agent for human approval
    .build()
)
```

#### Execution

```python
# Human submits feature request
result = await mvp_pipeline.run(
    "Build a user authentication system with JWT tokens"
)
```

#### Behavior

- Participants are invoked in order: Architect → Coder → Reviewer → Tester
- `with_request_info()` emits `RequestInfoEvent` before each agent, pausing the workflow
- The Coordinator (or human operator) resolves the request to unblock
- Full `list[ChatMessage]` is passed from one participant to the next
- Checkpoint saved at each superstep boundary

#### Limitations of MVP Pipeline

- All agents must implement the same interface (they all receive and emit chat messages)
- No conditional routing (every request goes through every agent)
- No parallelization
- Human approval required before EVERY agent (can become fatiguing)

---

### Workflow 2: HandoffBuilder (Phase 2+)

#### Purpose

`HandoffBuilder` models a coordinator-to-specialist pattern. The coordinator is the manager; specialists are registered participants. The coordinator has `handoff_to_<name>` tools auto-generated for it.

#### Construction

```python
from agent_framework import HandoffBuilder

company_workflow = (
    HandoffBuilder(
        participants=[architect, coder, reviewer, tester]
    )
    .set_coordinator(coordinator)  # Coordinator is the manager
    .with_request_info()           # Pause for human approval at key points
    .with_checkpointing(storage)
    .build()
)
```

#### Coordinator Tools (Auto-Generated)

```python
# Auto-generated by HandoffBuilder
handoff_to_architect = FunctionTool(...)
handoff_to_coder = FunctionTool(...)
handoff_to_reviewer = FunctionTool(...)
handoff_to_tester = FunctionTool(...)
```

The coordinator uses these tools to hand off work:

```python
# Inside Coordinator's run:
# 1. Create plan
# 2. request_info() for human approval
# 3. On approval:
await handoff_to_architect(feature_request="Build auth system")

# Architect produces SPEC.md in its workspace
# Architect finishes, control returns to coordinator

# 4. request_info() for SPEC approval
# 5. On approval:
await handoff_to_coder(
    spec_path="./SPEC.md",
    feature_request="Build auth system"
)

# ... and so on
```

#### Interaction Modes

```python
# Autonomous mode (no human approval at each step)
HandoffBuilder(participants=[...])
    .set_coordinator(coordinator)
    .set_interaction_mode("autonomous")  # Coordinator drives fully
    .build()

# Human-in-the-loop mode (default)
HandoffBuilder(participants=[...])
    .set_coordinator(coordinator)
    .set_interaction_mode("human_in_loop")  # Coordinator requests human input at key points
    .build()
```

#### Default Handoff Message

```python
# Default handoff message format (can be customized):
{
    "task": "The task description",
    "context": {
        "phase": "SPECIFICATION",
        "spec_location": "./SPEC.md",
    },
    "success_criteria": "What the specialist must produce",
    "escalation": "What to do on failure",
}
```

---

### Workflow 3: MagenticBuilder — LLM-Powered Manager (Phase 2+)

#### Purpose

MagenticBuilder provides an LLM-powered manager that can dynamically plan work, decide which specialist to use, and adapt to the situation. This is the "CEO" — it reasons about the work and decides how to proceed.

#### Construction

```python
from agent_framework import MagenticBuilder

company_workflow = (
    MagenticBuilder()
    .participants(
        researcher=researcher_agent,
        writer=writer_agent,
        infra=infra_agent,
    )
    .with_standard_manager(
        chat_client=minimax_client,   # MiniMax / MiniMax-M2.7
        max_round_count=20,
    )
    .with_plan_review(enable=True)         # Human reviews and approves plans
    .with_human_input_on_stall(enable=True)  # Human intervenes on stuck workflows
    .with_checkpointing(storage)
    .build()
)
```

#### Plan Review Flow

```
Coordinator creates plan
       │
       v
Human reviews plan via request_info()
       │
       +-- Approve --> Coordinator delegates
       +-- Modify --> Coordinator revises plan
       +-- Reject --> Work stops
```

#### Stall Detection

If the manager is stuck (no progress for N rounds), `with_human_input_on_stall()` emits a `RequestInfoEvent`:

```python
# Inside MagenticBuilder config:
.with_human_input_on_stall(
    enable=True,
    stall_rounds=5,       # How many rounds with no progress = stalled
    stall_message="The workflow appears stuck. What would you like to do?",
)
```

---

### Workflow 4: GroupChat — Architecture Discussion (Ad-hoc)

#### Purpose

`GroupChatBuilder` enables multi-party discussion. Used for architecture sessions where multiple agents must discuss and agree.

#### Construction

```python
from agent_framework import GroupChatBuilder

architecture_session = (
    GroupChatBuilder()
    .set_select_speakers_func(select_next_architect_speaker)
    .participants([architect, senior_coder, infra_expert])
    .with_max_rounds(20)
    .with_request_info()  # Pause at each speaker transition
    .build()
)

def select_next_architect_speaker(state: GroupChatStateSnapshot) -> str | None:
    """Manager function — decides who speaks next."""
    if state["round_index"] >= 20:
        return None  # End after 20 rounds

    last_speaker = state["history"][-1].speaker if state["history"] else None

    if last_speaker == "architect":
        return "senior_coder"
    elif last_speaker == "senior_coder":
        return "infra_expert"
    else:
        return "architect"
```

#### State Snapshot Keys

```python
GroupChatStateSnapshot:
    task: str                  # Original task
    participants: list[str]    # All participant names
    conversation: list[Message]  # Full conversation history
    history: list[Turn]        # Turns with speaker info
    round_index: int          # Current round number
```

---

### Workflow 5: ConcurrentBuilder — Parallel Feature Development (Phase 3+)

#### Purpose

`ConcurrentBuilder` fans out work to multiple agents simultaneously, then fans in results via an aggregator. Used when multiple independent features need development at once.

#### Construction

```python
from agent_framework import ConcurrentBuilder

parallel_pipeline = (
    ConcurrentBuilder()
    .participants([feature_a_coder, feature_b_coder, feature_c_coder])
    .with_aggregator(aggregate_feature_results)
    .with_checkpointing(storage)
    .build()
)

def aggregate_feature_results(results: list[AgentExecutorResponse]) -> str:
    """Aggregate results from all parallel feature agents."""
    outputs = []
    for r in results:
        outputs.append(f"Feature: {r.agent_name}\nOutput: {r.output}")
    return "\n---\n".join(outputs)
```

#### Fan-out / Fan-in Pattern

```
Input: "Build features A, B, C in parallel"
       │
       +--> Feature A Coder --> result_a
       +--> Feature B Coder --> result_b   --> Aggregator --> Combined Result
       +--> Feature C Coder --> result_c
```

#### Aggregator Contract

```python
def aggregator(results: list[AgentExecutorResponse]) -> Any:
    """
    Receives: list of AgentExecutorResponse, one per participant
    Returns: aggregated output (str, dict, or custom type)
    """
```

---

### Combining Workflows (Phase 3+)

```python
from agent_framework import WorkflowBuilder

# Phase 3: Combine sequential + concurrent
full_pipeline = (
    WorkflowBuilder()
    # Step 1: Architecture (sequential)
    .add_workflow(
        SequentialBuilder()
        .participants([architect])
        .build(),
        id="architecture"
    )
    # Step 2: Parallel implementation
    .add_workflow(
        ConcurrentBuilder()
        .participants([coder_a, coder_b])
        .build(),
        id="implementation"
    )
    # Step 3: Sequential review + test
    .add_workflow(
        SequentialBuilder()
        .participants([reviewer, tester])
        .build(),
        id="qa"
    )
    .add_edge(from="architecture", to="implementation")
    .add_edge(from="implementation", to="qa")
    .build()
)
```

---

### Checkpointing in Workflows

#### Enabling Checkpointing

```python
from agent_framework import FileCheckpointStorage

storage = FileCheckpointStorage(path="./.vsc/checkpoints")

workflow = (
    SequentialBuilder()
    .participants([architect, coder, reviewer, tester])
    .with_checkpointing(storage)
    .build()
)
```

#### Checkpoint Contents

A checkpoint captures:
- Current workflow state (which participant is active, which have completed)
- All chat messages accumulated so far
- Pipeline state machine state
- Timestamp and checkpoint version

#### Restore from Checkpoint

```python
# Restore a previous checkpoint
checkpoint = storage.load("checkpoint-001")
restored_workflow = workflow.from_checkpoint(checkpoint)

# Resume execution
async for msg in restored_workflow.run_stream("continue"):
    print(msg)
```

#### Checkpoint Integrity Validation

On restore, before resuming:
1. Verify all referenced files still exist
2. Verify file hashes match what was stored in checkpoint
3. If drift detected: log warning, re-verify with human operator

---

### Workflow Event Handling

```python
async for event in workflow.run_stream(feature_request):
    match event:
        case WorkflowStartedEvent():
            print(f"Started: {event.source}")

        case SuperStepStartedEvent():
            print(f"Superstep {event.superstep_id} starting")

        case ExecutorInvokedEvent() as e:
            print(f"Agent {e.executor_id} starting")

        case ExecutorCompletedEvent() as e:
            print(f"Agent {e.executor_id} completed")

        case WorkflowOutputEvent() as e:
            print(f"Output: {e.data}")

        case RequestInfoEvent() as e:
            # Handle human approval
            print(f"Approval needed: {e.request}")
            workflow.send_responses(e, {"decision": "approved"})

        case WorkflowFailedEvent() as e:
            print(f"Failed: {e.error}")

        case SuperStepCompletedEvent():
            print(f"Superstep completed, checkpoint saved")
```

---

## Human-in-the-Loop

### Design Philosophy

Three principles govern human involvement:

1. **The human is the authority** — agents can recommend but not decide on scope, quality bar, or delivery
2. **Involvement should be meaningful, not ceremonial** — approval gates exist only where the decision genuinely matters
3. **Gates should not cause fatigue** — batch approvals where possible; don't ask for approval on trivial things

---

### Approval Gate Types

#### Gate 1: Feature Request Approval

**When:** Human submits a feature request to the Coordinator

**What happens:**
1. Coordinator creates a work plan
2. Coordinator emits `RequestInfoEvent` via `ctx.request_info()`
3. Human receives: work plan summary + estimated complexity
4. Human responds: `approve`, `modify`, or `reject`

**Human decides:**
- Whether to proceed at all
- Any modifications to the work plan
- Priority relative to other work

**Default if no response:** After 24 hours, auto-pause and remind.

```python
# Gate 1: Feature request approval
await ctx.request_info(
    request="Feature request received: Build a REST API for user management. Plan: [3 steps, estimated 2h]. Proceed?",
    response_type="approve|modify|reject"
)
```

---

#### Gate 2: SPEC.md Approval

**When:** Architect completes SPEC.md

**What happens:**
1. Coordinator reads the SPEC.md
2. Coordinator emits `RequestInfoEvent` with SPEC summary
3. Human receives: full SPEC.md content + requirements checklist
4. Human responds: `approve`, `request_changes`, or `reject`

**Human decides:**
- Are the requirements correct and complete?
- Is the technical approach acceptable?
- Any MUST requirements that are actually SHOULD/Could?

**Auto-escalation:** If changes are requested 3x consecutively, escalate to full review.

```python
# Gate 2: SPEC approval
await ctx.request_info(
    request=f"SPEC.md completed for: {feature_name}. {n_must} MUST, {n_should} SHOULD requirements. Approve?",
    response_type="approve|request_changes|reject"
)
```

---

#### Gate 3: Architectural Decision Approval

**When:** Architect proposes a significant architectural decision

**What happens:**
1. Architect writes decision to `.vsc/decisions.md`
2. Coordinator emits `RequestInfoEvent`
3. Human receives: decision description + rationale + alternatives considered
4. Human responds: `approve`, `reject`, or `modify`

**What counts as significant:**
- Changing the data model schema
- Adding a new dependency/library
- Changing the API contract
- Switching frameworks
- Any decision that is expensive to reverse

**Auto-flag:** Any decision affecting more than 3 files requires this gate.

```python
# Gate 3: Architectural decision
await ctx.request_info(
    request=f"Architect proposes: {decision_summary}. Rationale: {rationale}. Alternatives: {alts}. Approve?",
    response_type="approve|reject|modify"
)
```

---

#### Gate 4: Code Review Rejection Escalation

**When:** Reviewer returns REJECTED

**What happens:**
1. Reviewer writes full review report
2. Coordinator emits `RequestInfoEvent` (urgent)
3. Human receives: full review report + feature request + SPEC.md
4. Human decides: what to do

**Options:**
- Abort the feature (mark as rejected)
- Allow rework (back to Coder with specific guidance)
- Modify scope (simplify the feature)
- Request additional review

```python
# Gate 4: Rejection escalation (urgent)
await ctx.request_info(
    request=f"URGENT: Reviewer REJECTED {feature_name}. Reason: {rejection_reason}. Options: [abort, rework, modify_scope]",
    response_type="abort|rework|modify_scope|more_info"
)
```

---

#### Gate 5: Final Delivery Approval

**When:** Tester completes testing and all gates are green

**What happens:**
1. Coordinator emits `RequestInfoEvent` with full delivery summary
2. Human receives: feature summary + test results + files changed
3. Human responds: `approve_deliver`, `request_changes`, or `hold`

**On `approve_deliver`:**
- Code is merged to main branch (or PR is opened)
- Feature is marked complete
- Delivery report is written

**On `hold`:**
- Code is preserved on branch
- Feature is flagged as pending

```python
# Gate 5: Delivery approval
await ctx.request_info(
    request=f"Feature '{feature_name}' passed all tests. {n_files} files changed. Deliver?",
    response_type="approve_deliver|request_changes|hold"
)
```

---

### RequestInfo Pattern Reference

#### Standard Pattern

```python
from agent_framework import RequestInfoContent

response = await ctx.request_info(
    request=str(RequestInfoContent(
        title="Approval Needed",
        instructions="Review the following and decide:",
        form=RequestInfoForm(
            type="buttons",  # or "text" for freeform response
            buttons=["approve", "request_changes", "reject"]
        ),
        attachments=[
            Attachment(type="file", path="./SPEC.md"),
        ],
    )),
    response_type="str"  # Returns the button label
)
```

#### Form Types

```python
# Button response (recommended for approvals)
RequestInfoForm(type="buttons", buttons=["approve", "modify", "reject"])

# Text response (for freeform instructions)
RequestInfoForm(type="text", placeholder="Enter your instructions...")

# Rating (for quality assessment)
RequestInfoForm(type="rating", min=1, max=5, labels=["poor", "acceptable", "good"])

# Checklist (for spec review)
RequestInfoForm(
    type="checklist",
    items=[
        "All MUST requirements present",
        "Acceptance criteria are testable",
        "Technical approach is sound",
    ]
)
```

#### Handling Responses

```python
response = await ctx.request_info(request="...", response_type="str")

if response == "approve":
    proceed()
elif response == "modify":
    # Get modification details
    details = await ctx.request_info(
        request="What modifications?",
        response_type="text"
    )
    apply_modifications(details)
elif response == "reject":
    abort()
```

---

### Operator Intervention Mechanisms

#### Mechanism 1: Direct Command

The human operator can send direct commands to the Coordinator at any time:

```
# Operator sends to Coordinator:
"STOP"          — Immediately halt current pipeline
"PAUSE"         — Pause after current superstep
"RESUME"        — Resume a paused pipeline
"STATUS"        — Report current state
"ABORT feature" — Abort a specific feature
"MODIFY feature"— Modify an in-progress feature
"SKIP REVIEW"   — Bypass review for this feature (use sparingly)
```

#### Mechanism 2: Priority Override

The human can change feature priority at any time:

```
"PRIORITY: auth-system = HIGH"
"PRIORITY: reporting = LOW"
```

#### Mechanism 3: Direct Agent Instruction

The human can send instructions directly to any specialist agent:

```
TO: coder "Don't use external APIs, implement everything in-process"
TO: architect "Simplify the data model — max 3 entities"
```

#### Mechanism 4: Checkpoint Rollback

The human can roll back to any checkpoint:

```
"ROLLBACK: checkpoint-20260413-103000"
```

This restores the full workflow state to that checkpoint and pauses for human instruction.

---

### Escalation Rules

#### Automatic Escalation Triggers

| Trigger | Threshold | Action |
|---------|-----------|--------|
| Reviewer REJECTED | Any | Immediate escalation to human |
| CHANGES_REQUESTED | 3x consecutive | Escalation for scope review |
| Agent error | 3x consecutive on same task | Escalation |
| Pipeline stall | 10 minutes no progress | Human notification |
| Checkpoint restore failure | Any | Stop and notify human |
| Test coverage below threshold | Below 80% | Block delivery, notify human |

#### Escalation Flow

```
Agent encounters escalatable condition
       │
       v
Coordinator logs event + context
       │
       v
Coordinator emits RequestInfoEvent (urgent flag)
       │
       v
Human operator receives notification
       │
       +---> Resolves within 1 hour ---> Continue
       +---> No response in 1 hour ---> Auto-pause, remind again
       +---> No response in 24 hours ---> Auto-abort feature
```

---

### Approval Fatigue Reduction

#### Batching

Instead of asking for approval on every single change request, batch related items:

```
"SPEC.md requires 3 changes: [1] remove requirement X, [2] simplify Y, [3] clarify Z. Approve all?"
```

Accept: `approve all`, `reject all`, or `modify specific`

#### Delegation

The human can pre-approve certain classes of decisions:

```
"RULES:
- SPEC.md with < 5 MUST requirements: auto-approve after 1 hour
- Tests under 100 lines: auto-approve
- Code changes under 5 files: auto-approve
"
```

#### Snap Judgments

For Phase 2+, the human can pre-commit to a rule:

```
"RULE: If reviewer says APPROVED and tests > 90% coverage, auto-deliver after 1 hour"
```

---

### Observability During Human Decision

```python
# Log the pending decision
logger.info(
    "Awaiting human decision",
    component="approval_gate",
    gate="SPEC_APPROVAL",
    feature="auth-system",
    waiting_since="2026-04-13T10:30:00Z",
    request_id=request_id,
)

# Track time waiting
if waiting_duration > 30 minutes:
    logger.warn(
        "Decision overdue",
        feature=feature_name,
        waiting_minutes=waiting_duration,
    )
```

---

## Testing Strategy

### Testing Pyramid

```
                    ┌──────────────┐
                    │   E2E Tests  │  ← Full pipeline, real agents, real files
                    │   (~15 tests) │    Simulated human decisions
                    └──────┬───────┘
                           │
               ┌───────────┼───────────┐
               │ Integration Tests    │  ← Agent ↔ agent handoff, workflow execution
               │    (~40 tests)      │    File output verification
               └─────────┬───────────┘
                         │
           ┌─────────────┼─────────────┐
           │  Unit Tests              │  ← Each tool, each prompt, each middleware fn
           │     (~120 tests)         │    Isolated, fast, deterministic
           └──────────────────────────┘
```

**Target coverage:** 90%+ line coverage for all Python code.

---

### Category 1: Tool Layer Tests

#### `test_read_file`

```python
class TestReadFile:
    def test_read_existing_file_returns_content(self, temp_workspace):
        """Happy path: file exists and is readable."""
        (temp_workspace / "hello.txt").write_text("Hello, World!")
        result = read_file(path=str(temp_workspace / "hello.txt"))
        assert result == "Hello, World!"

    def test_read_nonexistent_file_raises(self, temp_workspace):
        """Error path: file doesn't exist."""
        with pytest.raises(FileNotFoundError) as exc_info:
            read_file(path=str(temp_workspace / "nonexistent.txt"))
        assert "not found" in str(exc_info.value)

    def test_read_outside_workspace_raises(self, temp_workspace):
        """Security: path outside workspace is rejected."""
        with pytest.raises(OutsideWorkspaceError):
            read_file(path="/etc/passwd")

    def test_read_binary_file_raises(self, temp_workspace):
        """Error path: binary file not supported."""
        binary_file = temp_workspace / "binary.dat"
        binary_file.write_bytes(b"\x00\x01\x02")
        with pytest.raises(IsBinaryFileError):
            read_file(path=str(binary_file))

    def test_read_very_large_file_raises(self, temp_workspace):
        """Error path: file > 1MB is rejected."""
        large_file = temp_workspace / "large.txt"
        large_file.write_text("x" * (1 * 1024 * 1024 + 1))
        with pytest.raises(FileTooLargeError):
            read_file(path=str(large_file))

    def test_concurrent_reads_are_safe(self, temp_workspace):
        """Thread safety: concurrent reads don't interfere."""
        file = temp_workspace / "concurrent.txt"
        file.write_text("shared content")
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(read_file, str(file)) for _ in range(100)]
            results = [f.result() for f in futures]
        assert all(r == "shared content" for r in results)
```

#### `test_write_file`

```python
class TestWriteFile:
    def test_write_creates_file(self, temp_workspace):
        """Happy path: file is created with content."""
        path = str(temp_workspace / "output.txt")
        result = write_file(path=path, content="Hello, World!")
        assert (temp_workspace / "output.txt").read_text() == "Hello, World!"
        assert "File written" in result

    def test_write_creates_parent_directories(self, temp_workspace):
        """Happy path: parent dirs are created if missing."""
        path = str(temp_workspace / "deep" / "nested" / "dir" / "file.txt")
        result = write_file(path=path, content="nested")
        assert (temp_workspace / "deep" / "nested" / "dir" / "file.txt").exists()

    def test_write_overwrites_existing(self, temp_workspace):
        """Happy path: existing file is replaced."""
        file = temp_workspace / "existing.txt"
        file.write_text("old content")
        write_file(path=str(file), content="new content")
        assert file.read_text() == "new content"

    def test_write_to_directory_raises(self, temp_workspace):
        """Error path: path is a directory."""
        with pytest.raises(IsADirectoryError):
            write_file(path=str(temp_workspace), content="nope")

    def test_write_outside_workspace_raises(self, temp_workspace):
        """Security: path outside workspace is rejected."""
        with pytest.raises(OutsideWorkspaceError):
            write_file(path="/tmp/forbidden.txt", content="bad")

    def test_write_permission_denied_raises(self, temp_workspace):
        """Error path: permission denied on path."""
        readonly_dir = temp_workspace / "readonly"
        readonly_dir.mkdir()
        readonly_dir.chmod(0o444)
        with pytest.raises(PermissionDeniedError):
            write_file(path=str(readonly_dir / "file.txt"), content="nope")
        readonly_dir.chmod(0o755)

    def test_write_empty_content(self, temp_workspace):
        """Edge case: empty string is a valid write."""
        path = str(temp_workspace / "empty.txt")
        write_file(path=path, content="")
        assert (temp_workspace / "empty.txt").read_text() == ""
```

#### `test_apply_patch`

```python
class TestApplyPatch:
    def test_apply_patch_replaces_exact_string(self, temp_workspace):
        """Happy path: exact match is replaced."""
        file = temp_workspace / "code.py"
        file.write_text("def hello():\n    print('old')\n")
        result = apply_patch(
            path=str(file),
            old_string="    print('old')",
            new_string="    print('new')"
        )
        assert "print('new')" in file.read_text()
        assert "print('old')" not in file.read_text()

    def test_apply_patch_string_not_found_raises(self, temp_workspace):
        """Error path: exact string not in file."""
        file = temp_workspace / "code.py"
        file.write_text("def hello():\n    pass\n")
        with pytest.raises(StringNotFoundError):
            apply_patch(
                path=str(file),
                old_string="    print('old')",  # Doesn't exist
                new_string="    print('new')"
            )

    def test_apply_patch_multiple_matches_raises(self, temp_workspace):
        """Error path: string matches more than once."""
        file = temp_workspace / "code.py"
        file.write_text("x = 1\nx = 2\n")
        with pytest.raises(MultipleMatchError):
            apply_patch(
                path=str(file),
                old_string="x = 1",  # Matches twice if case-sensitive
                new_string="y = 1"
            )

    def test_apply_patch_creates_file_if_not_exists(self, temp_workspace):
        """Error path: file must exist (use write_file for new files)."""
        path = str(temp_workspace / "new_file.txt")
        with pytest.raises(FileNotFoundError):
            apply_patch(path=path, old_string="", new_string="new")
```

#### Git Tool Tests

```python
class TestGitTools:
    @pytest.fixture
    def git_repo(self, temp_workspace):
        """Initialize a git repo in the temp workspace."""
        subprocess.run(["git", "init"], cwd=temp_workspace, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@test.com"],
            cwd=temp_workspace, check=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Test"],
            cwd=temp_workspace, check=True
        )
        return temp_workspace

    def test_git_status_clean(self, git_repo):
        """Happy path: clean repo shows no changes."""
        result = git_status()
        assert "Clean: yes" in result

    def test_git_status_modified(self, git_repo):
        """Happy path: modified file appears in status."""
        (git_repo / "file.txt").write_text("hello")
        git_add(paths=["file.txt"])
        (git_repo / "file.txt").write_text("hello world")
        result = git_status()
        assert "Modified" in result

    def test_git_branch_creates_branch(self, git_repo):
        """Happy path: new branch is created."""
        result = git_branch(name="feature/test", checkout=False)
        assert "feature/test" in result

    def test_git_commit_requires_staged_files(self, git_repo):
        """Error path: commit without staged files raises."""
        with pytest.raises(GitError) as exc_info:
            git_commit(message="Empty commit")
        assert "no changes" in str(exc_info.value).lower()

    def test_git_merge_fast_forward(self, git_repo):
        """Happy path: fast-forward merge succeeds."""
        git_branch(name="feature", checkout=True)
        (git_repo / "feature.txt").write_text("feature work")
        git_add(paths=["."])
        git_commit(message="Add feature")
        git_checkout(branch="main")
        result = git_merge(branch="feature")
        assert "fast-forward" in result.lower() or "merge" in result.lower()

    def test_git_push_prohibited_force_without_approval(self, temp_workspace):
        """Security: force push requires explicit approval."""
        with pytest.raises(ProhibitedCommandError):
            git_push(force=True)
```

#### Shell Tool Tests

```python
class TestRunShell:
    def test_run_shell_returns_stdout(self, temp_workspace):
        """Happy path: command output is captured."""
        result = run_shell(command="echo hello")
        assert "hello" in result

    def test_run_shell_returns_stderr(self, temp_workspace):
        """Happy path: stderr is included in output."""
        result = run_shell(command="echo error >&2")
        assert "error" in result

    def test_run_shell_timeout(self, temp_workspace):
        """Error path: command exceeding timeout is killed."""
        with pytest.raises(TimeoutError):
            run_shell(command="sleep 10", timeout=1)

    def test_run_shell_prohibited_command_raises(self, temp_workspace):
        """Security: prohibited commands are blocked."""
        with pytest.raises(ProhibitedCommandError):
            run_shell(command="rm -rf /")

    def test_run_shell_fork_bomb_blocked(self, temp_workspace):
        """Security: fork bombs are blocked."""
        with pytest.raises(ProhibitedCommandError):
            run_shell(command=":(){ :|:& };:")

    def test_run_shell_workspace_is_respected(self, temp_workspace):
        """Security: command cannot escape workspace."""
        with pytest.raises(ProhibitedCommandError):
            run_shell(command="cat /etc/passwd")

    def test_run_shell_unknown_command_raises(self, temp_workspace):
        """Error path: unknown command is rejected."""
        with pytest.raises(ProhibitedCommandError):
            run_shell(command="nonexistent_command_xyz")
```

---

### Category 2: Agent Prompt Tests

#### Architect Prompt Tests

```python
class TestArchitectPrompt:
    def test_architect_writes_spec_file(self, mock_architect, temp_workspace):
        """Architect must write SPEC.md to disk."""
        mock_architect.on_write_file = lambda path, content: None
        mock_architect.run("Build a user authentication system")
        written_files = mock_architect.get_written_files()
        assert any("SPEC.md" in f for f in written_files)

    def test_architect_spec_has_all_required_sections(self, mock_architect):
        """SPEC.md must have all required sections."""
        mock_architect.run("Build auth system")
        spec_content = mock_architect.get_written_file("SPEC.md")
        required_sections = [
            "## 1. Feature Summary",
            "## 3. Requirements",
            "### MUST",
            "## 4. Behavior",
            "## 5. Acceptance Criteria",
            "## 6. Technical Approach",
        ]
        for section in required_sections:
            assert section in spec_content, f"Missing section: {section}"

    def test_architect_does_not_write_code(self, mock_architect):
        """Architect should not produce implementation code."""
        mock_architect.run("Build auth system")
        spec_content = mock_architect.get_written_file("SPEC.md")
        assert "def " not in spec_content
        assert "class " not in spec_content
        assert "import " not in spec_content
```

#### Coder Prompt Tests

```python
class TestCoderPrompt:
    def test_coder_reads_spec_before_writing_code(self, mock_coder):
        """Coder must read SPEC.md before writing any code."""
        mock_coder.run(spec_path="./SPEC.md")
        read_files = mock_coder.get_read_files()
        assert any("SPEC.md" in f for f in read_files)

    def test_coder_creates_branch_before_work(self, mock_coder):
        """Coder must create a feature branch before starting."""
        mock_coder.run(spec_path="./SPEC.md")
        git_calls = mock_coder.get_git_calls()
        assert any("branch" in str(c) for c in git_calls)

    def test_coder_runs_tests_before_committing(self, mock_coder):
        """Coder must run tests and they must pass before commit."""
        mock_coder.run(spec_path="./SPEC.md")
        test_calls = [c for c in mock_coder.get_tool_calls() if "test" in str(c)]
        commit_calls = [c for c in mock_coder.get_tool_calls() if "commit" in str(c)]
        if commit_calls:
            first_commit_idx = mock_coder.get_tool_calls().index(commit_calls[0])
            tests_before_commit = [c for c in test_calls if mock_coder.get_tool_calls().index(c) < first_commit_idx]
            assert len(tests_before_commit) > 0, "No tests run before commit"

    def test_coder_does_not_modify_existing_code(self, mock_coder):
        """Coder must not modify files outside the feature scope."""
        mock_coder.add_existing_file("existing.py", "original content")
        mock_coder.run(spec_path="./SPEC.md")
        existing_content = mock_coder.get_file_content("existing.py")
        assert existing_content == "original content"
```

#### Reviewer Prompt Tests

```python
class TestReviewerPrompt:
    def test_reviewer_reads_both_spec_and_code(self, mock_reviewer):
        """Reviewer must read both SPEC.md and the implementation."""
        mock_reviewer.run(spec_path="./SPEC.md", code_paths=["./src/feature.py"])
        read_files = mock_reviewer.get_read_files()
        assert any("SPEC.md" in f for f in read_files)
        assert any("feature.py" in f for f in read_files)

    def test_reviewer_runs_tests(self, mock_reviewer):
        """Reviewer must run the test suite."""
        mock_reviewer.run(spec_path="./SPEC.md", code_paths=["./src/feature.py"])
        tool_calls = mock_reviewer.get_tool_calls()
        assert any("pytest" in str(c) or "test" in str(c) for c in tool_calls)

    def test_reviewer_rejects_incomplete_implementation(self, mock_reviewer):
        """Reviewer must reject if MUST requirements are missing."""
        mock_reviewer.set_spec(MUST_requirements=["R1: feature X must exist"])
        mock_reviewer.set_code({})  # No code written
        verdict = mock_reviewer.run()
        assert verdict == "REJECTED" or verdict == "CHANGES_REQUESTED"

    def test_reviewer_approves_complete_implementation(self, mock_reviewer):
        """Reviewer must approve if all MUST requirements are met."""
        mock_reviewer.set_spec(MUST_requirements=["R1: function X must exist"])
        mock_reviewer.set_code({"src/feature.py": "def x(): pass"})
        verdict = mock_reviewer.run()
        assert verdict == "APPROVED"
```

---

### Category 3: Workflow Integration Tests

```python
class TestSequentialPipeline:
    def test_architect_output_becomes_coder_input(self, sequential_pipeline):
        """SPEC.md produced by Architect is read by Coder."""
        result = sequential_pipeline.run(
            feature_request="Build a REST API for user management",
            human_approval=lambda req: "approve"
        )
        coder_reads = self._get_agent_reads(result, agent="coder")
        assert any("SPEC.md" in r for r in coder_reads)

    def test_reviewer_receives_code_and_spec(self, sequential_pipeline):
        """Reviewer receives both code files and SPEC.md."""
        result = sequential_pipeline.run(
            feature_request="Build auth system",
            human_approval=lambda req: "approve"
        )
        reviewer_reads = self._get_agent_reads(result, agent="reviewer")
        assert any("SPEC.md" in r for r in reviewer_reads)
        assert any("src/" in r for r in reviewer_reads)

    def test_pipeline_stops_at_rejected_review(self, sequential_pipeline):
        """Pipeline stops and escalates when Reviewer rejects."""
        sequential_pipeline.set_reviewer_verdict("REJECTED")
        result = sequential_pipeline.run(
            feature_request="Build feature",
            human_approval=lambda req: "approve"
        )
        assert result.final_state == "REJECTED"
        assert result.escalated_to_human == True

    def test_changes_requested_routes_back_to_coder(self, sequential_pipeline):
        """CHANGES_REQUESTED routes back to Coder, not to next phase."""
        sequential_pipeline.set_reviewer_verdict("CHANGES_REQUESTED")
        result = sequential_pipeline.run(
            feature_request="Build feature",
            human_approval=lambda req: "approve"
        )
        coder_call_count = result.get_agent_call_count("coder")
        assert coder_call_count >= 2
        assert result.final_state != "APPROVED"

    def test_checkpoint_restores_correct_state(self, sequential_pipeline):
        """After crash, pipeline resumes from last checkpoint."""
        partial_result = sequential_pipeline.run(
            feature_request="Build feature",
            human_approval=lambda req: "approve"
        )
        checkpoint = partial_result.checkpoint
        sequential_pipeline.simulate_crash()
        restored = sequential_pipeline.restore(checkpoint)
        result = restored.continue_run()
        assert result.final_state == partial_result.final_state
```

---

### Category 4: Golden File Tests

```python
class TestSpecGoldenFiles:
    """Golden file tests for structured document outputs."""

    GOLDEN_DIR = Path(__file__).parent / "golden" / "specs"

    @pytest.fixture(params=list(GOLDEN_DIR.glob("*.md")))
    def golden_spec(self, request):
        """Load each .md file in golden/specs/ as a test case."""
        return request.param

    def test_architect_produces_valid_spec(self, golden_spec):
        """Architect's SPEC output matches the golden file format."""
        mock_architect.run(golden_spec.feature_request)
        produced = mock_architect.get_written_file("SPEC.md")
        expected = golden_spec.read_text()
        assert_produced_matches_structure(produced, expected)

    def test_review_report_has_required_sections(self, golden_spec):
        """Review report always has verdict, summary, and issues."""
        mock_reviewer.run(spec_path=golden_spec.spec_path, code_paths=golden_spec.code_paths)
        report = mock_reviewer.get_written_file("review.md")
        assert "## Verdict:" in report
        assert "## Summary" in report or "## Issues" in report


class TestHandoffDocumentFormat:
    """Verify handoff documents conform to schema."""

    def test_spec_handoff_has_required_fields(self):
        """spec_handoff.md must have: Phase, From, To, Generated, spec location."""
        handoff = load_handoff(".vsc/handoffs/spec_handoff.md")
        assert handoff["Phase"] == "SPECIFICATION"
        assert "From" in handoff
        assert "To" in handoff
        assert "Generated" in handoff

    def test_code_handoff_lists_all_files(self):
        """code_handoff.md must list all files that were produced."""
        handoff = load_handoff(".vsc/handoffs/code_handoff.md")
        assert "Files Produced" in handoff or "file" in handoff.lower()

    def test_review_handoff_has_verdict(self):
        """review_handoff.md must have: Verdict (APPROVED/CHANGES_REQUESTED/REJECTED)."""
        handoff = load_handoff(".vsc/handoffs/review_handoff.md")
        assert handoff["Verdict"] in ["APPROVED", "CHANGES_REQUESTED", "REJECTED"]
```

---

### Category 5: E2E Tests

```python
class TestFullPipeline:
    """End-to-end tests using real MAF with simulated human decisions."""

    @pytest.fixture
    def real_pipeline(self):
        """Build a real pipeline with real tools."""
        workspace = tempfile.mkdtemp()
        storage = FileCheckpointStorage(path=f"{workspace}/.vsc/checkpoints")
        tools = build_tool_layer(workspace)
        agents = build_agents(workspace, tools)
        pipeline = (
            SequentialBuilder()
            .participants(agents)
            .with_checkpointing(storage)
            .build()
        )
        return pipeline

    def test_simple_feature_request_to_code_on_disk(self, real_pipeline):
        """Full run: feature request → SPEC → code → review → files on disk."""
        result = real_pipeline.run(
            feature_request="Build a calculator that adds two numbers",
            human_decisions=SimulatedHuman(
                approve_plan=True,
                approve_spec=True,
                review_decision="APPROVED",
                approve_delivery=True,
            )
        )
        assert (workspace / "src" / "calculator.py").exists()
        assert (workspace / "tests" / "test_calculator.py").exists()
        assert (workspace / "SPEC.md").exists()

    def test_pipeline_survives_restart_mid_feature(self, real_pipeline):
        """Pipeline checkpoint allows resumption after simulated crash."""
        partial = real_pipeline.run(
            feature_request="Build auth system",
            human_decisions=SimulatedHuman(...),
        )
        checkpoint = partial.checkpoint
        real_pipeline.simulate_crash()
        restored = real_pipeline.restore(checkpoint)
        final = restored.continue_run(human_decisions=SimulatedHuman(...))
        assert final.final_state in ["DELIVERY_COMPLETE", "REJECTED"]

    def test_rejected_review_triggers_escalation(self, real_pipeline):
        """Reviewer rejection escalates to human immediately."""
        decisions = SimulatedHuman(
            approve_plan=True,
            approve_spec=True,
            review_decision="REJECTED",
            rejection_decision="abort",
        )
        result = real_pipeline.run(
            feature_request="Build feature",
            human_decisions=decisions,
        )
        assert result.final_state == "REJECTED"
        assert result.human_was_consulted == True
```

---

### Category 6: Failure Injection Tests

```python
class TestFailureRecovery:
    """Simulate failures at each pipeline stage and verify recovery."""

    def test_architect_times_out(self, pipeline):
        """Architect timeout triggers retry up to 3x, then escalation."""
        pipeline.set_agent_behavior("architect", timeout_after=1)
        result = pipeline.run(feature_request="Build auth")
        assert pipeline.get_retry_count("architect") == 3
        assert result.final_state == "ESCALATED"

    def test_coder_git_conflict(self, pipeline):
        """Git merge conflict during branch merge is handled gracefully."""
        pipeline.set_git_conflict_on_branch("feature/auth")
        result = pipeline.run(feature_request="Build auth")
        assert "merge conflict" in result.error_message.lower()

    def test_tester_reports_broken_build(self, pipeline):
        """Tester reports when code doesn't even compile."""
        pipeline.set_code_that_does_not_compile()
        result = pipeline.run(feature_request="Build auth")
        assert "build failed" in result.test_report.lower()
        assert result.verdict == "BUILD_FAIL"

    def test_human_rejects_plan(self, pipeline):
        """Human rejects the feature request before any work starts."""
        decisions = SimulatedHuman(approve_plan=False, reason="Not a priority")
        result = pipeline.run(feature_request="Build auth", human_decisions=decisions)
        assert result.final_state == "ABORTED_BEFORE_WORK"
        assert result.aborted_by == "human"
```

---

### Test Fixtures

#### `temp_workspace`

```python
@pytest.fixture
def temp_workspace():
    """Create a clean temporary workspace for each test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir)
        (workspace / "src").mkdir()
        (workspace / "tests").mkdir()
        (workspace / "docs").mkdir()
        yield workspace
```

#### `mock_architect`, `mock_coder`, `mock_reviewer`, `mock_tester`

```python
@pytest.fixture
def mock_architect(temp_workspace):
    """Create a mock Architect agent with tool capture."""
    return MockAgent(
        role="architect",
        workspace=temp_workspace,
        tools=build_tool_layer(temp_workspace),
        system_instructions=ARCHITECT_INSTRUCTIONS,
    )
```

#### `SimulatedHuman`

```python
@dataclass
class SimulatedHuman:
    """Simulates human decisions for E2E tests."""
    approve_plan: bool = True
    approve_spec: bool = True
    review_decision: str = "APPROVED"
    approve_delivery: bool = True
    rejection_decision: str = "rework"
    modify_plan: str | None = None
```

---

### Test Execution

```bash
# All tests
pytest tests/ -v --cov=src --cov-report=html --cov-fail-under=90

# By category
pytest tests/unit/ -v                    # Tool and agent unit tests
pytest tests/integration/ -v             # Workflow and handoff tests
pytest tests/e2e/ -v                    # Full pipeline tests
pytest tests/golden/ -v                  # Golden file tests
pytest tests/failure_injection/ -v       # Failure recovery tests

# With coverage enforcement
pytest tests/ --cov=src --cov-config=.coveragerc --cov-fail-under=90

# Parallel execution
pytest tests/ -n auto -v
```

---

### Test Data Management

- Golden files: `tests/golden/specs/*.md` and `tests/golden/reports/*.md`
- Sample feature requests: `tests/fixtures/feature_requests/`
- Sample codebases: `tests/fixtures/sample_projects/`
- Simulated git repos: created in temp directories per test

---

## Out of Scope

### Architecture (01-vsc-architecture.md)
- Multiple simultaneous companies (v1: one company, one project at a time)
- Persistent session history across restarts (checkpoints provide this)
- Code deployment/publishing (Infra agent stops at verified code on branch)
- Non-Python SDK languages for custom tools (v1: Python only)

### Tool Layer (02-vsc-tool-layer.md)
- Binary file editing (reading is fine; writing binary requires a separate tool)
- Remote filesystem operations (SMB, NFS, SFTP)
- Interactive shell (PTY/tty) — `run_shell` is non-interactive
- Git operations requiring authentication (SSH keys, tokens) — handled externally
- Package installation that requires network outside of pip/npm/go/cargo

### Memory Layer (03-vsc-memory-layer.md)
- Semantic search over code (Phase 3 RAG — Azure AI Search)
- Long-term company memory across projects (Phase 3+)
- Agent-to-agent memory transfer (handled by handoff docs)

### Agents (04-vsc-agents.md)
- Agents modifying their own system instructions at runtime (v1)
- Agents creating new agents (v1)
- Agents operating outside their defined role

### Workflows (05-vsc-workflows.md)
- Dynamic workflow creation (agents cannot create new workflows at runtime)
- Workflow versioning (v1: workflows are versioned with the codebase)
- Multi-host workflows (A2A-based remote workflows are Phase 3+)

### Human-in-the-Loop (06-vsc-human-in-loop.md)
- Slack/Teams/mobile notifications (v1: dashboard notifications only)
- Voice control (v1: text only)
- Delegation to other humans (v1: single operator)

### Testing (07-vsc-testing.md)
- Performance/load testing (Phase 3+)
- Security penetration testing (separate security review)
- Visual regression testing (not applicable — CLI tool)

### Phase 1 Out of Scope
- Coordinator agent (Phase 2)
- Tester agent (Phase 2)
- Parallel workflows (Phase 3)
- ConcurrentBuilder (Phase 3)
- GroupChat (Phase 2 for architecture discussions)
- MagenticBuilder (Phase 2)
- A2A protocol (Phase 3)
- Redis/Mem0 memory (Phase 3)
- Multi-project support (Phase 3)

---

## Acceptance Criteria

### Architecture (01-vsc-architecture.md)
- AC1: Architecture document is implemented as the authoritative reference for all subsequent work
- AC2: All agents communicate exclusively through workflow handoffs and chat messages — no shared in-memory state between agents
- AC3: No agent accesses filesystem outside the tool layer
- AC4: Workspace directory structure is created and maintained correctly by the setup phase
- AC5: Checkpoints are saved at every defined boundary and can be restored without data loss
- AC6: The observability layer captures all agent actions with structured JSON logs
- AC7: The architecture supports all four phases of the roadmap without structural changes

### Tool Layer (02-vsc-tool-layer.md)
- AC1: No agent code directly imports `os`, `subprocess`, `pathlib`, or `open` — all filesystem access goes through the tool layer
- AC2: Every filesystem tool rejects paths outside `WORKSPACE_DIR` with `OutsideWorkspaceError`
- AC3: Every `run_shell` command is validated against the allowlist; prohibited commands raise `ProhibitedCommandError`
- AC4: All git tools use the VSC agent git identity
- AC5: All tools emit structured log entries for every call
- AC6: Every tool has unit tests covering: happy path, error path, workspace boundary, and edge cases
- AC7: Destructive tools (`delete_file`, `git_push --force`, `git_merge`) require `approval_mode="always_require"`
- AC8: The tool layer can be imported and used standalone without the agent layer (for testing)

### Memory Layer (03-vsc-memory-layer.md)
- AC1: Every agent run begins with injected context from at least `ProjectContextProvider` and `PhaseHandoffProvider`
- AC2: Handoff documents are produced at every phase transition and stored in `.vsc/handoffs/`
- AC3: The receiving agent's context includes the full content of the previous phase's handoff document
- AC4: Context providers do NOT cause token budget overflow — injected context is summarized if > 8000 tokens
- AC5: Company conventions are loaded from `.vsc/company.md` if present, otherwise from `~/.vsc/company.md`
- AC6: Pipeline state machine is enforced — agents cannot start their phase until prior phase is complete
- AC7: Decision log is append-only — past decisions are never modified, only new ones added

### Agents (04-vsc-agents.md)
- AC1: Each agent has a complete, role-specific system instruction document
- AC2: Each agent uses only the tools registered to their role (Architect doesn't run tests, etc.)
- AC3: Each agent produces a handoff document at phase completion
- AC4: Agents cannot advance the pipeline without Coordinator orchestration
- AC5: Agent verdicts (APPROVED/CHANGES_REQUESTED/REJECTED) are enforced by Coordinator
- AC6: All agents log their actions to the observability layer
- AC7: Agent prompts are stored as versioned files in `.vsc/prompts/` for auditability

### Workflows (05-vsc-workflows.md)
- AC1: MVP pipeline (SequentialBuilder) executes SPEC → CODE → REVIEW → TEST in order
- AC2: HandoffBuilder correctly routes from coordinator to specific specialist
- AC3: MagenticBuilder plan review pauses at `request_info()` for human approval
- AC4: ConcurrentBuilder fans out to all participants simultaneously and aggregates results
- AC5: GroupChat correctly alternates speakers via `select_speakers_func`
- AC6: Checkpoints are saved at each superstep boundary and can be restored
- AC7: Workflow events (RequestInfoEvent, WorkflowFailedEvent, etc.) are handled correctly at each step

### Human-in-the-Loop (06-vsc-human-in-loop.md)
- AC1: Every Gate type (1-5) is implemented and pauses the workflow via `RequestInfoEvent`
- AC2: Operator can send direct commands (STOP, PAUSE, RESUME, STATUS, ABORT) at any time
- AC3: Escalation triggers fire automatically when thresholds are reached
- AC4: Workflow pauses and awaits human response before proceeding past any gate
- AC5: Approval responses are logged with timestamp, responder, and decision
- AC6: If no response in 24 hours, the system auto-reminds and auto-aborts after 48 hours
- AC7: Rollback to checkpoint preserves full workflow state and pauses for operator instruction
- AC8: Approval fatigue reduction rules can be configured and are respected by the Coordinator

### Testing (07-vsc-testing.md)
- AC1: Every tool has unit tests covering: happy path, error path, workspace boundary, concurrent access
- AC2: Every agent prompt has tests verifying required behaviors (read spec before coding, write handoff docs, etc.)
- AC3: Every handoff transition has integration tests verifying correct data flow
- AC4: Golden file tests verify all structured outputs (SPEC.md, review reports, handoff docs) match expected format
- AC5: E2E tests cover the full pipeline from feature request to code on disk
- AC6: Failure injection tests cover: timeout, git conflict, broken build, human rejection
- AC7: Test coverage is ≥90% line coverage across the entire codebase
- AC8: All tests run in < 5 minutes on a standard laptop
- AC9: Tests are fully deterministic — no flaky tests

### MVP Protocol (08-vsc-mvp-protocol.md)
- AC1: All 114 tasks are completed and verified
- AC2: Full test suite passes with ≥90% line coverage
- AC3: A real feature request completes the full pipeline from spec to committed code
- AC4: All approval gates pause the workflow and await human input
- AC5: Checkpoint restore works from any saved checkpoint
- AC6: No raw `os`/`subprocess`/`open` calls exist outside the tool layer
- AC7: All structured outputs (SPEC.md, review reports, handoff docs) conform to their defined formats
