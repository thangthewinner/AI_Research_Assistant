# SOUL.md Convention

## What is SOUL.md?

`SOUL.md` is an **agent identity document** — a markdown file co-located with agent code that defines *who the agent is* and *how it should behave* at a philosophical level.

It is **not** a prompt. It does not contain instructions for the LLM to follow verbatim. Instead, it captures the agent's:

- **Identity**: Role, persona, and core purpose
- **Capabilities**: Tools available and when to use them
- **Data flow**: Step-by-step pipeline the agent executes
- **Quality standards**: Venue tiers, verification rules, rigor expectations
- **Chat interaction model**: How to engage with the user across turns

## Why it Exists

Prompt files (YAML) have grown to conflate two separate concerns:

1. **Identity** — who the agent is, what it knows, what it should never do
2. **Instructions** — how to format a specific output for a specific step

`SOUL.md` separates identity from instructions:

| Concern | File | Format |
|---------|------|--------|
| Identity — role, tools, quality, interaction pattern | `SOUL.md` | Markdown (human + LLM readable) |
| Instructions — per-step system/user prompts | `app/prompts/<name>.yaml` | YAML (template variables) |
| State — what happened | `AgentState` / `AgentResult` | TypedDict |

## Pattern

```
app/agents/
├── SOUL.md            # Agent identity — read at init for persona context
├── <agent>.py         # Implementation — reads prompts.yaml, mutates state
├── prompts.yaml       # Step-level instructions — loaded per-node

app/prompts/
├── <agent>.yaml       # Central prompt templates (may also live in agents/)
```

## How to Use

1. **Read** `SOUL.md` at agent initialization to establish identity context
2. **Do not** inject `SOUL.md` content directly as a system message — it is a reference for the developer and for future LLM calls
3. **Keep** step-level formatting instructions in the YAML prompt files
4. **Update** `SOUL.md` when the agent gains new tools or changes its interaction model

## When to Create

Create a `SOUL.md` when an agent:

- Has a distinct professional role (librarian, researcher, engineer, editor)
- Uses multiple tools in a specific pipeline with quality gates
- Interacts with the user across multiple turns with context carry-over
- Needs to communicate its own capabilities and constraints to the user

## Anti-patterns

- **Do not** put prompt instructions in `SOUL.md` — it is not a system prompt
- **Do not** put agent implementation details in `SOUL.md` — that belongs in code
- **Do not** let `SOUL.md` drift from the actual implementation — update it when the agent changes
- **Do not** create `SOUL.md` for trivial agents — it adds overhead without value
