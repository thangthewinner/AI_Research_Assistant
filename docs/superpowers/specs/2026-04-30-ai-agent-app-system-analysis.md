# AI Agent App System Analysis

## 1. System map

At a static level, the application is a three-part local research system: a Next.js frontend, a FastAPI backend, and a project-scoped filesystem/database workspace under `workspaces/`. The frontend shell in `frontend/src/app/page.tsx` owns the three-pane layout, keeps the selected project and reader/workspace state, and wires chat activity to workspace refresh. The center pane is the chat surface, while the right side is split between a reader-style preview panel and a file tree.

The main user interaction surface is the chat stack in `frontend/src/components/chat/ChatPanel.tsx` and `frontend/src/components/chat/ChatComposer.tsx`. `ChatComposer.tsx` handles free-text entry, `@agent` mentions, and staged file attachments. `ChatPanel.tsx` owns message history, optimistic user/assistant message state, streaming lifecycle, log forwarding, and the handoff from chat events to project selection and workspace refresh.

The frontend/backend transport boundary sits in `frontend/src/lib/api.ts`. That file centralizes standard REST fetches for projects, settings, and workspace files, and it also contains a manual parser for the streaming `/api/chat` response. The frontend does not use `EventSource`; instead it performs a `fetch()` POST with `FormData`, reads the response body as a stream, and parses `event:` and `data:` lines itself. This makes the POST stream the main runtime boundary between the chat UI and agent execution.

On the backend, `app/api/main.py` mounts routers under `/api`, and two routers matter most for the main user journey: `app/api/routers/chat.py` and `app/api/routers/workspace.py`. `chat.py` is the runtime ingress for chat execution. It parses JSON or multipart form input, creates a project when needed, persists the user message, stores uploaded attachments into the project workspace, rehydrates prior chat history, and then forwards streamed events from the orchestrator. `workspace.py` exposes the file tree, file reads, binary content delivery, upload, and delete operations used by the workspace panel and file preview flow.

The orchestrator in `app/agents/orchestrator.py` is the central runtime coordinator. It defines the valid agent/mode names, normalizes UI-facing names like `@deep-survey` into backend names like `deep_survey`, loads project/workspace/hardware/lesson context, dispatches the selected agent function, manages retries, records run status in the database, and emits structured progress/result events back to the API layer. It is the narrowest point in the system: almost every execution path runs through it.

Actual agent implementations live in `app/agents/`. The registry in `app/agents/registry.py` is a name-to-callable map, and `app/agents/__init__.py` imports agent modules for registration side effects. That means the set of available agents is assembled partly by explicit name sets in `orchestrator.py` and partly by import-time registration. The repo therefore mixes a declarative allowlist (`RESEARCH_AGENT_NAMES`, `MODE_HANDLER_NAMES`) with a dynamic runtime registry.

Shared LLM/runtime behavior is concentrated in `app/agents/_helpers.py`. This module wraps LiteLLM calls, applies retry policy, estimates token cost, appends token usage into agent state, injects language instructions based on detected input language, queries paper memory, and prunes oversized context blobs. Individual agents call into this helper layer rather than talking directly to model SDKs.

Project state persists in two places. Structured state lives in SQLite through `app/core/database.py`, which defines tables for `projects`, `messages`, `agent_runs`, `file_index`, `settings`, `hitl_gates`, `kg_entities`, and `kg_relations`. Artifact state lives on disk through `app/core/workspace.py`, which creates a standard per-project directory layout including `user_data/`, `deliverables/`, `figures/`, `writing_space/`, `search_results/`, `.chromadb/`, and `.checkpoints/`. The workspace layer also exposes `resolve_safe_path(...)`, which is the main path traversal guard reused by the workspace router.

Memory sits beside, not inside, the main chat path. `orchestrator.py` loads prior lessons through `LessonStore`, while `_helpers.py` can query paper memory and prune accumulated context. The schema in `database.py` also includes knowledge-graph tables, so the system has both filesystem-based artifact memory and structured memory surfaces, even though the main chat request path is primarily driven by project messages, workspace files, and prior lessons.

Viewed as a whole, the architecture is not a generic chat app with a single model call. It is a local orchestration system where chat is the trigger, the orchestrator is the runtime core, and the workspace is the durable output surface.

## 2. Operational lifecycle

### Stage 1: User composes a message and optional attachments

The lifecycle begins in `frontend/src/components/chat/ChatComposer.tsx`. The editor is a `contentEditable` surface rather than a plain `<textarea>`, which allows inline non-editable agent mention tokens. The composer extracts plain text from the DOM, tracks selected `@agent` tokens via `data-agent` attributes, and stages up to five attachments with file type and size checks before submission.

**Codebase lens:** Composition logic lives in `ChatComposer.tsx`, while attachment display lives in `PendingAttachmentList` and sent-message attachment rendering lives in `MessageAttachments`.

**Agent logic lens:** Agent selection is encoded in the message itself through mention tokens. The composer does not resolve agents semantically; it simply serializes the chosen mention into `agentKey` for the backend.

**UX lens:** The user sees a chat-style input with mention insertion and upload controls. Attachments are visible before send, but there is no separate preflight step: the upload is conceptually part of the chat send action. Unsupported or oversize files are skipped during staging rather than surfaced as a separate error state.

**System behavior lens:** At this point nothing has hit the backend yet. State is entirely local React state: draft text, active agent token list, and pending `File[]` objects.

### Stage 2: Frontend submits chat and starts optimistic streaming state

When the user sends, `frontend/src/components/chat/ChatPanel.tsx` immediately appends a user message to local state and then calls `doSend(...)`, which aborts any previous stream, clears the log panel via `onClearLogs`, sets `streaming=true`, and inserts an empty assistant message placeholder before any backend result arrives. The actual network call is `streamChat(...)` in `frontend/src/lib/api.ts`, which always posts `FormData` to `/api/chat`.

`streamChat(...)` appends `agent_key`, `message`, `project_uuid` if present, and each attachment into the form body. It then reads the raw response stream with `response.body.getReader()`, decodes bytes into text, and manually extracts `event:` plus one `data:` line per event.

**Codebase lens:** Optimistic chat state lives in `ChatPanel.tsx:78-149`, while transport framing lives in `frontend/src/lib/api.ts:149-219`.

**Agent logic lens:** The frontend treats the backend as an event source that can emit project-creation events, logs, and final results. It does not reason about agent internals; it only understands transport event types. Starting a new send also aborts any earlier in-flight run from the same panel.

**UX lens:** The user sees their own message instantly, a blank assistant bubble filled with `…`, and a separate “Agent is thinking…” status row. This means visible progress begins before the backend has done meaningful work.

**System behavior lens:** The frontend creates local state divergence from persistent state on purpose: the user message is rendered optimistically before the backend confirms persistence, and the assistant placeholder exists before any result text has been produced.

### Stage 3: Backend parses the request, creates project state, and validates inputs

`app/api/routers/chat.py` accepts both JSON and multipart requests, but the current chat path from the frontend is multipart whenever it sends through `streamChat(...)`. `_parse_chat_request(...)` builds a `ChatPayload` and extracts upload objects from `form.getlist("attachments")`. If no `project_uuid` is present, `chat_stream(...)` creates a new project using `create_project(...)`, deriving a project name from the first few words of the message.

Before execution, `_validate_chat_inputs(...)` enforces the “message or attachment required” rule and the five-attachment limit.

**Codebase lens:** Parsing and validation are in `chat.py:143-187`; project creation happens in `chat_stream(...)` through `create_project(...)` from `app.ui.state_helpers`.

**Agent logic lens:** There is no agent execution yet, but the system is already converting a generic chat send into a project-scoped run. Project identity is a first-class runtime requirement, not an optional wrapper.

**UX lens:** If the user is starting a new session, they do not create the session explicitly. The system silently upgrades the message into a new project and later announces it through a streamed `project` event.

**System behavior lens:** A new durable project row may be created before any agent work begins. This is one of the first hidden state transitions: a seemingly simple chat message becomes persistent project state.

### Stage 4: Attachments are normalized and written into the workspace

If the request is multipart, `_prepare_attachments(...)` validates file extensions and size, generates a unique path under `user_data/`, and returns both metadata and buffered file content. `chat_stream(...)` persists the user message first, including attachment metadata, then writes the prepared files to disk under the project workspace. On failure it unlinks any written files from this batch.

**Codebase lens:** Attachment validation and path generation are in `chat.py:92-140`; actual workspace writes happen in `chat_stream(...)` at `189-197`.

**Agent logic lens:** Attachments are treated as workspace resources available to later agent steps, not as transient request blobs passed only in-memory to the model layer.

**UX lens:** The user experiences upload as part of sending a message. After the message is stored, the same attachments can later surface as clickable artifacts in the chat history or workspace view.

**System behavior lens:** Two persistent writes happen here: the `messages` row stores attachment metadata, and the filesystem stores the actual bytes under `workspaces/<project_uuid>/user_data/...`. The workspace becomes part of the conversation context boundary.

### Stage 5: Chat history is reloaded and passed to the orchestrator

After persistence, `_load_chat_history(...)` fetches prior messages for the project ordered by creation time and deserializes stored attachment metadata. `chat_stream(...)` passes this history into `run_agent(...)` as `extra_context={"chat_history": chat_history}`.

**Codebase lens:** History loading is in `chat.py:63-77` and is connected to orchestrator invocation at `210-213`.

**Agent logic lens:** Conversation continuity is implemented as explicit extra context injection, not as an implicit memory substrate hidden behind the model provider.

**UX lens:** The user only sees prior messages as normal history, but internally that same history is also promoted into the next execution context.

**System behavior lens:** The request boundary expands from one message to the entire persisted conversation. Each run therefore depends not only on the newly submitted input but on rehydrated project history.

### Stage 6: Orchestrator creates a run record and normalizes intent

`run_agent(...)` in `app/agents/orchestrator.py` starts by validating `mode`, generating a new `agent_runs.uuid`, inserting a running row into `agent_runs`, and marking the project status as `running`. It then builds an `AgentState` bundle carrying the project UUID, raw input, agent name, context variables, retry count, token log, and mode.

The first formal step is `parse_intent(...)`, which strips `@`, converts hyphens to underscores, and checks membership against `AGENT_NAMES`. The orchestrator then emits `step_start`, `step_complete`, and `log` events as JSON chunks while also writing structured log events through `log_event(...)`.

**Codebase lens:** Run bootstrap is in `orchestrator.py:202-257`; intent normalization is in `parse_intent(...)` at `52-58`.

**Agent logic lens:** This is the first distinctly agentic routing step. The UI-facing name and the backend execution identity are not the same string; the orchestrator mediates between them and enforces the allowed execution vocabulary. It also branches execution by `mode`, with `ask` and `plan` routed to dedicated handlers and `execute` routed through named research agents.

**UX lens:** The user sees generic progress such as “Starting @agent” and named steps like `parse_intent`, but they do not see the run record creation, project status update, or the internal agent name normalization.

**System behavior lens:** A persistent run row is created before the agent function executes. The database now tracks an execution lifecycle separate from the message lifecycle.

### Stage 7: Orchestrator loads execution context

The second orchestrator phase is `load_context(...)`. It resolves the workspace root from settings or incoming context, ensures the project workspace exists via `create_workspace(...)`, fetches hardware info, reads the project topic from the `projects` table, runs language detection on the input when available, loads relevant prior lessons from `LessonStore`, formats them, and merges all of that into `context_variables`.

**Codebase lens:** Context loading is `orchestrator.py:60-97`; workspace provisioning is in `app/core/workspace.py`; settings and DB access come from `app/core/config.py` and `app/core/database.py`.

**Agent logic lens:** The orchestrator does not dispatch a bare prompt. It assembles a richer state object containing environment data, project metadata, language hints, and prior lessons. The agent receives a prepared operating context rather than only the user’s text.

**UX lens:** The user sees a generic progress step but not the specific context surfaces being injected. Hardware summaries, lesson retrieval, and language detection are invisible runtime augmentations.

**System behavior lens:** The workspace may be created lazily here if it does not already exist. Context state is mutated in-memory by enriching `context_variables`, but those additions are not directly surfaced in the main UI.

### Stage 8: Orchestrator dispatches the selected agent and shared helper layer mediates model calls

`dispatch_agent(...)` resolves the callable from `app/agents/registry.py` and awaits it. The registry itself is populated through import-time side effects in `app/agents/__init__.py`, which imports agent modules such as `ask_agent`, `plan_agent`, `deep_survey`, `method_design`, and others so that their `registry.register(...)` calls execute at package load.

Once inside an agent, shared behavior such as LLM retries, token accounting, language-aware system prompting, memory lookups, and context pruning are handled by `app/agents/_helpers.py`. `llm_call(...)` wraps `litellm.acompletion(...)`, appends token usage into the mutable `AgentState`, and injects a “Respond in the user’s language” instruction when language detection has produced a non-English result.

**Codebase lens:** Dispatch is in `orchestrator.py:100-105`; registration is in `registry.py` and `__init__.py`; model/runtime support is in `_helpers.py`.

**Agent logic lens:** The runtime uses a hub-and-spoke model: orchestrator chooses the agent, then helper utilities normalize LLM execution behavior across agent modules. This keeps provider behavior centralized while leaving prompt assembly and domain logic distributed.

**UX lens:** The user experiences this as one continuous run. They do not see the distinction between orchestrator routing, agent code, and helper-mediated model calls.

**System behavior lens:** Token usage accumulates into state during agent execution, and model retries are handled below the orchestrator level. Some execution behavior is therefore uniform across agents even though the agents themselves remain separate modules.

### Stage 9: Results, costs, retries, and HITL state are resolved

After dispatch, `check_result(...)` examines `state["result"]` and routes either to `save_run`, `increment_retry`, or `save_error`. Successful and partial runs update the `agent_runs` row with result type, output files, and `finished_at`, then reset the project status to `idle`. Failed runs update `error_message` and also reset project status. `check_hitl_gate(...)` can create a HITL gate through `HITLGateManager` when the selected agent requires approval and settings enable gates.

The orchestrator also aggregates token usage by model through `_aggregate_by_model(...)`, and `chat.py` forwards `cost` events alongside step and log events.

**Codebase lens:** Result routing is in `orchestrator.py:107-163`; HITL gate creation is `166-184`; DB persistence is in `save_run(...)` and `save_error(...)`.

**Agent logic lens:** The run model is not simply success/failure. It includes partial completion, bounded retries, and optional approval gating. This adds workflow semantics beyond one-shot prompting. The gate path is post-success only: the orchestrator creates approval gates only after a successful run save for gated agents.

**UX lens:** The user may see logs, step completion, costs, and final assistant text, but gate creation and retry bookkeeping are mostly hidden unless higher-level UI surfaces expose them elsewhere.

**System behavior lens:** The run row becomes the durable record of execution outcome, while project status flips back to `idle` after the run settles. HITL state, when enabled, persists in a separate `hitl_gates` table.

### Stage 10: Backend streams events and persists assistant output

Back in `app/api/routers/chat.py`, the event generator iterates over raw JSON chunks from `run_agent(...)`. Events with types in `_FORWARD_EVENTS` are passed through directly. When a `result` event arrives, `chat.py` forwards it and, if `parsed["text"]` is non-empty, persists that text as an assistant message. If an exception escapes the generator, the API emits a final `result` event containing an error string.

**Codebase lens:** Stream forwarding is in `chat.py:201-233`.

**Agent logic lens:** The API layer acts as a transport adapter. It does not interpret agent semantics deeply; it mainly converts orchestrator outputs into frontend-consumable event types and stores final assistant text into chat history.

**UX lens:** The user sees streamed logs and an incrementally growing assistant response. The persistence of assistant messages happens behind the scenes and is not separately acknowledged.

**System behavior lens:** Chat history is extended only when result text is available. The backend therefore couples chat persistence to the presence of `result.text`, not merely to run completion.

### Stage 11: Frontend merges streamed events into visible chat, logs, and workspace state

`ChatPanel.tsx` consumes the event stream in a `for await` loop. `project` events update the active project and trigger the sidebar refresh. `log` events append text to the log panel via `onLog`. `result` events append text into the optimistic assistant bubble. After the stream completes successfully, `handleSend(...)` clears pending attachments and calls `onMessageSent()`, which in `frontend/src/app/page.tsx` increments `projectRefresh`.

That refresh value drives `loadWorkspaceFiles(activeProject)` in a `useEffect`, so file tree updates are not driven by explicit artifact-created events. Instead they are triggered by a coarse “message sent / run completed” refresh signal.

**Codebase lens:** Stream consumption is in `ChatPanel.tsx:90-123`; project/file refresh wiring is in `page.tsx:48-57` and `96-106`.

**Agent logic lens:** The frontend treats agent execution as complete enough to refresh the workspace once the send flow ends, rather than waiting for per-artifact notifications.

**UX lens:** The user sees new logs and assistant text progressively, then sees the workspace file tree update afterward. The refresh feels tied to the conversation, not to explicit artifact publication.

**System behavior lens:** Workspace visibility is derived indirectly from project refresh state. This creates loose coupling: the backend writes files directly to disk, while the frontend later re-reads the full file list on refresh.

### Stage 12: File preview resolves the visible artifact surface

Once files are listed, opening a file routes through `frontend/src/components/workspace/api.ts`, which maps paths to preview kinds and fetches file content from `app/api/routers/workspace.py`. Text and notebook previews inline content; PDFs and images resolve to asset URLs; unsupported formats fall back to metadata-only preview behavior. `page.tsx` keeps the active reader tab and triggers `loadPreviewableFile(...)` whenever the active file path changes.

**Codebase lens:** Preview mapping is in `frontend/src/components/workspace/api.ts`; backend file serving is in `workspace.py`; reader state lives in `page.tsx` and `useWorkspaceState`.

**Agent logic lens:** Agent outputs become first-class UI objects only after they have been materialized as workspace files. The workspace is therefore the publication surface for multi-artifact agent work.

**UX lens:** The user can move from conversation to artifacts without leaving the session. A generated PDF, notebook, or text file feels like part of the same run, even though it is served through a separate file API.

**System behavior lens:** The artifact lifecycle is “write to workspace first, preview through workspace API later.” The chat stream does not itself carry artifact payloads; it carries enough information for the UI to refresh and then discover them.

## 3. Cross-cutting observations from the four lenses

Across the lifecycle, the codebase is organized around a clear split between trigger surface, orchestration core, and artifact surface. The chat UI triggers work, the orchestrator structures execution, and the workspace makes results durable. This division matters more than the folder layout because it explains how one user action fans out into database state, filesystem artifacts, and streamed UI updates.

From the agent-logic perspective, the system is agentic because it does more than submit a prompt and return a string. It normalizes execution intent, loads project/workspace/hardware/lesson context, dispatches named agent functions, records run metadata, supports partial/failure/retry outcomes, and can create approval gates. The model call is only one step inside a broader runtime contract.

From the UX perspective, the visible experience is intentionally smoother than the internal system boundary. The user experiences a single flowing interaction, but under the hood the system is creating projects, writing attachments to disk, recording runs, loading prior lessons, and later rediscovering artifacts through workspace refresh. Much of the app’s complexity is hidden behind optimistic UI and coarse progress messages.

From the system-behavior perspective, the durable sources of truth are split: messages and runs in SQLite, artifacts on disk, some long-term context in lesson/memory stores, and transient execution context inside `AgentState`. Understanding the app requires tracking all four, because no single store contains the full story of a run.

## 4. Reference comparison layer

### AI-Scientist: stage decomposition and iterative refinement

`docs/references/AI-Scientist/ai_scientist/generate_ideas.py` shows a strongly staged pattern: idea generation is explicit, iterative, and reflection-driven, with repeated rounds that refine a structured JSON artifact before it is accepted. Other files in that reference family split experiment execution, review, and writeup into separate phases.

The current app shares the idea of named research stages through separate agents such as `deep_survey`, `idea_spark`, `method_design`, `auto_experiment`, `data_analysis`, `reproduce_paper`, and `paper_writing` in `app/agents/orchestrator.py`. The similarity is the stage-oriented mental model: the system treats research work as decomposable into named units. The difference is that the current app’s primary runtime spine is still a single orchestrator entrypoint plus one selected agent per run, whereas AI-Scientist externalizes more of the staged workflow as explicit, discrete loops and artifacts.

This reveals that the current system is stage-aware but not deeply workflow-exploded. Its agentic structure recognizes different research roles, yet the main execution framing still centers on “select an agent and run it” rather than a more autonomous multi-phase loop.

### GPT Researcher: context compression and retrieval as explicit subsystems

`docs/references/gpt-researcher/gpt_researcher/context/compression.py` makes context compression a first-class subsystem. It chunk-splits documents, filters them by embedding similarity, and exposes compressed context retrieval paths rather than treating prompt context as an unstructured blob. In that reference family, retrievers, vector stores, and prompt formatting are distinct layers.

The current app has a lighter analogue in `app/agents/_helpers.py`: `query_paper_memory(...)` can fetch paper memory, and `prune_context(...)` explicitly trims large text/list fields according to configured limits. The current design therefore acknowledges that context must be curated, but it does so through helper utilities embedded in the agent runtime rather than through a dedicated retrieval/compression architecture at the same level of prominence.

This comparison shows that the current system has context-management behavior, but it is more implicit and helper-oriented. GPT Researcher treats context assembly as a visible subsystem; this app treats it as a supporting runtime function inside the orchestrator/helper stack.

### RD-Agent: workflow loops, session traces, and resumable execution structure

`docs/references/RD-Agent/rdagent/utils/workflow/loop.py` models execution as an explicit loop framework with named steps, loop indices, trace records, progress bars, semaphores, and resumable session state. Workflow control is not incidental; it is an object of the design. Related RD-Agent files in tracking and UI layers make traces and workflow state inspectable.

The current app contains a narrower version of this idea. `app/agents/orchestrator.py` emits named steps such as `parse_intent` and `load_context`, tracks retries, and stores run rows in `agent_runs`, but the control model is still basically linear per run. There is visible progress signaling and durable run metadata, yet not a comparably rich loop/session abstraction in the main request path.

This reveals that the current system already thinks in workflow terms, but its workflow model is compact: linear stages plus retries, rather than a general-purpose resumable loop engine. The app exposes enough structure to make runs legible, but not the same degree of formalized workflow machinery as RD-Agent.

### DeepResearchAgent / Autogenesis: resource orientation, lifecycle, and versioned components

The `docs/references/DeepResearchAgent/README.md` content in this repo points to Autogenesis, which emphasizes lifecycle/context management, resource-oriented design, explicit state, tracing, and versioning of agents, tools, prompts, memory, and environments. The important pattern is not a single algorithm; it is the idea that runtime components are explicit resources with their own lifecycle and inspectable state.

The current app approaches this from a simpler angle. Projects, messages, runs, workspace files, gates, and KG entities are explicit resources in the database/filesystem, and they do have recognizable lifecycles. A project moves between `idle` and `running`, a run moves through `running/completed/partial/failed`, files appear in structured workspace directories, and attachments become named workspace resources under `user_data/`.

This comparison makes visible that the app is more resource-oriented than its chat UI first suggests. It may feel like a conversational app, but structurally it is already organized around durable resources: project, run, message, file, gate, and artifact.

## 5. What the system is, operationally

Operationally, this repository implements a local agent runtime wrapped in a chat product surface. The chat UI is the entry trigger, but the real system boundary is broader: every message can create or advance a project, extend persistent conversation history, materialize files into a workspace, launch a tracked agent run, stream progress, and republish new artifacts back into the UI.

The core logic is therefore not “LLM chat.” It is “project-scoped research execution with conversational triggering.” The frontend, backend, orchestrator, and workspace are all shaped around that assumption.

That is also why the app makes more sense when read as a lifecycle than as a pile of files. The key question is not only where code lives, but how state crosses boundaries: from editor draft to POST body, from POST body to project message, from message to `AgentState`, from `AgentState` to model/tool/artifact work, and from artifacts back to file previews. Once that path is visible, the system’s agentic design becomes legible without needing to start from recommendations.
