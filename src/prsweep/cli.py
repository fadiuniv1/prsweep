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
from .rules import DRAFT, NEEDS_ATTENTION, PAUSED, age_days, check_counts, classify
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


def _gather(login: str, config, repos_filter: set[str]) -> list[tuple[str, dict]]:
    found: dict[tuple[str, int], tuple[str, dict]] = {}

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
            if gh.repo_is_private(repo):
                continue
            found[key] = (repo, gh.pr_details(repo, item["number"]))

    return list(found.values())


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
    try:
        login = gh.current_login()
    except gh.GhError as exc:
        print(f"prsweep: {exc}", file=sys.stderr)
        return 2

    config = load_config(Path(args.config) if args.config else None)
    repos_filter = {repo.lower() for repo in args.repo}
    try:
        targets = _gather(login, config, repos_filter)
    except gh.GhError as exc:
        print(f"prsweep: {exc}", file=sys.stderr)
        return 2

    state_path = Path(args.state)
    previous = load(state_path)
    results = []
    current: dict[str, dict] = {}
    changes: list[str] = []

    for repo, pr in sorted(targets, key=lambda item: (item[0].lower(), item[1]["number"])):
        watcher = config.watchers.get((repo.lower(), pr["number"]))
        checks = check_counts(pr.get("statusCheckRollup"))
        status = classify(pr, watcher)

        notes = []
        if watcher and watcher.note:
            notes.append(f"note: {watcher.note}")
        notes.extend(f"suspicious-instructions: {finding}" for finding in scan_pr(pr))
        days = age_days(pr.get("updatedAt", ""), now)
        if days is not None and days >= config.stale_after_days and status not in {PAUSED, DRAFT}:
            notes.append(f"stale: no activity for {days:.0f} days")

        snap = snapshot(pr, checks)
        key = pr_key(repo, pr["number"])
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
            }
        )

    # Only prune state on a complete sweep. A --repo filter or a config that
    # disables a source must not make unrelated PRs look closed.
    full_sweep = not repos_filter and config.include_owned and config.include_authored
    for key, old in previous["prs"].items():
        if key in current:
            continue
        if not full_sweep:
            current[key] = old
            continue
        changes.append(f"{old.get('title') or key} is no longer open")

    if not args.no_save:
        save(state_path, current)

    output = (
        render_json(results, changes, now)
        if args.json
        else render_text(results, changes, now)
    )
    sys.stdout.write(output)

    if args.append_log:
        log_path = Path(config.log_path)
        existing = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        if existing and not existing.endswith("\n\n"):
            existing = existing.rstrip("\n") + "\n\n"
        log_path.write_text(existing + render_log(results, changes, now), encoding="utf-8")

    return 1 if any(result["status"] == NEEDS_ATTENTION for result in results) else 0
