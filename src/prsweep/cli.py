"""Command line entry point."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, gh
from .config import TEMPLATE, load_config
from .inject import scan_pr
from .report import render_json, render_log, render_text
from .rules import (
    DRAFT,
    NEEDS_ATTENTION,
    PAUSED,
    age_days,
    check_counts,
    classify,
    failing_checks,
    last_changes_requested,
)
from .state import diff, load, pr_key, save, snapshot


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prsweep",
        description="Check your open pull requests and report only what changed. Read-only.",
    )
    parser.add_argument(
        "--config", help="Path to prsweep.toml (default: ./prsweep.toml when present)"
    )
    parser.add_argument(
        "--state", default=".prsweep-state.json", help="State file used for change detection"
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Print nothing unless something changed or needs attention",
    )
    parser.add_argument(
        "--stale-days",
        type=int,
        default=None,
        metavar="N",
        help="Override stale_after_days from the config",
    )
    parser.add_argument(
        "--fail-on",
        choices=("attention", "stale", "none"),
        default="attention",
        help="What makes the exit code non-zero (default: attention)",
    )
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default="auto",
        help="Colorize text output (default: auto)",
    )
    parser.add_argument(
        "--review-requested",
        action="store_true",
        help="Also sweep PRs where your review is requested",
    )
    parser.add_argument(
        "--init",
        nargs="?",
        const="prsweep.toml",
        metavar="PATH",
        help="Write a starter config file",
    )
    parser.add_argument(
        "--append-log", action="store_true", help="Append the report to the configured log file"
    )
    parser.add_argument(
        "--repo",
        action="append",
        default=[],
        metavar="OWNER/NAME",
        help="Only sweep this repo (repeatable)",
    )
    parser.add_argument("--no-save", action="store_true", help="Do not update the state file")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _gather(
    login: str, config, repos_filter: set[str]
) -> tuple[list[tuple[str, dict]], set[tuple[str, int]]]:
    found: dict[tuple[str, int], tuple[str, dict]] = {}
    review_keys: set[tuple[str, int]] = set()
    privacy: dict[str, bool] = {}

    def is_private(repo: str) -> bool:
        key = repo.lower()
        if key not in privacy:
            privacy[key] = gh.repo_is_private(repo)
        return privacy[key]

    if config.include_owned:
        for repo in gh.owned_public_repos(login):
            name = repo["nameWithOwner"]
            if repos_filter and name.lower() not in repos_filter:
                continue
            for pr in gh.open_prs(name):
                found[(name.lower(), pr["number"])] = (name, pr)

    if config.include_authored:
        for item in gh.authored_open_prs(login):
            repo = item["repository"]["nameWithOwner"]
            if repos_filter and repo.lower() not in repos_filter:
                continue
            key = (repo.lower(), item["number"])
            if key in found:
                continue
            if is_private(repo):
                continue
            found[key] = (repo, gh.pr_details(repo, item["number"]))

    if config.include_review_requested:
        for item in gh.review_requested_prs(login):
            repo = item["repository"]["nameWithOwner"]
            if repos_filter and repo.lower() not in repos_filter:
                continue
            key = (repo.lower(), item["number"])
            review_keys.add(key)
            if key in found:
                continue
            if is_private(repo):
                continue
            found[key] = (repo, gh.pr_details(repo, item["number"]))

    return list(found.values()), review_keys


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.init:
        target = Path(args.init)
        if target.exists():
            print(f"prsweep: {target} already exists", file=sys.stderr)
            return 2
        target.write_text(TEMPLATE, encoding="utf-8")
        print(f"Wrote {target}")
        return 0

    now = datetime.now().astimezone()
    if args.stale_days is not None and args.stale_days < 0:
        print("prsweep: --stale-days cannot be negative", file=sys.stderr)
        return 2
    try:
        login = gh.current_login()
    except gh.GhError as exc:
        print(f"prsweep: {exc}", file=sys.stderr)
        return 2

    config = load_config(Path(args.config) if args.config else None)
    if args.review_requested:
        config.include_review_requested = True
    stale_days = args.stale_days if args.stale_days is not None else config.stale_after_days
    repos_filter = {repo.lower() for repo in args.repo}
    try:
        targets, review_keys = _gather(login, config, repos_filter)
    except gh.GhError as exc:
        print(f"prsweep: {exc}", file=sys.stderr)
        return 2

    state_path = Path(args.state)
    previous = load(state_path)
    results = []
    current: dict[str, dict] = {}
    changes: list[str] = []

    for repo, pr in sorted(targets, key=lambda item: (item[0].lower(), item[1]["number"])):
        repo_key = (repo.lower(), pr["number"])
        key = pr_key(repo, pr["number"])
        watcher = config.watchers.get(repo_key)
        checks = check_counts(pr.get("statusCheckRollup"))
        status = classify(pr, watcher)
        if repo_key in review_keys and status not in {PAUSED, DRAFT}:
            status = NEEDS_ATTENTION

        notes = []
        if repo_key in review_keys:
            notes.append("review requested from you")
        if watcher and watcher.note:
            notes.append(f"note: {watcher.note}")
        failed = failing_checks(pr.get("statusCheckRollup"))
        if failed:
            shown = ", ".join(failed[:5])
            if len(failed) > 5:
                shown += f" (+{len(failed) - 5} more)"
            notes.append(f"failed checks: {shown}")
        requester = last_changes_requested(pr)
        if requester:
            notes.append(f"changes requested by @{requester}")
        notes.extend(f"suspicious-instructions: {finding}" for finding in scan_pr(pr))
        days = age_days(pr.get("updatedAt", ""), now)
        stale = days is not None and days >= stale_days and status not in {PAUSED, DRAFT}
        if stale:
            notes.append(f"stale: no activity for {days:.0f} days")

        snap = snapshot(pr, checks)
        old = previous["prs"].get(key)
        pr_changes: list[str] = []
        if old is None:
            pr_changes.append("new since the last check")
        else:
            pr_changes.extend(diff(old, snap))
        changes.extend(f"{repo}#{pr['number']}: {change}" for change in pr_changes)

        current[key] = snap
        results.append(
            {
                "repo": repo,
                "pr": pr,
                "status": status,
                "checks": checks,
                "notes": notes,
                "changes": pr_changes,
                "stale": stale,
            }
        )

    # Only prune state on a complete sweep. A --repo filter or a config that
    # disables a source must not make unrelated PRs look closed.
    full_sweep = (
        not repos_filter
        and config.include_owned
        and config.include_authored
        and not config.include_review_requested
    )
    for key, old in previous["prs"].items():
        if key in current:
            continue
        if not full_sweep:
            current[key] = old
            continue
        changes.append(f"{old.get('title') or key} is no longer open")

    if not args.no_save:
        save(state_path, current)

    attention = any(result["status"] == NEEDS_ATTENTION for result in results)
    stale_any = any(result["stale"] for result in results)
    interesting = attention or (args.fail_on == "stale" and stale_any)
    if args.quiet and not changes and not interesting:
        output = ""
    else:
        color = args.color == "always" or (
            args.color == "auto" and sys.stdout.isatty()
        )
        output = (
            render_json(results, changes, now)
            if args.json
            else render_text(results, changes, now, color=color)
        )
    sys.stdout.write(output)

    if args.append_log:
        log_path = Path(config.log_path)
        existing = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        if existing and not existing.endswith("\n\n"):
            existing = existing.rstrip("\n") + "\n\n"
        log_path.write_text(existing + render_log(results, changes, now), encoding="utf-8")

    if args.fail_on == "none":
        return 0
    if args.fail_on == "stale":
        return 1 if (attention or stale_any) else 0
    return 1 if attention else 0
