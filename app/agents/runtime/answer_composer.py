from __future__ import annotations


def _labels(language: str | None) -> dict[str, str]:
    if language == "vi":
        return {
            "key_findings": "Phát hiện chính:",
            "artifacts": "Tệp kết quả:",
        }
    return {
        "key_findings": "Key findings:",
        "artifacts": "Artifacts:",
    }


def compose_final_answer(run_result: dict, artifact_manifest: dict, language: str | None = None) -> str:
    labels = _labels(language)
    status = run_result.get("status", "failed")
    output = run_result.get("output", {}) or {}
    summary = output.get("summary", "") or ""
    error = run_result.get("error") or ""

    if status in {"failed", "unsupported"}:
        return error or summary

    ready_paths = [
        item["path"]
        for item in artifact_manifest.get("artifacts", [])
        if item.get("status") == "ready" and item.get("path")
    ]
    lines: list[str] = []

    if summary:
        lines.append(summary.strip())

    key_findings = output.get("key_findings") or []
    key_findings_label = labels["key_findings"]
    if key_findings and key_findings_label not in summary:
        lines.append("")
        lines.append(key_findings_label)
        lines.extend(f"- {finding}" for finding in key_findings)

    if ready_paths:
        lines.append("")
        lines.append(labels["artifacts"])
        lines.extend(f"- {path}" for path in ready_paths)

    composed = "\n".join(lines).strip()
    return composed or error
