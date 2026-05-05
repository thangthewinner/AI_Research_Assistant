# Contributing

Thanks for your interest in AI Research Assistant.

## Development setup

Install backend and frontend dependencies:

```bash
make install
```

Create local config:

```bash
cp .env.example .env
```

Set model/provider values in `.env`, then run backend and frontend in separate terminals:

```bash
make dev-backend
make dev-frontend
```

## Before opening a pull request

Run:

```bash
make test
```

If your change touches browser behavior, also run:

```bash
make e2e
```

Run lint checks for frontend changes:

```bash
make lint
```

## Pull request guidelines

- Keep changes focused and explain user-visible behavior changes.
- Do not commit secrets, `.env`, workspace databases, uploaded datasets, or generated test artifacts.
- Add or update tests when changing runtime behavior, agent contracts, API routes, or frontend state handling.
- Prefer existing patterns over new abstractions.

## Project structure

- `app/api/`: backend API routes.
- `app/agents/`: routed agent implementations and runtime orchestration.
- `app/core/`: workspace storage, runtime history, and tracing helpers.
- `frontend/`: Next.js UI.
- `tests/`: backend, API, and agent regression tests.
- `workspaces/`: generated local runtime state; do not commit contents.
