from __future__ import annotations
import pytest
from app.tools.validation.code_validator import validate_code


def test_valid_simple_code():
    result = validate_code("x = 1 + 2")
    assert result.valid is True
    assert result.errors == []


def test_syntax_error():
    result = validate_code("def f(:\n pass")
    assert result.valid is False
    assert any("SyntaxError" in e for e in result.errors)


def test_blocked_eval():
    result = validate_code('eval("1+1")')
    assert result.valid is False
    assert any("eval" in e.lower() for e in result.errors)


def test_blocked_exec():
    result = validate_code("exec(code)")
    assert result.valid is False


def test_blocked_os_system():
    result = validate_code('os.system("rm -rf")')
    assert result.valid is False


def test_blocked_subprocess_shell():
    result = validate_code("subprocess.Popen(cmd, shell=True)")
    assert result.valid is False


def test_blocked_import_ctypes():
    result = validate_code("import ctypes")
    assert result.valid is False


def test_unknown_import_warning():
    result = validate_code("import scipy", allowed_imports={"numpy"})
    assert result.valid is True
    assert any("scipy" in w for w in result.warnings)


def test_no_allowed_imports_no_warning():
    result = validate_code("import scipy", allowed_imports=None)
    assert result.valid is True
    assert result.warnings == []


def test_absolute_path_detected():
    result = validate_code('open("/etc/passwd")')
    assert result.valid is False


def test_parent_traversal_detected():
    result = validate_code('open("../../secret")')
    assert result.valid is False


def test_multiple_errors_collected():
    result = validate_code("eval(x); exec(y)")
    assert result.valid is False
    assert len(result.errors) >= 2
