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

PR_FIELDS = ",".join(
    [
        "number",
        "title",
        "url",
        "state",
        "isDraft",
        "body",
        "labels",
        "reviewDecision",
        "mergeable",
        "mergeStateStatus",
        "statusCheckRollup",
        "latestReviews",
        "reviews",
        "comments",
        "updatedAt",
        "headRepositoryOwner",
        "isCrossRepository",
        "baseRefName",
    ]
)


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


def current_login() -> str:
    return _run(["api", "user", "--jq", ".login"]).strip()


def owned_public_repos(login: str) -> list[dict]:
    """Owned repositories that are public and are not forks."""
    repos = _json(
        ["repo", "list", login, "--limit", "200", "--json", "nameWithOwner,isFork,isPrivate"]
    )
    return [repo for repo in repos if not repo.get("isPrivate") and not repo.get("isFork")]


def repo_is_private(repo: str) -> bool:
    return _run(["api", f"repos/{repo}", "--jq", ".private"]).strip().lower() == "true"


def open_prs(repo: str) -> list[dict]:
    return _json(
        ["pr", "list", "--repo", repo, "--state", "open", "--limit", "100", "--json", PR_FIELDS]
    )


def pr_details(repo: str, number: int) -> dict:
    return _json(["pr", "view", str(number), "--repo", repo, "--json", PR_FIELDS])


def authored_open_prs(login: str) -> list[dict]:
    return _json(
        [
            "search",
            "prs",
            "--author",
            login,
            "--state",
            "open",
            "--limit",
            "100",
            "--json",
            "number,title,url,repository",
        ]
    )


def review_requested_prs(login: str) -> list[dict]:
    return _json(
        [
            "search",
            "prs",
            "--review-requested",
            login,
            "--state",
            "open",
            "--limit",
            "100",
            "--json",
            "number,title,url,repository",
        ]
    )
