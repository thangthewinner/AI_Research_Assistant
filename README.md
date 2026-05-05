# AI Research Assistant

AI Research Assistant is a local-first research workspace for chatting with specialized agents, analyzing uploaded datasets, and inspecting generated research artifacts. It combines a FastAPI backend, routed agent workflows, runtime event logging, and a Next.js workspace UI.

## What it does

- Routes chat requests to specialized research and analysis agents.
- Analyzes CSV/XLSX datasets and produces summaries, reports, notebooks, scripts, and structured artifacts.
- Keeps project workspaces with uploaded files, generated files, assistant messages, and runtime logs.
- Streams runtime progress so users can inspect agent steps while a request is running.
- Provides a browser UI for chat, file browsing, artifact preview, and execution logs.

## Architecture

```text
frontend/                 Next.js app for chat, workspace files, and runtime logs
app/api/                  FastAPI routes for chat, projects, workspace files, and events
app/agents/               Routed agent implementations and runtime orchestration
app/core/                 Workspace storage, runtime history, and tracing helpers
tests/                    Backend and API regression tests
workspaces/               Local runtime workspace storage (generated, ignored)
```

The backend persists local workspace state in SQLite under `workspaces/`. Generated workspace data is intentionally ignored by git.

## Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) for Python dependency management
- Node.js 20+
- npm
- At least one LLM provider API key supported by LiteLLM

## Quickstart

Clone the repository and install dependencies:

```bash
make install
```

Create local environment config:

```bash
cp .env.example .env
```

Edit `.env` and set provider/model values, for example:

```dotenv
LLM_MODEL_HEAVY=openai/gpt-4o
LLM_MODEL_FAST=openai/gpt-4o-mini
OPENAI_API_KEY=sk-your-key
WORKSPACE_ROOT=./workspaces
```

Start the backend:

```bash
make dev-backend
```

Start the frontend in another terminal:

```bash
make dev-frontend
```

Open the frontend at the URL printed by Next.js, usually `http://localhost:3000`.

## Common commands

```bash
make install          # Install backend and frontend dependencies
make dev-backend      # Start FastAPI backend on port 8000
make dev-frontend     # Start Next.js frontend
make test             # Run backend pytest and frontend Vitest suites
make test-backend     # Run backend/API tests only
make test-frontend    # Run frontend unit tests only
make e2e              # Run Playwright end-to-end tests
make lint             # Run frontend lint checks
make clean            # Remove generated workspace/test artifacts
```

## Testing

Run the full unit/regression suite:

```bash
make test
```

Run backend tests only:

```bash
make test-backend
```

Run frontend unit tests only:

```bash
make test-frontend
```

Run Playwright E2E tests:

```bash
make e2e
```

Playwright may require browser installation on a fresh machine:

```bash
npx --prefix frontend playwright install
```

## Configuration

Configuration is loaded from environment variables. Start from `.env.example` and keep secrets in local `.env` only.

Important settings:

- `LLM_MODEL_HEAVY`: model for higher-reasoning agent tasks.
- `LLM_MODEL_FAST`: model for faster/lower-cost tasks.
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or another provider key supported by LiteLLM.
- `WORKSPACE_ROOT`: local directory for generated project workspaces.
- `CODE_EXEC_TIMEOUT`: timeout for analysis code execution.
- `LOG_LEVEL`: backend logging verbosity.

## Repository hygiene

Generated runtime state belongs under `workspaces/` and is ignored by git. Do not commit local databases, provider keys, test output, or generated artifact directories.

Internal planning material is not part of the public documentation surface. Public contributors should use this README, `CONTRIBUTING.md`, and `SECURITY.md` as entry points.

## Project status

This project is under active development. Public APIs, agent behavior, and generated artifact formats may change while the runtime and UI mature.

## Contributing

See `CONTRIBUTING.md` for setup, testing, and pull request guidance.

## Security

See `SECURITY.md` for supported versions and vulnerability reporting guidance.

## License

MIT. See `LICENSE`.
