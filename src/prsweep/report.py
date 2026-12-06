"""Text, JSON and Markdown rendering."""

from __future__ import annotations

import json
from datetime import datetime

from .rules import STATUS_ORDER, format_checks

STATUS_LABELS = {
    "needs-attention": "needs attention",
    "waiting": "waiting",
    "mergeable": "ready to merge",
    "draft": "draft",
    "paused": "paused",
}

ANSI = {
    "needs-attention": "\x1b[31m",
    "waiting": "\x1b[33m",
    "mergeable": "\x1b[32m",
    "draft": "\x1b[2m",
    "paused": "\x1b[36m",
}
RESET = "\x1b[0m"


def _paint(text: str, status: str, color: bool) -> str:
    if not color:
        return text
    code = ANSI.get(status)
    return f"{code}{text}{RESET}" if code else text


def _pr_lines(result: dict) -> list[str]:
    pr = result["pr"]
    lines = [f"  {result['repo']}#{pr['number']}  {pr.get('title', '')}".rstrip()]
    details = []
    if pr.get("reviewDecision"):
        details.append(f"review {pr['reviewDecision']}")
    details.append(f"checks {format_checks(result['checks'])}")
    if pr.get("mergeable"):
        details.append(f"mergeable {pr['mergeable']}")
    if pr.get("mergeStateStatus"):
        details.append(f"state {pr['mergeStateStatus']}")
    lines.append("    " + " | ".join(details))
    for note in result["notes"]:
        lines.append(f"    {note}")
    if result["status"] == "needs-attention" and pr.get("url"):
        lines.append(f"    {pr['url']}")
    return lines


def render_text(
    results: list[dict],
    changes: list[str],
    now: datetime,
    color: bool = False,
    warnings: list[str] | None = None,
) -> str:
    lines = [f"prsweep - {now:%Y-%m-%d %H:%M}", ""]
    for warning in warnings or []:
        lines.append(f"warning: {warning}")
    if warnings:
        lines.append("")
    if not results:
        lines.append("No open pull requests found.")
    else:
        by_status: dict[str, list[dict]] = {}
        for result in results:
            by_status.setdefault(result["status"], []).append(result)
        for status in STATUS_ORDER:
            group = by_status.get(status)
            if not group:
                continue
            lines.append(_paint(f"{STATUS_LABELS[status]} ({len(group)})", status, color))
            for result in group:
                lines.extend(_pr_lines(result))
            lines.append("")

    if changes:
        lines.append("Changes since the last check:")
        lines.extend(f"  {change}" for change in changes)
    else:
        lines.append("no changes in the last check")
    return "\n".join(lines).rstrip() + "\n"


def render_json(
    results: list[dict],
    changes: list[str],
    now: datetime,
    warnings: list[str] | None = None,
) -> str:
    payload = {
        "generated_at": now.isoformat(timespec="seconds"),
        "unchanged": not changes,
        "warnings": warnings or [],
        "changes": changes,
        "results": [
            {
                "repo": result["repo"],
                "number": result["pr"]["number"],
                "title": result["pr"].get("title", ""),
                "url": result["pr"].get("url", ""),
                "status": result["status"],
                "review": result["pr"].get("reviewDecision") or "",
                "mergeable": result["pr"].get("mergeable") or "",
                "checks": result["checks"],
                "notes": result["notes"],
                "changes": result["changes"],
            }
            for result in results
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def render_log(
    results: list[dict],
    changes: list[str],
    now: datetime,
    warnings: list[str] | None = None,
) -> str:
    lines = [f"## {now:%Y-%m-%d}", "", "### prsweep", ""]
    for warning in warnings or []:
        lines.append(f"- warning: {warning}")
    if results:
        for result in results:
            pr = result["pr"]
            line = f"- **{result['repo']}#{pr['number']}** ({STATUS_LABELS[result['status']]})"
            if pr.get("title"):
                line += f" - {pr['title']}"
            meta = []
            if pr.get("reviewDecision"):
                meta.append(f"review {pr['reviewDecision']}")
            meta.append(f"checks {format_checks(result['checks'])}")
            line += f"; {'; '.join(meta)}"
            lines.append(line)
            for note in result["notes"]:
                lines.append(f"  - {note}")
    else:
        lines.append("- No open pull requests found.")

    if changes:
        lines.append("- Changed since the last check:")
        lines.extend(f"  - {change}" for change in changes)
    else:
        lines.append("- no changes in the last check")
    return "\n".join(lines) + "\n\n"
