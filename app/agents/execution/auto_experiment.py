from __future__ import annotations

import ast
import json
import os
import re

from app.agents.common._helpers import llm_call, prune_context, strip_code_fences, workspace_root
from app.agents.common.base import case_not_resolved, case_partial, case_resolved
from app.agents.common.contracts import AgentResult
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_steps(raw: str) -> list[dict]:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group()).get("steps", [])
        except json.JSONDecodeError:
            pass
    return [{"name": "run_experiment", "description": raw[:300], "estimated_minutes": 30}]


def _has_error(output: str) -> bool:
    return any(
        kw in output
        for kw in ("Traceback (most recent call last)", "\nError:", "[TIMEOUT", "SyntaxError:")
    )


def _format_fix_history(attempts: list[dict]) -> str:
    if not attempts:
        return ""
    lines = ["Previous fix attempts:"]
    for a in attempts:
        diag = a.get("diagnosis", "")
        snippet = a.get("error_snippet", a.get("errors", "") or "")
        lines.append(f"- Attempt {a['attempt']} ({a['fix_type']}): {diag} {snippet}"[:500])
    return "\n".join(lines)


def _parse_llm_review(raw: str | None) -> tuple[bool, str]:
    """Parse LLM review response. Returns (approved, issues_text)."""
    if not raw:
        return True, ""
    first_line = raw.strip().split("\n")[0].strip().upper()
    if first_line == "APPROVED":
        return True, ""
    issues = [line.lstrip("- ").strip() for line in raw.strip().split("\n")[1:] if line.strip().startswith("-")]
    return False, "\n".join(issues)


# ---------------------------------------------------------------------------
# Pre-execution AST validation
# ---------------------------------------------------------------------------


def _pre_execution_ast_validate(code: str) -> list[str]:
    errors: list[str] = []
    try:
        ast.parse(code)
    except SyntaxError as e:
        errors.append(f"SyntaxError: {e.msg} at line {e.lineno}, column {e.offset}")
    return errors


# ---------------------------------------------------------------------------
# Sandbox
# ---------------------------------------------------------------------------


def _setup_sandbox(state: AgentState) -> AgentState:
    ws_root = workspace_root(state["workspace_path"])
    sandbox_root = os.path.join(ws_root, "sandbox", state.get("project_uuid", "default"))
    os.makedirs(sandbox_root, exist_ok=True)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "sandbox_root": sandbox_root,
        },
        "current_step": "setup_sandbox",
    }


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


def _compute_reproducibility_score(step_results: list[dict], fix_history: list[dict]) -> dict:
    total = len(step_results)
    if total == 0:
        return {"score": 0.0, "interpretation": "No steps executed", "components": {}}

    success_count = sum(1 for r in step_results if r.get("success"))

    success_component = (success_count / total) * 0.6

    runtime_fixes = len([f for f in fix_history if f.get("fix_type") in ("runtime", "validation")])
    max_fixes = total * 3
    fix_component = max(0.0, 1.0 - (runtime_fixes / max(max_fixes, 1))) * 0.1

    deterministic = all("random.seed" in r.get("output", "") or "np.random.seed" in r.get("output", "") for r in step_results if r.get("success"))
    det_component = 0.1 if deterministic else 0.0

    output_completion = sum(1 for r in step_results if r.get("success") and r.get("output")) / max(total, 1)
    output_component = min(output_completion, 1.0) * 0.2

    score = round(success_component + fix_component + det_component + output_component, 2)
    score = min(1.0, max(0.0, score))

    if score >= 0.9:
        interpretation = "Excellent — fully reproducible"
    elif score >= 0.7:
        interpretation = "Good — minor issues"
    elif score >= 0.5:
        interpretation = "Fair — significant reproducibility concerns"
    else:
        interpretation = "Poor — experiment should be re-run"

    return {
        "score": score,
        "interpretation": interpretation,
        "components": {
            "success_rate": round(success_count / total, 2),
            "output_completeness": round(output_completion, 2),
            "fix_efficiency": round(fix_component / 0.1, 2) if fix_component else 0.0,
            "determinism": 1.0 if deterministic else 0.0,
        },
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _llm_validate(code: str, step_name: str, step_desc: str, settings, state: AgentState) -> tuple[bool, str]:
    prompt = load_prompt("auto_experiment", "llm_review")
    p = format_prompt(prompt, step_name=step_name, step_description=step_desc, code=code)
    raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    approved, issues = _parse_llm_review(raw)
    return approved, issues


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _setup_env(state: AgentState) -> AgentState:
    from app.tools.execution.router import route_executor
    from app.tools.filesystem_tool import read_file

    settings = get_settings()
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    try:
        method = await read_file(pid, "user_data/method_design.md", ws_root)
    except FileNotFoundError:
        method = state["task_input"]

    ssh_config = None
    if settings.ssh_host:
        ssh_config = {
            "host": settings.ssh_host,
            "user": settings.ssh_user,
            "key_path": settings.ssh_key_path,
            "remote_workspace": settings.ssh_remote_workspace,
        }

    executor_type = route_executor(method, [], ssh_config)
    hw = state["hardware_info"]

    return {
        **state,
        "context_variables": prune_context({
            **state["context_variables"],
            "method_content": method,
            "executor_type": executor_type,
            "hardware_summary": (
                f"CPU: {hw.get('cpu')}, RAM: {hw.get('ram_gb')}GB, "
                f"GPU: {hw.get('gpu')}, docker_available: {hw.get('docker_available')}"
            ),
        }),
        "current_step": "setup_env",
    }


async def _plan_experiment(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]

    prompt = load_prompt("auto_experiment", "plan_experiment")
    p = format_prompt(
        prompt,
        method_description=cv.get("method_content", "")[:2000],
        dataset_name=cv.get("dataset_name", "to be determined by experiment"),
        hardware_info=cv.get("hardware_summary", ""),
    )
    raw = await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
    steps = _parse_steps(raw)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "experiment_steps": steps,
        },
        "current_step": "plan_experiment",
    }


async def _execute_all_steps(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    steps: list[dict] = cv.get("experiment_steps", [])
    executor_type: str = cv.get("executor_type", "uv")
    step_results: list[dict] = []
    fix_history: list[dict] = cv.get("fix_history", [])
    prior_lessons = cv.get("prior_lessons", "")

    for step in steps:
        step_name = step.get("name", "unnamed_step")
        step_desc = step.get("description", "")
        prior_outputs = "\n".join(
            f"[{r['step']}]: {r['output'][:500]}" for r in step_results[-3:]
        )
        lessons_context = f"\nLessons from prior failures:\n{prior_lessons}" if prior_lessons else ""

        # ── generate code ──────────────────────────────────────────────────
        prompt = load_prompt("auto_experiment", "generate_code")
        p = format_prompt(
            prompt,
            step_name=step_name,
            step_description=step_desc,
            prior_outputs=prior_outputs + lessons_context,
        )
        code = strip_code_fences(
                await llm_call(settings.llm_model_heavy, p["system"], p["user"], state=state)
            )

        # ── pre-execution AST validation ───────────────────────────────────
        ast_errors = _pre_execution_ast_validate(code)
        if ast_errors:
            step_results.append(
                {"step": step_name, "output": f"AST_VALIDATION_FAILED: {'; '.join(ast_errors)}", "success": False}
            )
            continue

        # ── validate → fix loop (max 3) ────────────────────────────────────
        from app.tools.validation.code_validator import validate_code

        validation_attempts: list[dict] = []
        for _attempt in range(3):
            vr = validate_code(code)
            if vr.valid:
                break
            validation_attempts.append({"attempt": _attempt + 1, "errors": vr.errors, "fix_type": "validation"})
            fix_p = load_prompt("auto_experiment", "fix_code")
            fix_context = _format_fix_history(validation_attempts)
            fp = format_prompt(fix_p, code=code, traceback="\n".join(vr.errors), fix_history=fix_context)
            code = strip_code_fences(
                    await llm_call(settings.llm_model_heavy, fp["system"], fp["user"], state=state)
                )
        else:
            step_results.append(
                {"step": step_name, "output": "VALIDATION_FAILED", "success": False}
            )
            fix_history.extend(validation_attempts)
            continue

        # ── LLM logic review (phase 2 validation) ──────────────────────────
        approved, review_issues = await _llm_validate(code, step_name, step_desc, settings, state)
        if not approved:
            validation_attempts.append({"attempt": len(validation_attempts) + 1, "errors": [review_issues], "fix_type": "llm_review"})
            fix_p = load_prompt("auto_experiment", "fix_code")
            fix_context = _format_fix_history(validation_attempts)
            fp = format_prompt(fix_p, code=code, traceback=review_issues, fix_history=fix_context)
            code = strip_code_fences(
                await llm_call(settings.llm_model_heavy, fp["system"], fp["user"], state=state)
            )
            vr = validate_code(code)
            if not vr.valid:
                step_results.append(
                    {"step": step_name, "output": f"LLM_REVIEW_FAILED: {review_issues[:500]}", "success": False}
                )
                fix_history.extend(validation_attempts)
                continue

        # ── execute ────────────────────────────────────────────────────────
        output = await _run_code(code, state, executor_type, settings)

        # ── auto-fix on runtime error (max 3) ──────────────────────────────
        runtime_fixes: list[dict] = []
        if _has_error(output):
            from app.tools.validation.diagnosis_tool import diagnose

            for _fix in range(3):
                diag = diagnose(output[-1000:])
                diag_context = (
                    f"[DIAGNOSIS category={diag.category}] "
                    f"[severity={diag.severity}] "
                    f"[root_cause={diag.root_cause}] "
                    f"[suggestion={diag.suggestion}]"
                )
                runtime_fixes.append({
                    "attempt": _fix + 1,
                    "error_snippet": output[-800:],
                    "fix_type": "runtime",
                    "diagnosis": diag_context,
                })
                fix_p = load_prompt("auto_experiment", "fix_code")
                fix_context = _format_fix_history(runtime_fixes)
                fp = format_prompt(
                    fix_p,
                    code=code,
                    traceback=diag_context + "\n\nOriginal error:\n" + output[-2000:],
                    fix_history=fix_context,
                )
                code = strip_code_fences(
                    await llm_call(settings.llm_model_heavy, fp["system"], fp["user"], state=state)
                )
                vr = validate_code(code)
                if not vr.valid:
                    continue
                output = await _run_code(code, state, executor_type, settings)
                if not _has_error(output):
                    break
                diag = diagnose(output[-1000:])
                if diag.category == "resource" and _fix >= 1:
                    step_results.append(
                        {
                            "step": step_name,
                            "output": f"RESOURCE_LIMIT_REACHED after {diag.suggestion}",
                            "success": False,
                            "diagnosis": diag_context,
                        }
                    )
                    break

        success = not _has_error(output)
        step_results.append({"step": step_name, "output": output[:3000], "success": success})
        fix_history.extend(runtime_fixes)

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "step_results": step_results,
            "fix_history": fix_history,
        },
        "current_step": "execute_all_steps",
    }


async def _run_code(code: str, state: AgentState, executor_type: str, settings) -> str:
    """Run code in appropriate executor and collect output."""
    output_chunks: list[str] = []
    try:
        if executor_type == "docker" and state["hardware_info"].get("docker_available"):
            from app.tools.execution.docker_executor import DockerExecutor

            executor = DockerExecutor(
                image=settings.docker_image,
                workspace_path=state["workspace_path"],
                gpu="all" if state["hardware_info"].get("gpu") else None,
            )
            async for chunk in executor.run(code, timeout=settings.code_exec_timeout):
                output_chunks.append(chunk)
        else:
            from app.tools.execution.uv_executor import uv_run

            async for chunk in uv_run(
                code, state["workspace_path"], timeout=settings.code_exec_timeout
            ):
                output_chunks.append(chunk)
    except Exception as exc:  # noqa: BLE001
        output_chunks.append(f"\n[EXECUTION ERROR: {exc}]\n")
    return "".join(output_chunks)


async def _write_results(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import write_file

    cv = state["context_variables"]
    step_results: list[dict] = cv.get("step_results", [])
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]

    results = {
        "experiment_steps": cv.get("experiment_steps", []),
        "step_results": step_results,
        "success_count": sum(1 for r in step_results if r.get("success")),
        "total_steps": len(step_results),
    }
    await write_file(
        pid,
        "notebook/results.json",
        json.dumps(results, indent=2, ensure_ascii=False),
        ws_root,
    )

    log_lines = ["# Experiment Log\n"]
    for r in step_results:
        icon = "✓" if r.get("success") else "✗"
        log_lines.append(f"## {icon} {r['step']}\n```\n{r['output'][:1000]}\n```\n")
    await write_file(
        pid,
        "notebook/experiment_log.md",
        "\n".join(log_lines),
        ws_root,
    )
    return {**state, "current_step": "write_results"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Auto Experiment agent — generates, validates, executes, and auto-fixes ML code."""
    try:
        state = await _setup_env(state)
        state = await _plan_experiment(state)
        state = _setup_sandbox(state)
        state = await _execute_all_steps(state)
        state = await _write_results(state)

        cv = state["context_variables"]
        step_results: list[dict] = cv.get("step_results", [])
        success_count = sum(1 for r in step_results if r.get("success"))
        total = len(step_results)
        output_files = ["notebook/results.json", "notebook/experiment_log.md"]

        fix_history: list[dict] = cv.get("fix_history", [])
        lessons = [
            {
                "attempt": f["attempt"],
                "step": f.get("step", "unknown"),
                "diagnosis": f.get("diagnosis", ""),
                "type": f.get("fix_type", ""),
            }
            for f in fix_history
        ]

        reproducibility = _compute_reproducibility_score(step_results, fix_history)

        experiment_output = {
            "experiment_steps": cv.get("experiment_steps", []),
            "step_results": step_results,
            "success_count": success_count,
            "total_steps": total,
            "reproducibility_score": reproducibility,
        }

        def _build_summary(sc: int, tot: int, status_label: str) -> str:
            steps = cv.get("experiment_steps", [])
            rows = []
            for i, r in enumerate(step_results):
                name = steps[i].get("name", f"step_{i}") if i < len(steps) else f"step_{i}"
                icon = "✅" if r.get("success") else "❌"
                rows.append(f"| {name} | {icon} |")
            repro = reproducibility.get("score", "N/A")
            step_table = "\n".join(["| Step | Status |", "|------|--------|"] + rows)
            outputs = []
            for i, r in enumerate(step_results[:2]):
                if r.get("success") and r.get("output"):
                    outputs.append(f"**{steps[i].get('name', f'step_{i}')} output:**\n{r['output'][:300]}")
            output_text = "\n\n".join(outputs)
            lines = [
                f"# Experiment Results\n\n",
                f"**Status:** {status_label} ({sc}/{tot} steps)\n\n",
                f"## Step Results\n{step_table}\n\n",
                f"**Reproducibility Score:** {repro}\n\n",
            ]
            if output_text:
                lines.append(f"## Step Outputs\n{output_text}")
            summary = "".join(lines)
            if len(summary) > 3000:
                summary = summary[:3000]
            return summary

        if total == 0:
            return {
                **state,
                "result": AgentResult(
                    agent_name="auto_experiment",
                    status="failed",
                    output={"summary": "No experiment steps were planned or executed."},
                    error="No experiment steps were planned or executed.",
                ).model_dump(),
            }
        if success_count == total:
            return {
                **state,
                "result": AgentResult(
                    agent_name="auto_experiment",
                    status="success",
                    output={
                        "summary": _build_summary(success_count, total, "Success"),
                        **experiment_output,
                    },
                    files=output_files,
                    error=None,
                    lessons=lessons,
                ).model_dump(),
            }
        if success_count > 0:
            return {
                **state,
                "result": AgentResult(
                    agent_name="auto_experiment",
                    status="partial",
                    output={
                        "summary": _build_summary(success_count, total, "Partial"),
                        **experiment_output,
                    },
                    files=output_files,
                    error=f"{total - success_count} steps failed after 3 retries.",
                    lessons=lessons,
                ).model_dump(),
            }
        return {
            **state,
            "result": AgentResult(
                agent_name="auto_experiment",
                status="failed",
                output={
                    "summary": _build_summary(success_count, total, "Failed"),
                    **experiment_output,
                },
                error=f"All {total} experiment steps failed after retries.",
                lessons=lessons,
            ).model_dump(),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            **state,
            "result": AgentResult(
                agent_name="auto_experiment",
                status="failed",
                output={},
                error=f"Auto Experiment crashed: {exc}",
            ).model_dump(),
        }


# Register
from app.agents import registry  # noqa: E402

registry.register("auto_experiment", run)
