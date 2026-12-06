"""Read-only wrapper around the GitHub CLI.

Only query commands are used here. prsweep never comments, approves, merges,
closes or pushes, so this module deliberately exposes no mutating calls.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any

WINDOWS_GH = r"C:\Program Files\GitHub CLI\gh.exe"

PR_FRAGMENT = """
fragment PrFields on PullRequest {
  number
  title
  url
  state
  isDraft
  body
  reviewDecision
  mergeable
  mergeStateStatus
  updatedAt
  baseRefName
  isCrossRepository
  headRepositoryOwner { login }
  labels(first: 50) { nodes { name } }
  comments(last: 30) { nodes { id body createdAt } }
  reviews(last: 20) { nodes { id body state createdAt author { login } } }
  statusCheckRollup {
    contexts(first: 100) {
      nodes {
        __typename
        ... on CheckRun { name status conclusion }
        ... on StatusContext { context state }
      }
    }
  }
}
"""


class GhError(RuntimeError):
    """The GitHub CLI is missing, unauthenticated, or returned an error."""


def find_gh() -> str:
    exe = shutil.which("gh")
    if exe:
        return exe
    if os.name == "nt" and os.path.exists(WINDOWS_GH):
        return WINDOWS_GH
    raise GhError("gh not found. Install GitHub CLI and run 'gh auth login'.")


def _run(args: list[str], timeout: int = 60) -> str:
    command = [find_gh(), *args]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GhError(f"could not run gh: {exc}") from exc
    if proc.returncode != 0:
        lines = [line for line in (proc.stderr or proc.stdout).splitlines() if line.strip()]
        detail = lines[-1] if lines else f"gh exited with status {proc.returncode}"
        raise GhError(detail)
    return proc.stdout


def _json(args: list[str], timeout: int = 60) -> Any:
    try:
        return json.loads(_run(args, timeout=timeout) or "null")
    except json.JSONDecodeError as exc:
        raise GhError(f"gh returned invalid JSON: {exc}") from exc


def _graphql(query: str, timeout: int = 120) -> dict:
    payload = _json(["api", "graphql", "-f", f"query={query}"], timeout=timeout)
    errors = payload.get("errors") or []
    if errors:
        raise GhError(str(errors[0].get("message") or "GraphQL error"))
    return payload.get("data") or {}


def _normalize_pr(pr: dict) -> dict:
    """Flatten GraphQL connections into the list shapes the rest of the code uses."""
    pr = dict(pr)
    for field in ("labels", "comments", "reviews"):
        connection = pr.get(field) or {}
        pr[field] = connection.get("nodes") or []
    rollup = pr.get("statusCheckRollup") or {}
    contexts = rollup.get("contexts") or {}
    pr["statusCheckRollup"] = contexts.get("nodes") or []
    return pr


def current_login() -> str:
    return _run(["api", "user", "--jq", ".login"]).strip()


def bulk_open_prs(login: str, include_review_requested: bool = False) -> dict:
    """Fetch owned, authored and optionally review-requested PRs in one query.

    Owned repositories are public non-forks. Authored and review-requested
    results carry the repository's privacy flag so the caller can skip private
    repositories.
    """
    safe_login = "".join(ch for ch in login if ch.isalnum() or ch in "-_")
    searches = [
        f'authored: search(query: "is:pr is:open author:{safe_login}", type: ISSUE, first: 100) '
        "{ pageInfo { hasNextPage } nodes { ... on PullRequest "
        "{ ...PrFields repository { nameWithOwner isPrivate } } } }"
    ]
    if include_review_requested:
        searches.append(
            f'reviewRequested: search(query: "is:pr is:open review-requested:{safe_login}", '
            "type: ISSUE, first: 100) "
            "{ pageInfo { hasNextPage } nodes { ... on PullRequest "
            "{ ...PrFields repository { nameWithOwner isPrivate } } } }"
        )

    query = f"""
query {{
  viewer {{
    login
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {{
      pageInfo {{ hasNextPage }}
      nodes {{
        nameWithOwner
        pullRequests(first: 20, states: OPEN) {{
          pageInfo {{ hasNextPage }}
          nodes {{ ...PrFields }}
        }}
      }}
    }}
  }}
  {' '.join(searches)}
}}
{PR_FRAGMENT}
"""
    data = _graphql(query)
    warnings: list[str] = []

    owned = []
    repositories = (data.get("viewer") or {}).get("repositories") or {}
    if (repositories.get("pageInfo") or {}).get("hasNextPage"):
        warnings.append("more than 100 owned repositories; only the first 100 were checked")
    for repo in repositories.get("nodes") or []:
        name = repo.get("nameWithOwner") or ""
        pull_requests = repo.get("pullRequests") or {}
        if (pull_requests.get("pageInfo") or {}).get("hasNextPage"):
            warnings.append(f"{name}: more than 20 open PRs; only the first 20 were checked")
        for pr in pull_requests.get("nodes") or []:
            owned.append({"repo": name, "pr": _normalize_pr(pr), "private": False})

    def search(alias: str) -> list[dict]:
        connection = data.get(alias) or {}
        if (connection.get("pageInfo") or {}).get("hasNextPage"):
            warnings.append(f"{alias} search: more than 100 results; only the first 100 were checked")
        items = []
        for node in connection.get("nodes") or []:
            repository = node.get("repository") or {}
            items.append(
                {
                    "repo": repository.get("nameWithOwner") or "",
                    "pr": _normalize_pr(node),
                    "private": bool(repository.get("isPrivate")),
                }
            )
        return items

    authored = search("authored")
    review_requested = search("reviewRequested") if include_review_requested else []
    return {
        "owned": owned,
        "authored": authored,
        "review_requested": review_requested,
        "warnings": warnings,
    }
