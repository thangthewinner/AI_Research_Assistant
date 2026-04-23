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
]

get_registry().register(UvRunTool())
get_registry().register(DockerRunTool())
