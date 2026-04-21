from __future__ import annotations
import pytest
from app.memory.code_memory import CodeMemory


def test_add_and_query(tmp_chromadb):
    """Add Python snippet, query returns it."""
    code_mem = CodeMemory(tmp_chromadb)
    code = "def hello_world():\n    print('Hello, world!')"
    snippet_id = "snippet1"
    repo = "test/repo"
    file_path = "src/main.py"

    code_mem.add_snippet(code, snippet_id, repo, file_path)

    results = code_mem.query_snippet("hello world", n_results=1)

    assert len(results) == 1
    assert results[0]["doc"] == code
    assert results[0]["metadata"]["repo"] == repo
    assert results[0]["metadata"]["file_path"] == file_path
    assert results[0]["metadata"]["language"] == "python"


def test_metadata_fields(tmp_chromadb):
    """Repository, file_path, language in result metadata."""
    code_mem = CodeMemory(tmp_chromadb)
    code = "print('test')"
    snippet_id = "snippet2"
    repo = "user/project"
    file_path = "utils/helper.py"
    language = "python"

    code_mem.add_snippet(code, snippet_id, repo, file_path, language)

    results = code_mem.query_snippet("test", n_results=1)

    assert len(results) == 1
    meta = results[0]["metadata"]
    assert meta["repo"] == repo
    assert meta["file_path"] == file_path
    assert meta["language"] == language


def test_remove_snippet(tmp_chromadb):
    """Deleted snippet not in results."""
    code_mem = CodeMemory(tmp_chromadb)
    code = "to be deleted"
    snippet_id = "snippet3"

    code_mem.add_snippet(code, snippet_id, "repo", "file.py")
    assert code_mem.count("code_snippets") == 1

    code_mem.remove_snippet(snippet_id)
    assert code_mem.count("code_snippets") == 0

    results = code_mem.query_snippet("deleted", n_results=1)
    assert results == []


def test_multiple_repos(tmp_chromadb):
    """Snippets from different repos coexist."""
    code_mem = CodeMemory(tmp_chromadb)

    # Add snippet from repo A
    code_mem.add_snippet("code A", "id_a", "repo_a", "file_a.py")
    # Add snippet from repo B
    code_mem.add_snippet("code B", "id_b", "repo_b", "file_b.py")

    assert code_mem.count("code_snippets") == 2

    # Both should be queryable
    results_a = code_mem.query_snippet("code A", n_results=1)
    results_b = code_mem.query_snippet("code B", n_results=1)

    assert len(results_a) == 1
    assert len(results_b) == 1
    assert results_a[0]["metadata"]["repo"] == "repo_a"
    assert results_b[0]["metadata"]["repo"] == "repo_b"
