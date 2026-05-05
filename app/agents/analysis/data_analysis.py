from __future__ import annotations

import html
import json
import math
import os
import re

from app.agents.common._helpers import llm_call, strip_code_fences, workspace_root
from app.agents.common.contracts import AgentResult
from app.agents.runtime.contracts import ArtifactManifest, ArtifactRecord
from app.agents.common.prompts import format_prompt, load_prompt
from app.agents.runtime.state import AgentState
from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_sections(raw: str) -> list[str]:
    requested: list[str]
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            requested = json.loads(match.group()).get("sections", [])
        except json.JSONDecodeError:
            requested = []
    else:
        requested = []

    canonical: list[str] = []
    for section in requested:
        label = str(section).strip().lower()
        if any(token in label for token in ("shape", "dtype", "overview", "structure")):
            name = "shape/dtypes"
        elif "missing" in label or "null" in label:
            name = "missing values"
        elif any(token in label for token in ("distribution", "histogram", "box plot", "summary statistic")):
            name = "distributions"
        elif any(token in label for token in ("correlation", "heatmap", "relationship")):
            name = "correlations"
        elif "outlier" in label or "z-score" in label:
            name = "outliers"
        elif any(token in label for token in ("time series", "date", "trend", "seasonality", "cyclic")):
            name = "time series"
        else:
            continue
        if name not in canonical:
            canonical.append(name)

    if canonical:
        return canonical
    return ["shape/dtypes", "missing values", "distributions", "correlations", "outliers"]


def _sections_for_analysis_intent(intent: str | None) -> list[str]:
    intent_map = {
        "summary": ["shape/dtypes", "missing values", "distributions"],
        "deep_eda": ["shape/dtypes", "missing values", "distributions", "correlations", "outliers", "time series"],
        "relationship_analysis": ["shape/dtypes", "correlations", "distributions"],
        "regression": ["shape/dtypes", "missing values", "distributions", "correlations", "outliers"],
        "classification": ["shape/dtypes", "missing values", "distributions", "correlations"],
        "hypothesis_test": ["shape/dtypes", "missing values", "distributions", "correlations"],
    }
    return intent_map.get(intent or "", intent_map["deep_eda"])


def _merge_intent_sections(planned: list[str], intent: str | None) -> list[str]:
    merged: list[str] = []
    for section in _sections_for_analysis_intent(intent):
        if section not in merged:
            merged.append(section)
    for section in planned:
        if section not in merged:
            merged.append(section)
    return merged


def _has_error(output: str) -> bool:
    return any(kw in output for kw in ("Traceback (most recent call last)", "\nError:", "[TIMEOUT", "SyntaxError:"))


def _needs_text_only_retry(output: str) -> bool:
    lowered = output.lower()
    return "modulenotfounderror" in lowered and any(lib in lowered for lib in ("matplotlib", "seaborn"))


def _section_execution_constraints(retry_reason: str | None = None) -> str:
    base = (
        "Use only pandas, numpy, and Python standard library. "
        "Do not import seaborn, plotnine, sklearn, scipy, or network libraries. "
        "You may create deterministic PNG figures with matplotlib only if available in runtime environment and only under workspace-relative path figures/eda_<section>.png. "
        "If matplotlib is unavailable, continue with text-only numeric analysis and do not fail section for missing plots. "
        "Print concrete numeric findings and table-level checks to stdout. "
        "End each section with exactly one canonical summary line in format <SECTION>_SUMMARY: <grounded metric sentence>."
    )
    if retry_reason:
        return f"{base} Previous run failed because {retry_reason}."
    return base


def _failed_result(error: str) -> dict:
    return AgentResult(
        agent_name="data_analysis",
        status="failed",
        output={},
        error=error,
    ).model_dump()


def _extract_json_object(raw: str) -> dict | None:
    for line in raw.splitlines():
        candidate = line.strip()
        if not candidate.startswith("{"):
            continue
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _extract_executor_error(raw: str) -> str:
    lines = raw.splitlines()
    traceback_details: list[str] = []
    for idx, line in enumerate(lines):
        candidate = line.strip()
        if not candidate:
            continue
        if candidate.startswith("warning:"):
            continue
        if candidate.startswith("error:"):
            return candidate
        if candidate.startswith("Traceback"):
            for follow in lines[idx + 1:]:
                detail = follow.strip()
                if not detail or detail.startswith('File '):
                    continue
                traceback_details.append(detail)
            continue
        if candidate.startswith("File "):
            continue
        if candidate.startswith(("import ", "from ", "try:", "except ", "sources = ")):
            continue
        if any(token in candidate for token in ("Error", "Exception")):
            traceback_details.append(candidate)
            continue
        return candidate
    if traceback_details:
        return traceback_details[-1]
    return "Dataset preview failed before producing structured output."


def _ready_artifact_paths(manifest: dict) -> list[str]:
    return [
        item["path"]
        for item in manifest.get("artifacts", [])
        if item.get("status") == "ready" and item.get("path")
    ]


def _extract_summary_line(output: str) -> str | None:
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.endswith("_SUMMARY:"):
            continue
        if "_SUMMARY:" in line:
            return line.split("_SUMMARY:", 1)[1].strip()
    return None


def _clean_execution_output(output: str) -> str:
    cleaned_lines = [
        line
        for line in output.splitlines()
        if not line.startswith("warning: `VIRTUAL_ENV=")
    ]
    cleaned = "\n".join(cleaned_lines)
    if output.endswith("\n") and cleaned:
        return f"{cleaned}\n"
    return cleaned


def _summary_tag(section: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", section.strip().lower()).strip("_")
    return f"{normalized.upper()}_SUMMARY"


def _is_identifier_like_name(name: str) -> bool:
    lowered = str(name).strip().lower()
    if not lowered:
        return False
    return bool(
        lowered == "id"
        or lowered.endswith("_id")
        or "uuid" in lowered
        or lowered.endswith("_key")
        or lowered.startswith("id_")
    )


def _contains_identifier_headline(text: str) -> bool:
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)
    return any(_is_identifier_like_name(token) for token in tokens)


def _is_generic_evidence_line(line: str) -> bool:
    lowered = line.strip().lower()
    if not lowered:
        return True
    generic_prefixes = (
        "correlation summary:",
        "distribution summary:",
        "top categories: none",
        "missing by column: none",
        "common columns across files:",
        "outlier column:",
    )
    generic_fragments = (
        "not enough numeric columns for correlation analysis",
        "not enough numeric overlap for correlation analysis",
        "no numeric column available",
        "no numeric columns available for outlier analysis",
        "no valid time series column found",
        "no strong numeric relationships computed",
    )
    if lowered.endswith(":"):
        return True
    if any(lowered.startswith(prefix) for prefix in generic_prefixes):
        return True
    return any(fragment in lowered for fragment in generic_fragments)


def _is_zero_signal_line(line: str) -> bool:
    lowered = line.strip().lower()
    if not lowered:
        return True
    zero_patterns = (
        r"^outlier count:\s*0(?:\.0+)?$",
        r"^outliers?\s*=\s*0(?:\.0+)?(?:\b|\s|$)",
        r"^outliers?_summary:\s*.*\boutliers?\s*=\s*0(?:\.0+)?(?:\b|\s|$)",
        r"^total missing values:\s*0(?:\.0+)?$",
        r"^[^=\s]+\s*=\s*0(?:\.0+)?$",
        r"^no outliers detected(?:\b|\s|$)",
        r"^missing by column:\s*none$",
    )
    return any(re.match(pattern, lowered) for pattern in zero_patterns)


def _prefer_non_identifier_columns(columns: list[str], minimum: int = 1) -> list[str]:
    preferred = [column for column in columns if not _is_identifier_like_name(column)]
    if len(preferred) >= minimum:
        return preferred
    return columns


def _finding_score_penalty(section: str, finding: str) -> int:
    penalty = 4 if _contains_identifier_headline(finding) else 0
    if section == "shape/dtypes":
        penalty += 5
    if _is_zero_signal_line(finding):
        penalty += 3
    return penalty


def _normalized_metric_lines(output: str) -> list[str]:
    lines: list[str] = []
    weak_patterns = (
        r"^\d+\s+",
        r"^\S+\s+\d+(?:\.\d+)?$",
        r"^\S+\s+\S+\s+\d+(?:\.\d+)?$",
    )
    strong_prefixes = ("rows:", "columns:", "shape:")
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _is_generic_evidence_line(line):
            continue
        if line.startswith(("Traceback", "File ", "warning:", "- ")):
            continue
        if any(token in line for token in ("dtype:", "Series([],", "Dataframe shape:")):
            continue
        lowered = line.lower()
        if "dataframe" in lowered and not any(token in lowered for token in ("shape", "null", "missing")):
            continue
        if lowered.startswith(strong_prefixes):
            lines.append(line)
            continue
        if any(re.match(pattern, line) for pattern in weak_patterns):
            continue
        lines.append(line)
    return lines


def _extract_section_finding(section: str, output: str) -> str | None:
    summary_line = _extract_summary_line(output)
    if summary_line:
        return summary_line

    lines = _normalized_metric_lines(output)
    if not lines:
        return None

    meaningful_lines = [line for line in lines if not _is_zero_signal_line(line)]
    candidate_lines = meaningful_lines or lines

    section_key = section.lower()
    section_preferences: dict[str, tuple[str, ...]] = {
        "shape/dtypes": ("shape:", "rows:", "columns:"),
        "missing values": ("total missing values", "null values", "missing values"),
        "distributions": ("distribution for", "top categories for"),
        "correlations": ("correlation between", "strongest pair", "numeric columns:"),
        "outliers": ("number of outliers", "no outliers detected", "outlier"),
        "time series": ("date range:", "observations with valid timestamps", "unique days:", "peak daily count:", "average daily count:"),
    }

    preferred_tokens = section_preferences.get(section_key, ())
    for token in preferred_tokens:
        for line in candidate_lines:
            if token in line.lower():
                return line

    scored_lines: list[tuple[int, str]] = []
    generic_tokens = (
        "distribution for",
        "top categories for",
        "correlation between",
        "date range:",
        "observations with valid timestamps",
        "unique days:",
        "peak daily count:",
        "average daily count:",
        "number of outliers",
        "no outliers detected",
        "shape:",
        "rows:",
        "columns:",
        "total missing values",
    )

    for line in candidate_lines:
        lowered = line.lower()
        score = 0
        if any(token in lowered for token in generic_tokens):
            score += 5
        if "mean=" in lowered or "median=" in lowered or "min=" in lowered or "max=" in lowered:
            score += 4
        if any(token in lowered for token in ("positive", "negative", "outlier", "missing", "correlation")):
            score += 3
        if any(ch.isdigit() for ch in line):
            score += 1
        if score > 0:
            scored_lines.append((score, line))

    if scored_lines:
        scored_lines.sort(key=lambda item: (-item[0], len(item[1])))
        return scored_lines[0][1]
    return candidate_lines[0]


def _ensure_summary_line(section: str, output: str) -> str:
    if _extract_summary_line(output):
        return output
    finding = _extract_section_finding(section, output)
    if not finding:
        return output
    summary = f"{_summary_tag(section)}: {finding}"
    if output.endswith("\n"):
        return f"{output}{summary}\n"
    if output:
        return f"{output}\n{summary}\n"
    return f"{summary}\n"


def _extract_key_findings(sections: list[dict], limit: int = 3) -> list[str]:
    findings: list[str] = []
    for item in sections:
        if not item.get("success"):
            continue
        finding = _extract_section_finding(item.get("section", "section"), item.get("output", ""))
        if not finding:
            continue
        findings.append(f"{item.get('section', 'section')}: {finding}")
        if len(findings) == limit:
            break
    return findings


def _extract_prefixed_lines(output: str, prefix: str) -> list[str]:
    matches: list[str] = []
    marker = f"{prefix}:"
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.startswith(marker):
            matches.append(line.split(marker, 1)[1].strip())
    return matches


def _extract_numeric_tokens(text: str) -> list[float]:
    matches = re.findall(r"-?\d+(?:\.\d+)?", text)
    return [float(match) for match in matches]


def _confidence_for_output(output: str, section: str) -> str:
    limitation_count = len(_extract_prefixed_lines(output, "LIMITATION"))
    observed_count = len(_extract_prefixed_lines(output, "OBSERVED"))
    numeric_count = len(_extract_numeric_tokens(output))
    evidence_metrics = _extract_evidence_metrics(output)
    generic_metric_count = sum(1 for metric in evidence_metrics if _is_generic_evidence_line(metric))
    identifier_penalty = 1 if _contains_identifier_headline(_extract_section_finding(section, output) or "") else 0
    if limitation_count >= 2:
        return "low"
    if generic_metric_count >= max(1, len(evidence_metrics)):
        return "low"
    if observed_count >= 2 and numeric_count >= 4 and identifier_penalty == 0:
        return "high"
    if observed_count >= 1 and numeric_count >= 2 and identifier_penalty == 0:
        return "medium"
    if section == "shape/dtypes" and numeric_count >= 2:
        return "medium"
    return "low"


def _extract_evidence_metrics(output: str) -> list[str]:
    metrics: list[str] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or _is_generic_evidence_line(line) or _is_zero_signal_line(line):
            continue
        lowered = line.lower()
        if any(token in lowered for token in ("mean=", "median=", "min=", "max=", "rows:", "columns:", "date range", "outlier", "missing", "correlation", "duplicate")):
            metrics.append(line)
        if len(metrics) == 5:
            break
    return metrics


def _build_section_finding_record(section_output: dict) -> dict:
    output = section_output.get("output", "")
    section = section_output.get("section", "section")
    finding = _extract_section_finding(section, output) or "No grounded finding extracted."
    observations = _extract_prefixed_lines(output, "OBSERVED")
    interpretations = _extract_prefixed_lines(output, "INTERPRETATION")
    limitations = _extract_prefixed_lines(output, "LIMITATION")
    next_checks = _extract_prefixed_lines(output, "NEXT_CHECK")
    evidence_metrics = _extract_evidence_metrics(output)
    return {
        "section": section,
        "finding": finding,
        "evidence_metrics": evidence_metrics,
        "observed": observations,
        "interpretation": interpretations[0] if interpretations else "",
        "limitations": limitations,
        "next_checks": next_checks,
        "confidence": _confidence_for_output(output, section),
        "success": bool(section_output.get("success")),
    }


def _rank_section_findings(section_outputs: list[dict], limit: int = 5) -> list[dict]:
    ranked: list[tuple[int, dict]] = []
    for section_output in section_outputs:
        if not section_output.get("success"):
            continue
        record = _build_section_finding_record(section_output)
        score = 0
        if record["confidence"] == "high":
            score += 6
        elif record["confidence"] == "medium":
            score += 3
        score += min(len(record["evidence_metrics"]), 4)
        if any(token in record["finding"].lower() for token in ("outlier", "correlation", "missing", "duplicate", "imbalance", "range")):
            score += 2
        if record["section"] in {"missing values", "distributions", "correlations", "outliers", "time series"}:
            score += 2
        if record["limitations"]:
            score -= 1
        score -= _finding_score_penalty(record["section"], record["finding"])
        ranked.append((score, record))
    ranked.sort(key=lambda item: (-item[0], item[1]["section"]))
    return [record for _, record in ranked[:limit]]


def _collect_analysis_limitations(section_outputs: list[dict], dataset_profile: dict) -> list[str]:
    limitations: list[str] = []
    for section_output in section_outputs:
        for limitation in _extract_prefixed_lines(section_output.get("output", ""), "LIMITATION"):
            if limitation not in limitations:
                limitations.append(limitation)
    if dataset_profile.get("bundle_common_columns") == [] and dataset_profile.get("mode") == "bundle":
        limitations.append("Bundle datasets do not share obvious common columns, so cross-file relationship depth is limited.")
    if dataset_profile.get("sparse_numeric_coverage"):
        limitations.append("Limited numeric coverage reduces depth for correlation and outlier sections.")
    return limitations[:5]


def _recommended_next_cuts(section_findings: list[dict], dataset_profile: dict) -> list[str]:
    recommendations: list[str] = []
    if dataset_profile.get("candidate_timestamp_columns"):
        recommendations.append("Slice findings by time windows to validate whether trends persist across periods.")
    if dataset_profile.get("candidate_id_columns") and dataset_profile.get("mode") == "bundle":
        recommendations.append("Join bundle files on shared ID-like columns and compare metric shifts across entities.")
    if any(finding["section"] == "outliers" for finding in section_findings):
        recommendations.append("Inspect top outlier rows directly to determine whether they are data quality issues or true extreme cases.")
    if any(finding["section"] == "missing values" for finding in section_findings):
        recommendations.append("Check whether missingness clusters by segment, time period, or source file.")
    if any(finding["section"] == "correlations" for finding in section_findings):
        recommendations.append("Validate strongest relationships within key subgroups to rule out pooled-data artifacts.")
    return recommendations[:4]


def _build_insight_report(section_findings: list[dict], analysis_limitations: list[str], recommended_next_cuts: list[str]) -> dict:
    return {
        "top_insights": [
            {
                "section": item["section"],
                "finding": item["finding"],
                "confidence": item["confidence"],
                "interpretation": item["interpretation"],
            }
            for item in section_findings[:3]
        ],
        "limitations": analysis_limitations,
        "next_cuts": recommended_next_cuts,
    }


def _summary_labels(language: str | None) -> dict[str, str]:
    if language == "vi":
        return {
            "completed": "Đã phân tích xong {dataset}.",
            "mode": "Chế độ yêu cầu: {intent_label}.",
            "sections": "Mục phân tích thành công: {success}/{total}.",
            "artifacts": "Tệp kết quả sẵn sàng: {artifact_count}.",
            "top_insights": "Insight có bằng chứng mạnh nhất:",
            "interpretation": "Diễn giải:",
            "key_findings": "Phát hiện chính:",
            "limitations": "Giới hạn quan trọng:",
            "next_cuts": "Hướng phân tích tiếp theo:",
            "failed_sections": "Mục cần xem lại: {failed_sections}.",
        }
    return {
        "completed": "Analysis completed for {dataset}.",
        "mode": "Requested mode: {intent_label}.",
        "sections": "Sections succeeded: {success}/{total}.",
        "artifacts": "Artifacts ready: {artifact_count}.",
        "top_insights": "Top grounded insights:",
        "interpretation": "Interpretation:",
        "key_findings": "Key findings:",
        "limitations": "Important limitations:",
        "next_cuts": "Recommended next cuts:",
        "failed_sections": "Sections needing review: {failed_sections}.",
    }


def _build_success_summary(
    dataset: str,
    sections: list[dict],
    manifest: dict,
    analysis_intent: str | None = None,
    section_findings: list[dict] | None = None,
    analysis_limitations: list[str] | None = None,
    recommended_next_cuts: list[str] | None = None,
    language: str | None = None,
) -> str:
    success_sections = [item for item in sections if item.get("success")]
    failed_sections = [item.get("section", "unknown") for item in sections if not item.get("success")]
    artifact_count = len(_ready_artifact_paths(manifest))
    labels = _summary_labels(language)

    intent_label = (analysis_intent or "deep_eda").replace("_", " ")
    lines = [
        labels["completed"].format(dataset=dataset),
        labels["mode"].format(intent_label=intent_label),
        labels["sections"].format(success=len(success_sections), total=len(sections)),
        labels["artifacts"].format(artifact_count=artifact_count),
    ]

    findings = section_findings or []
    if findings:
        lines.append("")
        lines.append(labels["top_insights"])
        for item in findings[:3]:
            confidence = item.get("confidence", "medium")
            lines.append(f"- [{confidence}] {item.get('section', 'section')}: {item.get('finding', '')}")
            interpretation = item.get("interpretation", "")
            if interpretation:
                lines.append(f"  {labels['interpretation']} {interpretation}")
    else:
        key_findings = _extract_key_findings(success_sections)
        if key_findings:
            lines.append("")
            lines.append(labels["key_findings"])
            lines.extend(f"- {finding}" for finding in key_findings)

    if analysis_limitations:
        lines.append("")
        lines.append(labels["limitations"])
        for limitation in analysis_limitations[:3]:
            lines.append(f"- {limitation}")

    if recommended_next_cuts:
        lines.append("")
        lines.append(labels["next_cuts"])
        for item in recommended_next_cuts[:3]:
            lines.append(f"- {item}")

    if failed_sections:
        lines.append("")
        lines.append(labels["failed_sections"].format(failed_sections=", ".join(failed_sections)))

    return "\n".join(lines)


def _build_correlations_fallback_code(sources: list[dict]) -> str:
    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import json
import pandas as pd

sources = {source_specs!r}
frames = []
for source in sources:
    reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
    df = reader(source["absolute_path"])
    numeric = df.select_dtypes(include="number")
    preferred_numeric = [column for column in numeric.columns if not (str(column).lower() == "id" or str(column).lower().endswith("_id") or "uuid" in str(column).lower() or str(column).lower().endswith("_key") or str(column).lower().startswith("id_"))]
    selected_columns = preferred_numeric if len(preferred_numeric) >= 2 else list(numeric.columns)
    selected = numeric[selected_columns]
    if selected.shape[1] >= 2:
        corr = selected.corr().round(4)
        pairs = []
        columns = list(corr.columns)
        for i, left in enumerate(columns):
            for right in columns[i + 1:]:
                value = corr.loc[left, right]
                if pd.isna(value):
                    continue
                pairs.append((abs(float(value)), left, right, float(value)))
        pairs.sort(reverse=True)
        top = [
            {{"left": left, "right": right, "correlation": round(value, 4)}}
            for _, left, right, value in pairs[:3]
        ]
        frames.append(
            {{
                "file": source["relative_path"],
                "numeric_columns": selected_columns,
                "top_correlations": top,
            }}
        )
    else:
        frames.append(
            {{
                "file": source["relative_path"],
                "numeric_columns": selected_columns,
                "top_correlations": [],
                "note": "Not enough non-identifier numeric columns for correlation analysis.",
            }}
        )

summary_line = None
for frame in frames:
    if frame.get("top_correlations"):
        top_pair = frame["top_correlations"][0]
        summary_line = f"strongest pair {{top_pair['left']}} vs {{top_pair['right']}} = {{top_pair['correlation']}} in {{frame['file']}}"
        for pair in frame["top_correlations"]:
            print(
                f"Correlation between {{pair['left']}} and {{pair['right']}} = {{pair['correlation']}}"
            )
    elif frame.get("numeric_columns"):
        print(f"Numeric columns considered: {{', '.join(frame['numeric_columns'])}}")

print(f"CORRELATIONS_SUMMARY: {{summary_line or 'not enough non-identifier numeric overlap for correlation analysis'}}")
"""


def _build_distributions_fallback_code(sources: list[dict]) -> str:
    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import pandas as pd

sources = {source_specs!r}

for source in sources:
    reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
    df = reader(source["absolute_path"])
    print(f"File: {{source['relative_path']}}")
    print(f"Rows: {{len(df)}}, Columns: {{len(df.columns)}}")

    categorical_columns = list(df.select_dtypes(exclude="number").columns)
    numeric_columns = list(df.select_dtypes(include="number").columns)
    preferred_numeric = [column for column in numeric_columns if not (str(column).lower() == "id" or str(column).lower().endswith("_id") or "uuid" in str(column).lower() or str(column).lower().endswith("_key") or str(column).lower().startswith("id_"))]

    if categorical_columns:
        for column in categorical_columns[:2]:
            top = df[column].astype(str).value_counts(dropna=False).head(3)
            formatted = ", ".join(f"{{idx}}={{count}}" for idx, count in top.items())
            print(f"Top categories for {{column}}: {{formatted}}")

    numeric_target = None
    for candidate in ("rating", "views", "price", "score", "amount", "total", "count"):
        if candidate in preferred_numeric:
            numeric_target = candidate
            break
    if numeric_target is None and preferred_numeric:
        numeric_target = preferred_numeric[0]
    if numeric_target is None and numeric_columns:
        numeric_target = numeric_columns[0]

    summary_line = None
    if numeric_target is not None:
        series = df[numeric_target]
        summary_line = (
            f"Distribution for {{numeric_target}}: mean={{series.mean():.2f}}, median={{series.median():.2f}}, min={{series.min():.2f}}, max={{series.max():.2f}}"
        )
        print(summary_line)
    else:
        summary_line = "Distribution summary: no numeric column available"
        print(summary_line)

    print(f"DISTRIBUTIONS_SUMMARY: {{summary_line}} in {{source['relative_path']}}")
    print("")
"""


def _build_missing_values_fallback_code(sources: list[dict]) -> str:
    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import pandas as pd

sources = {source_specs!r}
summary = {{}}
for source in sources:
    reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
    df = reader(source["absolute_path"])
    missing_by_column = df.isnull().sum()
    total_missing = int(missing_by_column.sum())
    summary[source["relative_path"]] = total_missing
    print(f"File: {{source['relative_path']}}")
    print(f"Total missing values: {{total_missing}}")
    nonzero = missing_by_column[missing_by_column > 0]
    if nonzero.empty:
        print("Missing by column: none")
    else:
        for column, count in nonzero.items():
            print(f"Missing {{column}}={{int(count)}}")
    print("")

summary_line = ", ".join(f"{{path}}={{count}}" for path, count in summary.items())
print(f"MISSING_VALUES_SUMMARY: {{summary_line or 'no missing values detected'}}")
"""


def _build_outliers_fallback_code(sources: list[dict]) -> str:
    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import pandas as pd

sources = {source_specs!r}
summary_line = None
for source in sources:
    reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
    df = reader(source["absolute_path"])
    numeric_columns = list(df.select_dtypes(include="number").columns)
    preferred_numeric = [column for column in numeric_columns if not (str(column).lower() == "id" or str(column).lower().endswith("_id") or "uuid" in str(column).lower() or str(column).lower().endswith("_key") or str(column).lower().startswith("id_"))]
    candidate_columns = preferred_numeric or numeric_columns
    if not candidate_columns:
        print(f"File: {{source['relative_path']}}")
        print("No numeric columns available for outlier analysis.")
        print("")
        continue
    target = "price" if "price" in candidate_columns else candidate_columns[0]
    series = df[target].dropna()
    if series.empty:
        print(f"File: {{source['relative_path']}}")
        print(f"Column {{target}} has no non-null numeric values.")
        print("")
        continue
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    outliers = series[(series < lower) | (series > upper)]
    count = int(outliers.shape[0])
    print(f"File: {{source['relative_path']}}")
    print(f"Outlier column: {{target}}")
    print(f"Outlier count: {{count}}")
    if count:
        preview = ", ".join(str(value) for value in outliers.head(5).tolist())
        print(f"Outlier values: {{preview}}")
    print("")
    if summary_line is None or count > 0:
        summary_line = f"{{target}} outliers={{count}} in {{source['relative_path']}}"

print(f"OUTLIERS_SUMMARY: {{summary_line or 'no numeric columns available for outlier analysis'}}")
"""


def _build_time_series_fallback_code(sources: list[dict]) -> str:
    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import pandas as pd

sources = {source_specs!r}
found = False
for source in sources:
    reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
    df = reader(source["absolute_path"])
    timestamp_column = next((col for col in df.columns if 'time' in str(col).lower() or 'date' in str(col).lower()), None)
    if timestamp_column is None:
        continue
    parsed = pd.to_datetime(df[timestamp_column], errors='coerce')
    valid = parsed.dropna()
    if valid.empty:
        continue
    counts = valid.dt.date.value_counts().sort_index()
    found = True
    print(f"File: {{source['relative_path']}}")
    print(f"Time column: {{timestamp_column}}")
    print(f"Date range: {{valid.min().date()}} to {{valid.max().date()}}")
    print(f"Observations with valid timestamps: {{len(valid)}}")
    print(f"Unique days: {{counts.shape[0]}}")
    print(f"Peak daily count: {{int(counts.max())}}")
    print(f"Average daily count: {{counts.mean():.2f}}")
    summary_line = (
        f"date range {{valid.min().date()}} to {{valid.max().date()}}; unique days={{counts.shape[0]}}; avg daily={{counts.mean():.2f}} in {{source['relative_path']}}"
    )
    print(f"TIME_SERIES_SUMMARY: {{summary_line}}")
    print("")

if not found:
    print("No valid time series column found across uploaded datasets.")
    print("TIME_SERIES_SUMMARY: no valid time series column found across uploaded datasets")
"""


def _build_shape_dtypes_fallback_code(sources: list[dict]) -> str:
    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import pandas as pd

sources = {source_specs!r}
summary_line = None
for source in sources:
    reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
    df = reader(source["absolute_path"])
    print(f"File: {{source['relative_path']}}")
    print(f"Rows: {{df.shape[0]}}")
    print(f"Columns: {{df.shape[1]}}")
    dtype_preview = ", ".join(f"{{column}}={{dtype}}" for column, dtype in list(df.dtypes.astype(str).items())[:6])
    print(f"Dtypes: {{dtype_preview}}")
    print("")
    if summary_line is None:
        summary_line = f"Rows: {{df.shape[0]}}; Columns: {{df.shape[1]}} in {{source['relative_path']}}"

print(f"SHAPE_DTYPES_SUMMARY: {{summary_line or 'unable to summarize dataset shape'}}")
"""


def _fallback_section_code(section: str, sources: list[dict]) -> str | None:
    if section == "shape/dtypes":
        return _build_shape_dtypes_fallback_code(sources)
    if section == "correlations":
        return _build_correlations_fallback_code(sources)
    if section == "distributions":
        return _build_distributions_fallback_code(sources)
    if section == "missing values":
        return _build_missing_values_fallback_code(sources)
    if section == "outliers":
        return _build_outliers_fallback_code(sources)
    if section == "time series":
        return _build_time_series_fallback_code(sources)
    return None


def _validation_failed_output(errors: list[str]) -> str:
    return f"VALIDATION_FAILED: {errors}"


def _validation_requires_fallback(errors: list[str]) -> bool:
    lowered = " ".join(str(error).lower() for error in errors)
    return any(token in lowered for token in ("syntaxerror", "invalid syntax", "invalid decimal literal"))


def _build_notebook_payload(
    dataset: str,
    schema: dict,
    section_outputs: list[dict],
    figures: list[str],
    section_findings: list[dict] | None = None,
    analysis_limitations: list[str] | None = None,
    recommended_next_cuts: list[str] | None = None,
) -> dict:
    cells = [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "# EDA Notebook\n",
                f"\nDataset: `{dataset}`\n",
            ],
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## Schema Preview\n",
                "```json\n",
                json.dumps(schema, indent=2, ensure_ascii=False),
                "\n```\n",
            ],
        },
    ]
    if section_findings:
        insight_lines = ["## Top Insights\n"]
        for finding in section_findings[:3]:
            insight_lines.append(
                f"- **{finding.get('section', 'section')}** [{finding.get('confidence', 'medium')}]: {finding.get('finding', '')}\n"
            )
            if finding.get("interpretation"):
                insight_lines.append(f"  - Interpretation: {finding['interpretation']}\n")
            if finding.get("evidence_metrics"):
                insight_lines.append(f"  - Evidence: {finding['evidence_metrics'][0]}\n")
        cells.append({"cell_type": "markdown", "metadata": {}, "source": insight_lines})
    if analysis_limitations:
        cells.append(
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": ["## Analysis Limitations\n"] + [f"- {item}\n" for item in analysis_limitations],
            }
        )
    if recommended_next_cuts:
        cells.append(
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": ["## Recommended Next Cuts\n"] + [f"- {item}\n" for item in recommended_next_cuts],
            }
        )
    if figures:
        figure_lines = ["## Figures\n"]
        for fig in figures:
            figure_lines.append(f"- `{fig}`\n")
            figure_lines.append(f"![](../figures/{fig})\n")
        cells.append(
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": figure_lines,
            }
        )
    for section in section_outputs:
        cells.append(
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    f"## {section.get('section', 'section')}\n",
                    f"- success: {section.get('success', False)}\n",
                ],
            }
        )
        cells.append(
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [
                    {
                        "name": "stdout",
                        "output_type": "stream",
                        "text": [section.get("output", "")],
                    }
                ] if section.get("output") else [],
                "source": [section.get("code", "# No code captured")],
            }
        )
    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def _figure_alt_text(filename: str) -> str:
    label = filename.removeprefix("eda_")
    label = re.sub(r"\.[^.]+$", "", label)
    return label.replace("_", " ").strip() or filename


def _build_notebook_image_output(figure_name: str) -> dict:
    svg_path = f"../figures/{figure_name}"
    alt = html.escape(_figure_alt_text(figure_name))
    return {
        "output_type": "display_data",
        "data": {
            "text/html": f'<div><img src="{svg_path}" alt="{alt}" /></div>'
        },
        "metadata": {},
    }


def _coerce_number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        numeric = float(value)
        if math.isfinite(numeric):
            return numeric
    return None


def _build_generated_figures_notebook_cells(schema: dict, figures: list[str]) -> list[dict]:
    if not figures:
        return []

    figure_cells: list[dict] = []
    figure_cells.append(
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## Generated Figures\n", "Rendered previews for saved workspace artifacts.\n"],
        }
    )

    files = schema.get("files", []) if schema.get("mode") == "bundle" else []
    single_columns = schema.get("columns", []) if schema.get("mode") != "bundle" else []
    single_nulls = schema.get("nulls", {}) if schema.get("mode") != "bundle" else {}

    if files:
        rows = []
        for file_info in files:
            rows.append(
                {
                    "path": file_info.get("path", file_info.get("name", "")),
                    "rows": file_info.get("rows"),
                    "columns": file_info.get("column_count"),
                }
            )
        figure_cells.append(
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "outputs": [
                    {
                        "output_type": "execute_result",
                        "data": {
                            "application/json": rows,
                        },
                        "metadata": {},
                        "execution_count": 1,
                    }
                ],
                "source": ["bundle_file_summary"],
            }
        )
    elif single_columns:
        figure_cells.append(
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "outputs": [
                    {
                        "output_type": "execute_result",
                        "data": {
                            "application/json": {
                                "columns": single_columns,
                                "nulls": single_nulls,
                            },
                        },
                        "metadata": {},
                        "execution_count": 1,
                    }
                ],
                "source": ["dataset_schema_snapshot"],
            }
        )

    for index, figure_name in enumerate(figures, start=2):
        figure_cells.append(
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [f"### { _figure_alt_text(figure_name).title() }\n", f"Artifact: `figures/{figure_name}`\n"],
            }
        )
        figure_cells.append(
            {
                "cell_type": "code",
                "execution_count": index,
                "metadata": {},
                "outputs": [_build_notebook_image_output(figure_name)],
                "source": [f"display_saved_figure('figures/{figure_name}')"],
            }
        )
    return figure_cells


def _build_generated_figures_svg(schema: dict) -> list[tuple[str, str]]:
    files = schema.get("files", []) if schema.get("mode") == "bundle" else []
    figures: list[tuple[str, str]] = []

    if files:
        summary_svg = _render_bundle_overview_svg(files)
        if summary_svg:
            figures.append(("eda_bundle_overview.svg", summary_svg))
        nulls_svg = _render_bundle_nulls_svg(files)
        if nulls_svg:
            figures.append(("eda_missing_values.svg", nulls_svg))
        return figures

    columns = schema.get("columns", [])
    nulls = schema.get("nulls", {})
    shape = schema.get("shape", [])
    if columns and shape:
        summary_svg = _render_single_dataset_overview_svg(columns, nulls, shape)
        if summary_svg:
            figures.append(("eda_bundle_overview.svg", summary_svg))
    if nulls:
        nulls_svg = _render_single_dataset_nulls_svg(nulls)
        if nulls_svg:
            figures.append(("eda_missing_values.svg", nulls_svg))
    return figures


def _write_svg_file(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def _svg_canvas(height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}">'
        '<rect width="100%" height="100%" fill="#ffffff"/>'
        '<style>'
        'text{font-family:Inter,Arial,sans-serif;fill:#111827}'
        '.title{font-size:24px;font-weight:700}'
        '.label{font-size:14px}'
        '.value{font-size:12px;fill:#4b5563}'
        '.bar{fill:#2563eb}'
        '.bar2{fill:#0f766e}'
        '.grid{stroke:#e5e7eb;stroke-width:1}'
        '.axis{stroke:#9ca3af;stroke-width:1}'
        '</style>'
        f'{body}</svg>'
    )


def _render_bundle_overview_svg(files: list[dict]) -> str | None:
    if not files:
        return None
    max_rows = max(_coerce_number(file_info.get("rows")) or 0 for file_info in files)
    if max_rows <= 0:
        max_rows = 1
    body = ['<text x="40" y="44" class="title">Bundle row counts by file</text>']
    y = 90
    for file_info in files:
        path = html.escape(str(file_info.get("path", file_info.get("name", ""))))
        rows = int(_coerce_number(file_info.get("rows")) or 0)
        cols = int(_coerce_number(file_info.get("column_count")) or 0)
        width = int((rows / max_rows) * 520)
        body.append(f'<text x="40" y="{y}" class="label">{path}</text>')
        body.append(f'<rect x="320" y="{y-18}" width="{width}" height="20" rx="4" class="bar"/>')
        body.append(f'<text x="850" y="{y-2}" text-anchor="end" class="value">{rows} rows · {cols} cols</text>')
        y += 52
    return _svg_canvas(max(180, y + 20), "".join(body))


def _render_bundle_nulls_svg(files: list[dict]) -> str | None:
    ranked: list[tuple[str, int]] = []
    for file_info in files:
        nulls = file_info.get("nulls", {}) or {}
        for column, value in nulls.items():
            numeric = int(_coerce_number(value) or 0)
            if numeric <= 0:
                continue
            ranked.append((f"{file_info.get('name', 'file')}::{column}", numeric))
    if not ranked:
        return None
    ranked.sort(key=lambda item: item[1], reverse=True)
    ranked = ranked[:8]
    max_value = max(value for _, value in ranked) or 1
    body = ['<text x="40" y="44" class="title">Top missing-value columns</text>']
    y = 90
    for label, value in ranked:
        safe = html.escape(label)
        width = int((value / max_value) * 520)
        body.append(f'<text x="40" y="{y}" class="label">{safe}</text>')
        body.append(f'<rect x="320" y="{y-18}" width="{width}" height="20" rx="4" class="bar2"/>')
        body.append(f'<text x="850" y="{y-2}" text-anchor="end" class="value">{value} missing</text>')
        y += 52
    return _svg_canvas(max(180, y + 20), "".join(body))


def _render_single_dataset_overview_svg(columns: list[object], nulls: dict, shape: list[object]) -> str | None:
    row_count = int(_coerce_number(shape[0]) or 0) if len(shape) > 0 else 0
    col_count = int(_coerce_number(shape[1]) or 0) if len(shape) > 1 else len(columns)
    column_labels = [str(column) for column in columns[:8]]
    body = [
        '<text x="40" y="44" class="title">Dataset overview</text>',
        f'<text x="40" y="88" class="label">Rows: {row_count}</text>',
        f'<text x="220" y="88" class="label">Columns: {col_count}</text>',
    ]
    y = 132
    for column in column_labels:
        missing = int(_coerce_number((nulls or {}).get(column)) or 0)
        body.append(f'<text x="40" y="{y}" class="label">{html.escape(column)}</text>')
        body.append(f'<text x="420" y="{y}" class="value">missing={missing}</text>')
        y += 34
    return _svg_canvas(max(200, y + 20), "".join(body))


def _render_single_dataset_nulls_svg(nulls: dict) -> str | None:
    ranked = [
        (str(column), int(_coerce_number(value) or 0))
        for column, value in (nulls or {}).items()
        if int(_coerce_number(value) or 0) > 0
    ]
    if not ranked:
        return None
    ranked.sort(key=lambda item: item[1], reverse=True)
    ranked = ranked[:8]
    max_value = max(value for _, value in ranked) or 1
    body = ['<text x="40" y="44" class="title">Missing values by column</text>']
    y = 90
    for label, value in ranked:
        width = int((value / max_value) * 520)
        body.append(f'<text x="40" y="{y}" class="label">{html.escape(label)}</text>')
        body.append(f'<rect x="320" y="{y-18}" width="{width}" height="20" rx="4" class="bar2"/>')
        body.append(f'<text x="850" y="{y-2}" text-anchor="end" class="value">{value} missing</text>')
        y += 52
    return _svg_canvas(max(180, y + 20), "".join(body))


def _build_generated_svg_artifacts(schema: dict, workspace_path: str) -> list[str]:
    figure_specs = _build_generated_figures_svg(schema)
    if not figure_specs:
        return []
    figure_dir = os.path.join(workspace_path, "figures")
    ready_paths: list[str] = []
    for filename, content in figure_specs:
        _write_svg_file(os.path.join(figure_dir, filename), content)
        ready_paths.append(filename)
    return ready_paths


def _build_section_script(section_outputs: list[dict]) -> str:
    blocks: list[str] = []
    for section in section_outputs:
        title = str(section.get("section", "section")).replace("\n", " ")
        code = section.get("code", "").strip() or "pass"
        blocks.append(f"# --- {title} ---\n{code}\n")
    return "\n".join(blocks).rstrip() + "\n"


def _resolve_dataset_sources(state: AgentState) -> dict:
    from app.core.workspace import resolve_safe_path

    settings = get_settings()
    task_input = state["task_input"].strip()
    direct_error: str | None = None
    direct_source: dict | None = None

    if task_input:
        try:
            dataset_abs = resolve_safe_path(
                state["project_uuid"], task_input, settings.workspace_root
            )
        except ValueError as exc:
            direct_error = f"Invalid dataset path: {exc}"
        else:
            if os.path.exists(dataset_abs):
                direct_source = {
                    "name": os.path.basename(task_input),
                    "relative_path": task_input,
                    "absolute_path": dataset_abs,
                }

    if direct_source is not None:
        return {
            "mode": "single",
            "sources": [direct_source],
        }

    attachments = state["context_variables"].get("chat_attachments", [])
    if not attachments:
        attachments = state["context_variables"].get("historical_attachments", [])
    tabular_sources: list[dict] = []
    for attachment in attachments:
        relative_path = str(attachment.get("path", "")).strip()
        if not relative_path.lower().endswith((".csv", ".xlsx")):
            continue
        try:
            dataset_abs = resolve_safe_path(
                state["project_uuid"], relative_path, settings.workspace_root
            )
        except ValueError:
            continue
        if not os.path.exists(dataset_abs):
            continue
        tabular_sources.append(
            {
                "name": attachment.get("name") or os.path.basename(relative_path),
                "relative_path": relative_path,
                "absolute_path": dataset_abs,
            }
        )

    if tabular_sources:
        return {
            "mode": "bundle" if len(tabular_sources) > 1 else "single",
            "sources": tabular_sources,
        }

    if attachments:
        return {
            "error": "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path.",
        }
    if direct_error:
        return {"error": direct_error}
    if task_input:
        return {"error": f"Dataset file not found: {task_input}"}
    return {
        "error": "No CSV or XLSX dataset found. Upload one or more tabular files, or provide a valid dataset path.",
    }


def _build_dataset_preview_code(sources: list[dict]) -> str:
    if len(sources) == 1:
        source = sources[0]
        return f"""
import pandas as pd, json
try:
    path = {source['absolute_path']!r}
    reader = pd.read_excel if path.lower().endswith('.xlsx') else pd.read_csv
    df = reader(path)
    head = df.head(3).astype(object).where(pd.notnull(df.head(3)), None).to_dict(orient='records')
    numeric_columns = list(df.select_dtypes(include='number').columns)
    categorical_columns = list(df.select_dtypes(exclude=['number', 'datetime']).columns)
    datetime_columns = list(df.select_dtypes(include=['datetime', 'datetimetz']).columns)
    candidate_datetime_columns = sorted(set(datetime_columns + [col for col in df.columns if 'time' in str(col).lower() or 'date' in str(col).lower()]))
    candidate_id_columns = [col for col in df.columns if str(col).lower().endswith('_id') or str(col).lower() == 'id']
    numeric_profiles = []
    for column in numeric_columns[:6]:
        series = df[column].dropna()
        if series.empty:
            continue
        numeric_profiles.append({{
            'column': column,
            'min': float(series.min()),
            'max': float(series.max()),
            'mean': float(series.mean()),
            'median': float(series.median()),
        }})
    categorical_profiles = []
    for column in categorical_columns[:6]:
        top = df[column].astype(str).value_counts(dropna=False).head(3)
        categorical_profiles.append({{
            'column': column,
            'unique': int(df[column].nunique(dropna=False)),
            'top_values': [{{'value': str(idx), 'count': int(count)}} for idx, count in top.items()],
        }})
    info = {{
        'mode': 'single',
        'shape': list(df.shape),
        'rows': int(df.shape[0]),
        'columns': list(df.columns),
        'column_count': int(df.shape[1]),
        'dtypes': {{c: str(t) for c, t in df.dtypes.items()}},
        'nulls': df.isnull().sum().to_dict(),
        'head': head,
        'duplicate_rows': int(df.duplicated().sum()),
        'numeric_columns': numeric_columns,
        'categorical_columns': categorical_columns,
        'candidate_timestamp_columns': candidate_datetime_columns,
        'candidate_id_columns': candidate_id_columns,
        'numeric_profiles': numeric_profiles,
        'categorical_profiles': categorical_profiles,
        'sparse_numeric_coverage': len(numeric_columns) < 2,
    }}
    print(json.dumps(info))
except Exception as e:
    print(json.dumps({{'error': str(e)}}))
"""

    source_specs = [
        {
            "name": source["name"],
            "relative_path": source["relative_path"],
            "absolute_path": source["absolute_path"],
        }
        for source in sources
    ]
    return f"""
import pandas as pd, json
sources = {source_specs!r}
try:
    files = []
    total_rows = 0
    common_columns = None
    timestamp_candidates = set()
    id_candidates = set()
    sparse_numeric = False
    for source in sources:
        reader = pd.read_excel if source["absolute_path"].lower().endswith(".xlsx") else pd.read_csv
        df = reader(source["absolute_path"])
        head = df.head(3).astype(object).where(pd.notnull(df.head(3)), None).to_dict(orient='records')
        numeric_columns = list(df.select_dtypes(include='number').columns)
        categorical_columns = list(df.select_dtypes(exclude=['number', 'datetime']).columns)
        datetime_columns = list(df.select_dtypes(include=['datetime', 'datetimetz']).columns)
        candidate_datetime_columns = sorted(set(datetime_columns + [col for col in df.columns if 'time' in str(col).lower() or 'date' in str(col).lower()]))
        candidate_id_columns = [col for col in df.columns if str(col).lower().endswith('_id') or str(col).lower() == 'id']
        timestamp_candidates.update(candidate_datetime_columns)
        id_candidates.update(candidate_id_columns)
        sparse_numeric = sparse_numeric or len(numeric_columns) < 2
        current_columns = set(df.columns)
        common_columns = current_columns if common_columns is None else common_columns.intersection(current_columns)
        numeric_profiles = []
        for column in numeric_columns[:4]:
            series = df[column].dropna()
            if series.empty:
                continue
            numeric_profiles.append({{
                'column': column,
                'min': float(series.min()),
                'max': float(series.max()),
                'mean': float(series.mean()),
                'median': float(series.median()),
            }})
        info = {{
            "name": source["name"],
            "path": source["relative_path"],
            "shape": list(df.shape),
            "rows": int(df.shape[0]),
            "column_count": int(df.shape[1]),
            "columns": list(df.columns),
            "dtypes": {{c: str(t) for c, t in df.dtypes.items()}},
            "nulls": df.isnull().sum().to_dict(),
            "head": head,
            "duplicate_rows": int(df.duplicated().sum()),
            "numeric_columns": numeric_columns,
            "categorical_columns": categorical_columns,
            "candidate_timestamp_columns": candidate_datetime_columns,
            "candidate_id_columns": candidate_id_columns,
            "numeric_profiles": numeric_profiles,
        }}
        total_rows += int(df.shape[0])
        files.append(info)
    print(json.dumps({{
        "mode": "bundle",
        "total_files": len(files),
        "total_rows": total_rows,
        "files": files,
        "bundle_common_columns": sorted(common_columns) if common_columns else [],
        "candidate_timestamp_columns": sorted(timestamp_candidates),
        "candidate_id_columns": sorted(id_candidates),
        "sparse_numeric_coverage": sparse_numeric,
    }}))
except Exception as e:
    print(json.dumps({{"error": str(e)}}))
"""


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


async def _read_dataset(state: AgentState) -> AgentState:
    """Validate dataset inputs and extract schema preview."""
    from app.tools.execution.uv_executor import uv_run

    resolution = _resolve_dataset_sources(state)
    if "error" in resolution:
        return {
            **state,
            "result": _failed_result(resolution["error"]),
        }

    sources = resolution["sources"]
    dataset_paths = [source["relative_path"] for source in sources]
    dataset_label = ", ".join(dataset_paths)
    dataset_path_prompt = dataset_paths[0] if len(dataset_paths) == 1 else json.dumps(dataset_paths)

    preview_code = _build_dataset_preview_code(sources)
    output_chunks: list[str] = []
    async for chunk in uv_run(preview_code, state["workspace_path"], timeout=30):
        output_chunks.append(chunk)
    raw = "".join(output_chunks)
    schema = _extract_json_object(raw) or {}

    if not schema:
        return {
            **state,
            "result": _failed_result(_extract_executor_error(raw)),
        }

    if schema.get("error"):
        return {
            **state,
            "result": _failed_result(f"Dataset preview failed: {schema['error']}"),
        }

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "dataset_mode": resolution["mode"],
            "dataset_sources": sources,
            "dataset_paths": dataset_paths,
            "dataset_path_prompt": dataset_path_prompt,
            "dataset_path": sources[0]["absolute_path"] if len(sources) == 1 else dataset_path_prompt,
            "dataset_rel": dataset_label,
            "schema": schema,
        },
        "current_step": "read_dataset",
    }


async def _plan_analysis(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    prompt = load_prompt("data_analysis", "plan_analysis")
    analysis_intent = cv.get("analysis_intent", "deep_eda")
    analysis_focus = cv.get("analysis_intent_reason", "User requested deeper data analysis.")
    p = format_prompt(
        prompt,
        dataset_path=cv.get("dataset_rel", ""),
        analysis_intent=analysis_intent,
        analysis_focus=analysis_focus,
        schema_preview=json.dumps(cv.get("schema", {}))[:800],
    )
    raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
    sections = _merge_intent_sections(_parse_sections(raw), analysis_intent)
    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "sections": sections,
        },
        "current_step": "plan_analysis",
    }


async def _execute_sections(state: AgentState) -> AgentState:
    from app.tools.execution.uv_executor import uv_run
    from app.tools.validation.code_validator import validate_code

    settings = get_settings()
    cv = state["context_variables"]
    sections: list[str] = cv.get("sections", [])
    section_outputs: list[dict] = []

    for section in sections:
        prompt = load_prompt("data_analysis", "generate_eda_code")
        constraints = _section_execution_constraints()
        p = format_prompt(
            prompt,
            section_name=section,
            dataset_path=cv.get("dataset_path_prompt", cv.get("dataset_rel", "")),
            schema=json.dumps(cv.get("schema", {}))[:600],
            constraints=constraints,
        )
        code = strip_code_fences(
            await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
        )
        used_code = code

        vr = validate_code(code)
        if not vr.valid:
            fallback_code = _fallback_section_code(section, cv.get("dataset_sources", []))
            if fallback_code is not None and _validation_requires_fallback(vr.errors):
                output_chunks = []
                async for chunk in uv_run(fallback_code, state["workspace_path"], timeout=120):
                    output_chunks.append(chunk)
                fallback_output = _clean_execution_output("".join(output_chunks))
                if not _has_error(fallback_output):
                    fallback_output = _ensure_summary_line(section, fallback_output)
                    section_outputs.append(
                        {"section": section, "output": fallback_output[:2000], "success": True, "code": fallback_code}
                    )
                    continue
            section_outputs.append(
                {"section": section, "output": _validation_failed_output(vr.errors), "success": False, "code": code}
            )
            continue

        output_chunks: list[str] = []
        async for chunk in uv_run(code, state["workspace_path"], timeout=120):
            output_chunks.append(chunk)
        output = _clean_execution_output("".join(output_chunks))

        if _needs_text_only_retry(output):
            retry_constraints = _section_execution_constraints("plotting libraries are unavailable in runtime environment")
            retry_prompt = format_prompt(
                prompt,
                section_name=section,
                dataset_path=cv.get("dataset_path_prompt", cv.get("dataset_rel", "")),
                schema=json.dumps(cv.get("schema", {}))[:600],
                constraints=retry_constraints,
            )
            retry_code = strip_code_fences(
                await llm_call(settings.llm_model_fast, retry_prompt["system"], retry_prompt["user"], state=state)
            )
            retry_vr = validate_code(retry_code)
            if not retry_vr.valid:
                section_outputs.append(
                    {"section": section, "output": f"VALIDATION_FAILED: {retry_vr.errors}", "success": False, "code": retry_code}
                )
                continue
            output_chunks = []
            async for chunk in uv_run(retry_code, state["workspace_path"], timeout=120):
                output_chunks.append(chunk)
            output = _clean_execution_output("".join(output_chunks))
            used_code = retry_code

        if _has_error(output):
            fallback_code = _fallback_section_code(section, cv.get("dataset_sources", []))
            if fallback_code is not None:
                output_chunks = []
                async for chunk in uv_run(fallback_code, state["workspace_path"], timeout=120):
                    output_chunks.append(chunk)
                fallback_output = _clean_execution_output("".join(output_chunks))
                if not _has_error(fallback_output):
                    output = fallback_output
                    used_code = fallback_code

        if not _has_error(output):
            output = _ensure_summary_line(section, output)

        success = not _has_error(output)
        section_outputs.append({"section": section, "output": output[:2000], "success": success, "code": used_code})

    return {
        **state,
        "context_variables": {
            **state["context_variables"],
            "section_outputs": section_outputs,
            "section_findings": _rank_section_findings(section_outputs),
            "analysis_results": section_outputs,
        },
        "current_step": "execute_sections",
    }


async def _format_apa_results(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    section_outputs: list[dict] = cv.get("section_outputs", [])
    apa_formatted: list[dict] = []

    for so in section_outputs:
        if not so.get("success"):
            apa_formatted.append({"section": so["section"], "apa": "Section failed — no APA results available."})
            continue
        prompt = load_prompt("data_analysis", "apa_results")
        p = format_prompt(
            prompt,
            section_name=so["section"],
            raw_output=so.get("output", "")[:1500],
        )
        try:
            raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
        except Exception:
            raw = None
        apa_formatted.append({"section": so["section"], "apa": (raw or "").strip()})

    return {
        **state,
        "context_variables": {
            **cv,
            "apa_formatted_results": apa_formatted,
        },
        "current_step": "format_apa_results",
    }


async def _generate_apa_figure_caption(state: AgentState) -> AgentState:
    settings = get_settings()
    cv = state["context_variables"]
    figures_dir = os.path.join(state["workspace_path"], "figures")
    figures = [f for f in os.listdir(figures_dir) if f.startswith("eda_")] if os.path.isdir(figures_dir) else []
    section_outputs: list[dict] = cv.get("section_outputs", [])
    captions: list[dict] = []

    for i, fig in enumerate(figures):
        section_name = re.sub(r"\.(png|svg)$", "", fig.replace("eda_", "")).replace("_", " ")
        section_ctx = next((so["output"][:500] for so in section_outputs if so["section"] == section_name), "")
        prompt = load_prompt("data_analysis", "apa_figure_caption")
        p = format_prompt(
            prompt,
            figure_name=fig,
            section_name=section_name,
            section_output_context=section_ctx,
        )
        try:
            raw = await llm_call(settings.llm_model_fast, p["system"], p["user"], state=state)
        except Exception:
            raw = None
        captions.append({"figure": fig, "caption": (raw or "").strip()})

    return {
        **state,
        "context_variables": {
            **cv,
            "apa_figure_captions": captions,
        },
        "current_step": "generate_apa_figure_caption",
    }


async def _write_report(state: AgentState) -> AgentState:
    from app.tools.filesystem_tool import write_file

    cv = state["context_variables"]
    ws_root = workspace_root(state["workspace_path"])
    pid = state["project_uuid"]
    section_outputs = cv.get("section_outputs", [])
    section_findings = cv.get("section_findings") or _rank_section_findings(section_outputs)
    analysis_limitations = cv.get("analysis_limitations") or _collect_analysis_limitations(section_outputs, cv.get("schema", {}))
    recommended_next_cuts = cv.get("recommended_next_cuts") or _recommended_next_cuts(section_findings, cv.get("schema", {}))
    insight_report = cv.get("insight_report") or _build_insight_report(section_findings, analysis_limitations, recommended_next_cuts)
    evidence = cv.get("evidence") or [
        {
            "section": finding.get("section", "section"),
            "confidence": finding.get("confidence", "medium"),
            "metrics": finding.get("evidence_metrics", []),
            "observed": finding.get("observed", []),
        }
        for finding in section_findings
    ]

    figures_dir = os.path.join(state["workspace_path"], "figures")
    generated_figure_names = _build_generated_svg_artifacts(cv.get("schema", {}), state["workspace_path"])
    figures = [f for f in os.listdir(figures_dir) if f.startswith("eda_")] if os.path.isdir(figures_dir) else []
    for figure_name in generated_figure_names:
        if figure_name not in figures:
            figures.append(figure_name)
    figures.sort()
    notebook_payload = _build_notebook_payload(
        cv.get("dataset_rel", ""),
        cv.get("schema", {}),
        section_outputs,
        figures,
        section_findings,
        analysis_limitations,
        recommended_next_cuts,
    )
    notebook_payload["cells"].extend(_build_generated_figures_notebook_cells(cv.get("schema", {}), figures))
    script_content = _build_section_script(section_outputs)
    notebook_payload["cells"].append(
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": ["## Companion Script\n", "Executable export of the generated analysis sections.\n"],
        }
    )
    notebook_payload["cells"].append(
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": script_content.splitlines(keepends=True),
        }
    )
    notebook_content = json.dumps(notebook_payload, indent=2, ensure_ascii=False)

    lines = [f"# EDA Report\n\n**Dataset:** {cv.get('dataset_rel', '')}\n"]
    lines.append(f"**Analysis mode:** {str(cv.get('analysis_intent', 'deep_eda')).replace('_', ' ')}  \n")
    schema = cv.get("schema", {})
    if schema.get("mode") == "bundle":
        lines.append(f"**Files analyzed:** {schema.get('total_files', 0)}  \n")
        for file_info in schema.get("files", []):
            lines.append(
                f"- `{file_info.get('path', file_info.get('name', ''))}` — {file_info.get('rows', 'N/A')} rows × {file_info.get('column_count', 'N/A')} columns\n"
            )
    elif schema:
        lines.append(f"**Shape:** {schema.get('shape', 'N/A')}  \n")
        lines.append(f"**Columns:** {', '.join(str(c) for c in schema.get('columns', []))}\n")

    if section_findings:
        lines.append("\n## Top Insights\n")
        for finding in section_findings[:3]:
            lines.append(
                f"- **{finding.get('section', 'section')}** [{finding.get('confidence', 'medium')}]: {finding.get('finding', '')}\n"
            )
            if finding.get("interpretation"):
                lines.append(f"  - Interpretation: {finding['interpretation']}\n")
            if finding.get("evidence_metrics"):
                lines.append("  - Evidence:\n")
                for metric in finding["evidence_metrics"][:3]:
                    lines.append(f"    - {metric}\n")
            if finding.get("limitations"):
                lines.append("  - Limitations:\n")
                for limitation in finding["limitations"][:2]:
                    lines.append(f"    - {limitation}\n")

    if analysis_limitations:
        lines.append("\n## Analysis Limitations\n")
        for limitation in analysis_limitations:
            lines.append(f"- {limitation}\n")

    if recommended_next_cuts:
        lines.append("\n## Recommended Next Cuts\n")
        for item in recommended_next_cuts:
            lines.append(f"- {item}\n")

    lines.append("\n## Section Outputs\n")
    for so in section_outputs:
        icon = "✓" if so.get("success") else "✗"
        lines.append(f"\n## {icon} {so['section']}\n")
        lines.append(f"```\n{so['output'][:800]}\n```\n")

    apa_results = cv.get("apa_formatted_results", [])
    if apa_results:
        lines.append("\n## APA-Formatted Results\n")
        for ar in apa_results:
            lines.append(f"### {ar['section']}\n")
            lines.append(f"{ar['apa']}\n")

    if figures:
        lines.append("\n## Figures\n")
        apa_captions = cv.get("apa_figure_captions", [])
        cap_map = {c["figure"]: c["caption"] for c in apa_captions}
        for fig in figures:
            lines.append(f"![{fig}](../figures/{fig})\n")
            caption = cap_map.get(fig, "")
            if caption:
                lines.append(f"*{caption}*\n")

    await write_file(pid, "notebook/eda.ipynb", notebook_content, ws_root)
    await write_file(pid, "notebook/eda.py", script_content, ws_root)
    await write_file(pid, "deliverables/eda_report.md", "\n".join(lines), ws_root)

    artifacts = [
        ArtifactRecord(type="notebook", path="notebook/eda.ipynb", status="ready"),
        ArtifactRecord(type="script", path="notebook/eda.py", status="ready"),
        ArtifactRecord(type="report", path="deliverables/eda_report.md", status="ready"),
        ArtifactRecord(type="data", path="deliverables/stats.json", status="ready"),
    ]
    for fig in figures:
        artifacts.append(
            ArtifactRecord(type="figure", path=f"figures/{fig}", status="ready")
        )
    artifact_manifest = ArtifactManifest(
        run_id=cv.get("agent_run_uuid", ""),
        artifacts=artifacts,
        warnings=[],
        stale=False,
    ).model_dump()

    stats = {
        "dataset": cv.get("dataset_rel", ""),
        "schema": cv.get("schema", {}),
        "sections_run": len(section_outputs),
        "sections_success": sum(1 for s in section_outputs if s.get("success")),
        "figures": figures,
        "analysis_results": section_outputs,
        "section_findings": section_findings,
        "insight_report": insight_report,
        "evidence": evidence,
        "artifacts": _ready_artifact_paths(artifact_manifest),
        "analysis_limitations": analysis_limitations,
        "recommended_next_cuts": recommended_next_cuts,
    }
    await write_file(
        pid,
        "deliverables/stats.json",
        json.dumps(stats, indent=2, ensure_ascii=False),
        ws_root,
    )
    return {
        **state,
        "context_variables": {
            **cv,
            "section_findings": section_findings,
            "analysis_limitations": analysis_limitations,
            "recommended_next_cuts": recommended_next_cuts,
            "insight_report": insight_report,
            "evidence": evidence,
            "artifact_manifest": artifact_manifest,
            "analysis_results": section_outputs,
            "artifacts": _ready_artifact_paths(artifact_manifest),
        },
        "current_step": "write_report",
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def run(state: AgentState) -> AgentState:
    """Data Analysis agent — EDA with uv executor, saves figures and report with APA formatting."""
    try:
        state = await _read_dataset(state)
        if state.get("result") is not None:
            return state  # early exit from case_not_resolved in _read_dataset
        state = await _plan_analysis(state)
        state = await _execute_sections(state)
        state = await _format_apa_results(state)
        state = await _generate_apa_figure_caption(state)
        state = await _write_report(state)
        cv = state["context_variables"]
        sections = cv.get("section_outputs", [])
        section_findings = cv.get("section_findings") or _rank_section_findings(sections)
        analysis_limitations = cv.get("analysis_limitations") or _collect_analysis_limitations(sections, cv.get("schema", {}))
        recommended_next_cuts = cv.get("recommended_next_cuts") or _recommended_next_cuts(section_findings, cv.get("schema", {}))
        insight_report = cv.get("insight_report") or _build_insight_report(section_findings, analysis_limitations, recommended_next_cuts)
        artifact_manifest = cv.get(
            "artifact_manifest",
            {
                "run_id": cv.get("agent_run_uuid", ""),
                "artifacts": [
                    {"type": "notebook", "path": "notebook/eda.ipynb", "status": "ready"},
                    {"type": "script", "path": "notebook/eda.py", "status": "ready"},
                    {"type": "report", "path": "deliverables/eda_report.md", "status": "ready"},
                    {"type": "data", "path": "deliverables/stats.json", "status": "ready"},
                ],
                "warnings": [],
                "stale": False,
            },
        )
        evidence = cv.get("evidence") or [
            {
                "section": finding.get("section", "section"),
                "confidence": finding.get("confidence", "medium"),
                "metrics": finding.get("evidence_metrics", []),
                "observed": finding.get("observed", []),
            }
            for finding in section_findings
        ]
        dataset = cv.get("dataset_rel", "Unknown dataset")
        summary = _build_success_summary(
            dataset,
            sections,
            artifact_manifest,
            cv.get("analysis_intent"),
            section_findings,
            analysis_limitations,
            recommended_next_cuts,
            cv.get("detected_language"),
        )
        findings = _extract_key_findings(sections)
        files = _ready_artifact_paths(artifact_manifest)
        result = AgentResult(
            agent_name="data_analysis",
            status="success",
            output={
                "summary": summary,
                "dataset": dataset,
                "analysis_intent": cv.get("analysis_intent", "deep_eda"),
                "analysis_intent_reason": cv.get("analysis_intent_reason", ""),
                "sections_completed": sum(1 for item in sections if item.get("success")),
                "sections_total": len(sections),
                "artifact_manifest": artifact_manifest,
                "analysis_results": sections,
                "key_findings": findings,
                "section_findings": section_findings,
                "insight_report": insight_report,
                "evidence": evidence,
                "artifacts": files,
                "analysis_limitations": analysis_limitations,
                "recommended_next_cuts": recommended_next_cuts,
            },
            files=files,
            token_usage={},
            error=None,
        )
        return {**state, "result": result.model_dump()}
    except Exception as exc:  # noqa: BLE001
        return {
            **state,
            "result": AgentResult(
                agent_name="data_analysis",
                status="failed",
                output={},
                error=f"Data Analysis failed: {exc}",
            ).model_dump(),
        }


# Register
from app.agents import registry  # noqa: E402

registry.register("data_analysis", run)
