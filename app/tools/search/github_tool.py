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
