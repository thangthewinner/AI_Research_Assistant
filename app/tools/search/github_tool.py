from __future__ import annotations
import httpx

GH_API = "https://api.github.com"


async def search_repos(
    query: str,
    limit: int = 10,
    github_token: str | None = None,
) -> list[dict]:
    """
    Search GitHub for relevant repositories.
    On API failure, returns [].
    """
    try:
        headers = {}
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{GH_API}/search/repositories",
                params={"q": query, "sort": "stars", "per_page": limit},
                headers=headers,
            )
            if response.status_code == 403:
                import logging

                logging.getLogger(__name__).warning("GitHub API rate limit exceeded")
                return []
            if response.status_code != 200:
                return []
            data = response.json()
            repos = []
            for repo in data.get("items", []):
                repos.append(
                    {
                        "repo": repo.get("full_name", ""),
                        "description": repo.get("description", ""),
                        "url": repo.get("html_url", ""),
                        "stars": repo.get("stargazers_count", 0),
                        "language": repo.get("language"),
                        "topics": repo.get("topics", []),
                        "readme_url": f"https://raw.githubusercontent.com/{repo['full_name']}/HEAD/README.md",
                    }
                )
            return repos
    except Exception:
        return []


async def search_github_code(
    query: str,
    limit: int = 10,
    github_token: str | None = None,
) -> list[dict]:
    """Search GitHub for code matching a query. Returns [] on failure."""
    try:
        headers = {"Accept": "application/vnd.github.v3+json"}
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{GH_API}/search/code",
                params={"q": query, "per_page": limit},
                headers=headers,
            )
            if response.status_code == 403:
                import logging
                logging.getLogger(__name__).warning("GitHub API rate limit exceeded")
                return []
            if response.status_code != 200:
                return []
            data = response.json()
            results = []
            for item in data.get("items", []):
                results.append({
                    "repo": item["repository"]["full_name"] if item.get("repository") else "",
                    "path": item.get("path", ""),
                    "url": item.get("html_url", ""),
                    "git_url": item.get("git_url", ""),
                })
            return results
    except Exception:
        return []


async def get_repo_tree(
    repo_full_name: str,
    path: str = "",
    github_token: str | None = None,
) -> list[dict]:
    """Get the file tree of a GitHub repository at a given path. Returns [] on failure."""
    try:
        headers = {"Accept": "application/vnd.github.v3+json"}
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            url = f"{GH_API}/repos/{repo_full_name}/contents/{path}"
            response = await client.get(url, headers=headers)
            if response.status_code != 200:
                return []
            data = response.json()
            if isinstance(data, dict):
                data = [data]
            return [
                {
                    "name": entry.get("name", ""),
                    "path": entry.get("path", ""),
                    "type": entry.get("type", ""),
                    "url": entry.get("html_url", ""),
                }
                for entry in data
            ]
    except Exception:
        return []


async def read_github_file(
    repo_full_name: str,
    file_path: str,
    github_token: str | None = None,
) -> str | None:
    """Read a file content from a GitHub repository. Returns None on failure."""
    try:
        headers = {"Accept": "application/vnd.github.v3.raw"}
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            url = f"{GH_API}/repos/{repo_full_name}/contents/{file_path}"
            response = await client.get(url, headers=headers)
            if response.status_code != 200:
                return None
            return response.text
    except Exception:
        return None
