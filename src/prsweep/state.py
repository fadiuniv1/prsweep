"""Fingerprints and the state file used for change detection."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

STATE_VERSION = 1

FIELD_LABELS = {
    "title": "title",
    "state": "state",
    "review": "review",
    "mergeable": "mergeable",
    "merge_state": "merge state",
    "labels": "labels",
    "checks": "checks",
    "comment": "latest comment",
    "review_id": "latest review",
    "draft": "draft",
}


def pr_key(repo: str, number: int) -> str:
    return f"{repo.lower()}#{number}"


def _latest(values, field: str = "id") -> str:
    if not values:
        return ""
    last = values[-1]
    return str(last.get(field) or last.get("createdAt") or "")


def snapshot(pr: dict, checks: dict[str, int]) -> dict:
    return {
        "title": pr.get("title") or "",
        "state": pr.get("state") or "",
        "review": pr.get("reviewDecision") or "",
        "mergeable": pr.get("mergeable") or "",
        "merge_state": pr.get("mergeStateStatus") or "",
        "labels": ",".join(
            sorted(str(label.get("name") or "") for label in pr.get("labels") or [])
        ),
        "checks": f"{checks['pass']}p/{checks['fail']}f/{checks['pending']}q/{checks['skipping']}s",
        "comment": _latest(pr.get("comments")),
        "review_id": _latest(pr.get("reviews")),
        "draft": bool(pr.get("isDraft")),
    }


def load(path: Path | str) -> dict:
    path = Path(path)
    if not path.exists():
        return {"version": STATE_VERSION, "prs": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"prsweep: warning: ignoring unreadable state file {path}: {exc}", file=sys.stderr)
        return {"version": STATE_VERSION, "prs": {}}
    if not isinstance(data, dict) or not isinstance(data.get("prs"), dict):
        print(f"prsweep: warning: ignoring state file {path}: unexpected shape", file=sys.stderr)
        return {"version": STATE_VERSION, "prs": {}}
    return {"version": STATE_VERSION, "prs": data["prs"]}


def atomic_write_text(path: Path | str, text: str) -> None:
    """Write via a same-directory temp file + os.replace (crash-safe)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def save(path: Path | str, prs: dict[str, dict]) -> None:
    payload = {"version": STATE_VERSION, "prs": prs}
    atomic_write_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def diff(previous: dict, current: dict) -> list[str]:
    changes = []
    for field, label in FIELD_LABELS.items():
        old = previous.get(field)
        new = current.get(field)
        if old == new:
            continue
        if field in {"comment", "review_id"}:
            changes.append(f"{label} changed")
        else:
            changes.append(f"{label}: {old or '-'} -> {new or '-'}")
    return changes
