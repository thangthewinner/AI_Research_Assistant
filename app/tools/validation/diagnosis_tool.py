from __future__ import annotations

import re


class Diagnosis:
    category: str
    root_cause: str
    suggestion: str
    severity: str


_ERROR_CATEGORIES = [
    ("import", ["ImportError", "ModuleNotFoundError", "No module named", "cannot import name"]),
    ("syntax", ["SyntaxError", "IndentationError", "TabError", "unexpected token"]),
    ("runtime", ["RuntimeError", "TypeError", "ValueError", "AttributeError", "KeyError", "IndexError"]),
    ("resource", ["MemoryError", "Disk full", "out of memory", "OutOfMemoryError"]),
    ("timeout", ["TimeoutError", "timed out", "TIMEOUT", "took too long"]),
    ("data", ["FileNotFoundError", "NotFoundError", "CSV error", "JSONDecodeError"]),
    ("dependency", ["VersionConflict", "Incompatible version", "pip install", "requirement", "version conflict"]),
    ("hardware", ["CUDA error", "GPU error", "cuda out of memory", "device not found"]),
]


def diagnose(output: str, code: str | None = None) -> Diagnosis:
    output_lower = output.lower()

    if "traceback (most recent call last)" in output_lower:
        return _diagnose_from_traceback(output)
    if "error:" in output_lower or "[error]" in output_lower:
        return _diagnose_from_error(output)
    if "timeout" in output_lower or "timed out" in output_lower:
        return _DiagnoseResult("timeout", "Execution exceeded timeout limit", "Increase timeout or simplify experiment", "high")
    if "memory" in output_lower or "out of memory" in output_lower:
        return _DiagnoseResult("resource", "Out of memory error", "Reduce batch size, use smaller model, or enable swap", "high")

    return _DiagnoseResult("unknown", "Unclassified error", "Review output manually", "medium")


def _diagnose_from_traceback(output: str) -> Diagnosis:
    lines = output.strip().split("\n")
    error_type = ""
    error_msg = ""
    module = ""
    line_info = ""

    for i, line in enumerate(lines):
        if line.startswith("Error:"):
            error_msg = line[6:].strip()
        if "Exception" in line or "Error:" in line:
            m = re.match(r"(\w+(?:\.\w+)*)(?:\s*[-:])?\s*(.*)", line.strip())
            if m:
                error_type = m.group(1).split(".")[-1]
                error_msg = error_msg or m.group(2).strip()
        if "module" in line.lower() and ("not found" in line.lower() or "cannot import" in line.lower()):
            mm = re.search(r"['\"](\w+)['\"]", line)
            if mm:
                module = mm.group(1)
        m_line = re.search(r"line (\d+)", line)
        if m_line:
            line_info = f"line {m_line.group(1)}"

    for cat, keywords in _ERROR_CATEGORIES:
        if any(kw.lower() in output.lower() for kw in keywords):
            if cat == "import":
                if module:
                    return _DiagnoseResult(
                        "import",
                        f"Module '{module}' not found or import failed",
                        f"Run: uv pip install {module} (or check PYTHONPATH)",
                        "high",
                    )
                return _DiagnoseResult(
                    "import",
                    "Import error in traceback",
                    "Check all import statements match installed packages",
                    "high",
                )
            if cat == "syntax":
                return _DiagnoseResult(
                    "syntax",
                    f"Syntax or parsing error at {line_info}",
                    "Fix indentation or syntax in code",
                    "high",
                )
            if cat == "runtime":
                return _DiagnoseResult(
                    "runtime",
                    f"{error_type or 'Runtime error'}: {error_msg}",
                    f"Fix {error_type} — likely type mismatch or wrong API usage",
                    "medium",
                )
            if cat == "hardware":
                return _DiagnoseResult(
                    "hardware",
                    "GPU/CUDA error detected",
                    "Check GPU availability, CUDA version, or fallback to CPU",
                    "high",
                )
            return _DiagnoseResult(cat, f"{error_type}: {error_msg}", "Review traceback", "medium")

    return _DiagnoseResult("unknown", f"{error_type}: {error_msg}", "Check traceback manually", "medium")


def _diagnose_from_error(output: str) -> Diagnosis:
    for cat, keywords in _ERROR_CATEGORIES:
        if any(kw.lower() in output.lower() for kw in keywords):
            return _DiagnoseResult(cat, f"Error matching '{cat}'", f"Review output for {cat} issues", "medium")
    return _DiagnoseResult("unknown", "Non-traceback error", "Review error output", "medium")


class _DiagnoseResult(Diagnosis):
    def __init__(self, category: str, root_cause: str, suggestion: str, severity: str):
        self.category = category
        self.root_cause = root_cause
        self.suggestion = suggestion
        self.severity = severity