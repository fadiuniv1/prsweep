"""Deterministic classification of pull request state. No guesswork."""

from __future__ import annotations

from datetime import datetime, timezone

NEEDS_ATTENTION = "needs-attention"
WAITING = "waiting"
MERGEABLE = "mergeable"
DRAFT = "draft"
PAUSED = "paused"

STATUS_ORDER = [NEEDS_ATTENTION, WAITING, MERGEABLE, DRAFT, PAUSED]

FAIL_STATES = {"FAILURE", "ERROR", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
PASS_STATES = {"SUCCESS", "PASSED"}
SKIP_STATES = {"SKIPPED", "SKIPPING"}
PENDING_STATES = {"PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "WAITING", "REQUESTED"}


def check_counts(rollup) -> dict[str, int]:
    """Summarize a statusCheckRollup list (CheckRun and StatusContext shapes)."""
    counts = {"pass": 0, "fail": 0, "pending": 0, "skipping": 0, "other": 0, "total": 0}
    for check in rollup or []:
        counts["total"] += 1
        status = str(check.get("status") or "").upper()
        state = str(check.get("conclusion") or check.get("state") or "").upper()
        if status and status not in {"COMPLETED", "SUCCESS"}:
            counts["pending"] += 1
        elif state in FAIL_STATES:
            counts["fail"] += 1
        elif state in PASS_STATES:
            counts["pass"] += 1
        elif state in SKIP_STATES:
            counts["skipping"] += 1
        elif state in PENDING_STATES or not state:
            counts["pending"] += 1
        else:
            counts["other"] += 1
    return counts


def format_checks(counts: dict[str, int]) -> str:
    if counts["total"] == 0:
        return "no checks"
    parts = []
    for key, label in (
        ("pass", "passed"),
        ("fail", "failed"),
        ("pending", "pending"),
        ("skipping", "skipped"),
        ("other", "other"),
    ):
        if counts[key]:
            parts.append(f"{counts[key]} {label}")
    return ", ".join(parts)


def failing_checks(rollup) -> list[str]:
    """Names of checks that actually failed, so the report is actionable."""
    names = []
    for check in rollup or []:
        state = str(check.get("conclusion") or check.get("state") or "").upper()
        if state in FAIL_STATES:
            names.append(str(check.get("name") or check.get("context") or "check"))
    return names


def last_changes_requested(pr: dict) -> str:
    """Author of the most recent CHANGES_REQUESTED review, if any."""
    for review in reversed(pr.get("reviews") or []):
        if review.get("state") == "CHANGES_REQUESTED":
            author = (review.get("author") or {}).get("login")
            return str(author or "")
    return ""


def _parse_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def age_days(updated_at: str, now: datetime) -> float | None:
    parsed = _parse_time(updated_at)
    if parsed is None:
        return None
    return max(0.0, (now - parsed).total_seconds() / 86400)


def classify(pr: dict, watcher=None) -> str:
    """Map one PR to a status. Paused watchers always win."""
    if watcher is not None and watcher.paused:
        return PAUSED
    if pr.get("isDraft"):
        return DRAFT
    counts = check_counts(pr.get("statusCheckRollup"))
    if counts["fail"]:
        return NEEDS_ATTENTION
    if pr.get("reviewDecision") == "CHANGES_REQUESTED":
        return NEEDS_ATTENTION
    if pr.get("mergeable") == "CONFLICTING" or pr.get("mergeStateStatus") == "DIRTY":
        return NEEDS_ATTENTION
    if pr.get("mergeStateStatus") == "CLEAN" and counts["pending"] == 0:
        return MERGEABLE
    return WAITING
