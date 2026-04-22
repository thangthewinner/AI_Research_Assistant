from __future__ import annotations
import ast
import re
from dataclasses import dataclass, field
from typing import Any

BLOCKED_PATTERNS: list[str] = [
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\bcompile\s*\(",
    r"\bos\.system\s*\(",
    r"subprocess\.Popen\s*\([^)]*shell\s*=\s*True",
    r"subprocess\.call\s*\([^)]*shell\s*=\s*True",
    r"subprocess\.run\s*\([^)]*shell\s*=\s*True",
    r"shutil\.rmtree\s*\(",
    r"__import__\s*\(",
]

BLOCKED_IMPORTS: frozenset[str] = frozenset(
    {"ctypes", "multiprocessing", "signal", "resource"}
)


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_code(
    code: str, allowed_imports: set[str] | None = None
) -> ValidationResult:
    """
    Validate agent-generated code before execution.

    Steps:
    1. AST syntax check (ast.parse)
    2. Security pattern scan (regex on source)
    3. Import whitelist check (walk AST)
    4. Filesystem path check (detect absolute paths / traversal)

    Returns ValidationResult:
        valid=False → errors present → do NOT execute
        valid=True, warnings → execute with warning logged
    """
    errors: list[str] = []
    warnings: list[str] = []

    # Step 1: AST syntax check
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return ValidationResult(
            valid=False,
            errors=[f"SyntaxError: {e.msg} at line {e.lineno}, column {e.offset}"],
        )

    # Step 2: Security pattern scan
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, code):
            # Extract a clean name from the pattern
            match_name = (
                pattern.replace(r"\b", "").replace(r"\s*\(", "").replace(r"\([^)]*", "")
            )
            errors.append(f"Blocked pattern detected: {match_name}")

    # Step 3: Import whitelist check
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_IMPORTS:
                    errors.append(f"Blocked import: {root}")
                elif allowed_imports is not None and root not in allowed_imports:
                    warnings.append(f"Import '{root}' not in allowed imports list")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                if root in BLOCKED_IMPORTS:
                    errors.append(f"Blocked import: {root}")
                elif allowed_imports is not None and root not in allowed_imports:
                    warnings.append(f"Import '{root}' not in allowed imports list")

    # Step 4: Filesystem path check
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr

            if func_name in ("open", "Path"):
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        path = arg.value
                        if path.startswith("/"):
                            errors.append(f"Absolute path detected: {path}")
                        elif ".." in path:
                            errors.append(f"Path traversal detected: {path}")

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )
