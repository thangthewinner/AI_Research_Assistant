# AI Agent App System Analysis Design

## Objective
Build a structured analysis of this AI agent application so the reader can understand how the system actually works across code structure, agent runtime logic, user experience, and system behavior. The analysis should prioritize operational understanding over recommendations.

## Scope
The analysis covers the current repository implementation of:
- frontend shell and interaction flow
- frontend/backend transport boundary
- backend API entrypoints
- orchestrator and agent dispatch flow
- per-project workspace and artifact model
- database and memory touchpoints
- runtime streaming, persistence, and refresh behavior
- relevant comparison patterns from `docs/references`

The analysis is descriptive first. It should explain:
- what components exist
- how they connect
- what state changes occur during a run
- what the user sees versus what happens internally
- which external reference patterns illuminate the current design

The analysis should not begin by proposing redesigns, refactors, or fixes.

## Audience
A technically strong reader who wants a working mental model of the app, especially its agentic execution model, without having to reconstruct the architecture from scattered files.

## Depth Level
Operational deep dive.

This means the analysis should go beyond a static architecture map and follow a real execution path through the system. The goal is to make runtime behavior legible: how a user action becomes persisted state, agent execution, artifacts, streamed UI updates, and follow-on workspace refresh.

## Primary Structure

### Section 1 — System map
Open with a system map of the main building blocks and their boundaries. This section should establish the static structure before describing any runtime lifecycle.

It should cover:
- frontend shell
- chat interaction surface
- API layer
- orchestrator
- agent modules
- shared helper/runtime layer
- workspace/filesystem layer
- database and memory surfaces
- artifact storage

The point of this section is to answer:
- what components exist
- where responsibilities live
- how the major pieces connect

This section should avoid judgment language. It is a map, not a review.

### Section 2 — Operational lifecycle
Use one representative request lifecycle as the spine of the analysis.

Recommended lifecycle:
1. user sends chat input and optional attachments
2. frontend packages the request and starts stream handling
3. backend creates or loads project state and persists the message
4. backend stores attachments into workspace-owned locations
5. orchestrator normalizes intent and loads execution context
6. orchestrator dispatches the selected mode/agent
7. agent executes, calling shared helper/runtime layers as needed
8. results, logs, and artifacts are produced
9. backend streams incremental events and persists assistant output when available
10. frontend updates message state, logs, and workspace views
11. follow-up file preview/refresh behavior resolves the visible workspace state

This section is the backbone of the document. Each step should be concrete and tied to real modules or code paths.

### Section 3 — Four lenses at each stage
For each meaningful lifecycle stage, close the stage with four short lenses:

#### Codebase lens
Identify where the logic lives in the repository.
Examples:
- entrypoint file
- router
- orchestrator step
- helper module
- frontend state owner

#### Agent logic lens
Explain the agentic decision or execution behavior happening at that stage.
Examples:
- intent normalization
- mode selection
- context loading
- dispatch pattern
- prompt assembly
- lesson or memory injection
- artifact-writing behavior

#### UX lens
Explain what the user sees, can infer, or cannot see at that stage.
Examples:
- optimistic chat updates
- stream progress visibility
- attachment handling
- workspace refresh timing
- hidden state transitions

#### System behavior lens
Explain the concrete state transitions and side effects.
Examples:
- database writes
- filesystem writes
- streaming events
- cached or derived state
- implicit coupling between backend output and frontend refresh

The four lenses should stay short and mechanical. They are not recommendation blocks.

### Section 4 — Reference comparison layer
Only after the current system is clearly described should the analysis compare it with patterns in `docs/references`.

This section should not be a generic benchmark. It should be a pattern-comparison layer that helps explain the current system by contrast.

Reference themes to examine:
- stage decomposition
- planner/executor separation
- context compression and context management
- trace/progress visibility
- memory surfaces such as graph/vector structures
- workflow loops and checkpointing
- resource- or artifact-oriented organization

Representative reference families already identified:
- AI-Scientist
- gpt-researcher
- RD-Agent
- DeepResearchAgent

For each comparison, the goal is:
- describe the reference pattern briefly
- map it to the nearest equivalent in this repo
- explain what this reveals about the current system’s agentic design

This section can surface contrast, but should still stop short of solutioning.

## Evidence Model
The analysis should be grounded in direct repository evidence.

Primary evidence sources:
- frontend runtime files
- backend routers and orchestration files
- workspace and database modules
- agent helper/runtime modules
- agent implementations where needed
- `docs/references` exemplars for pattern comparison

When making claims, the analysis should prefer:
1. direct code path evidence
2. runtime flow evidence
3. cross-file structural evidence
4. reference-repo comparison evidence

## Required Characteristics
The finished analysis should:
- be easy to read top-down
- make the runtime path legible
- connect visible UX to invisible backend behavior
- distinguish static architecture from dynamic lifecycle
- make agentic patterns explicit instead of implied
- use references to illuminate, not distract
- avoid premature redesign proposals

## Explicit Non-Goals
The analysis should not:
- open with recommendations
- drift into implementation planning
- turn into a code review checklist
- compare references before the current system is understood
- cover every file in the repository indiscriminately
- speculate beyond what is supported by the code or selected references

## Deliverable Shape
The final deliverable should read like a guided technical walkthrough with four layers of understanding:
1. system map
2. runtime lifecycle
3. per-stage four-lens interpretation
4. reference-pattern comparison

The next artifact to produce from this design is the analysis document itself, not an implementation plan or coding task list.

A reader should finish with answers to these questions:
- How does the app work end to end?
- Where do the main responsibilities live?
- What makes it an agentic system rather than a simple request handler?
- What runtime behavior is visible to the user, and what remains implicit?
- Which recognizable agent-system patterns appear here, and which do not?

## Writing Guidance
Use direct language and concrete file/module anchors.

Prefer sentences that explain:
- component responsibility
- execution ordering
- state transitions
- user-visible consequences

Avoid:
- generic praise or criticism
- premature optimization talk
- abstract architecture jargon without tying it back to real code

## Completion Criteria
This design is successful if it enables a later analysis pass to stay disciplined:
- descriptive before prescriptive
- lifecycle-centered rather than file-dump oriented
- grounded in code evidence
- informed by reference patterns without becoming recommendation-heavy
