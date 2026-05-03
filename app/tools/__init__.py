from app.tools.validation.code_validator import validate_code, ValidationResult
from app.tools.filesystem_tool import read_file, write_file, list_workspace_files
from app.tools.latex_tool import (
    compile_pdf,
    copy_template_to_project,
    write_section,
    generate_bib,
)
from app.tools.novelty_checker import NoveltyChecker
from app.tools.execution.router import route_executor
from app.tools.execution.uv_executor import uv_run
from app.tools.execution.docker_executor import DockerExecutor
from app.tools.execution.ssh_executor import SSHExecutor
from app.tools.search.arxiv_tool import search_arxiv, download_paper_text
from app.tools.search.semantic_scholar_tool import search_papers, get_paper_details
from app.tools.search.github_tool import search_repos
from app.tools.citation.search_papers import search_semantic_scholar as citation_search_ss, search_arxiv as citation_search_arxiv
from app.tools.citation.extract_metadata import extract_from_doi, extract_from_arxiv
from app.tools.citation.doi_to_bibtex import doi_to_bibtex
from app.tools.citation.format_bibtex import format_and_dedup
from app.tools.citation.validate_citations import validate_citations
from app.tools.citation.pipeline import run_citation_pipeline
from app.tools.base import BaseTool, ToolResult
from app.tools.registry import ToolRegistry, get_registry
from app.tools.execution.tools import UvRunTool, DockerRunTool

__all__ = [
    "validate_code",
    "ValidationResult",
    "read_file",
    "write_file",
    "list_workspace_files",
    "compile_pdf",
    "copy_template_to_project",
    "write_section",
    "generate_bib",
    "NoveltyChecker",
    "route_executor",
    "uv_run",
    "DockerExecutor",
    "SSHExecutor",
    "search_arxiv",
    "download_paper_text",
    "search_papers",
    "get_paper_details",
    "search_repos",
    "BaseTool",
    "ToolResult",
    "ToolRegistry",
    "get_registry",
    "UvRunTool",
    "DockerRunTool",
    "citation_search_ss",
    "citation_search_arxiv",
    "extract_from_doi",
    "extract_from_arxiv",
    "doi_to_bibtex",
    "format_and_dedup",
    "validate_citations",
    "run_citation_pipeline",
]

get_registry().register(UvRunTool())
get_registry().register(DockerRunTool())
