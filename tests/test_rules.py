from datetime import datetime, timezone

import pytest

from prsweep.config import Watcher
from prsweep.rules import (
    DRAFT,
    MERGEABLE,
    NEEDS_ATTENTION,
    PAUSED,
    WAITING,
    age_days,
    check_counts,
    classify,
    failing_checks,
    format_checks,
    last_changes_requested,
)


def test_check_counts_mixed_shapes():
    counts = check_counts(
        [
            {"status": "COMPLETED", "conclusion": "SUCCESS"},
            {"status": "COMPLETED", "conclusion": "FAILURE"},
            {"status": "IN_PROGRESS", "conclusion": None},
            {"state": "SUCCESS"},
            {"status": "COMPLETED", "conclusion": "SKIPPED"},
        ]
    )
    assert counts == {
        "pass": 2,
        "fail": 1,
        "pending": 1,
        "skipping": 1,
        "other": 0,
        "total": 5,
    }


def test_format_checks_empty():
    assert format_checks(check_counts([])) == "no checks"


def test_failed_check_needs_attention(make_pr):
    pr = make_pr(checks=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
    assert classify(pr) == NEEDS_ATTENTION


def test_changes_requested_needs_attention(make_pr):
    assert classify(make_pr(review="CHANGES_REQUESTED")) == NEEDS_ATTENTION


def test_conflict_needs_attention(make_pr):
    pr = make_pr(mergeable="CONFLICTING", merge_state="DIRTY")
    assert classify(pr) == NEEDS_ATTENTION


def test_clean_pr_is_mergeable(make_pr):
    pr = make_pr(checks=[{"status": "COMPLETED", "conclusion": "SUCCESS"}])
    assert classify(pr) == MERGEABLE


def test_pending_review_waits(make_pr):
    pr = make_pr(review="REVIEW_REQUIRED", merge_state="BLOCKED")
    assert classify(pr) == WAITING


def test_draft(make_pr):
    assert classify(make_pr(draft=True)) == DRAFT


def test_paused_watcher_wins(make_pr):
    watcher = Watcher(repo="a/b", pr=1, paused=True)
    pr = make_pr(checks=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
    assert classify(pr, watcher) == PAUSED


def test_age_days():
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    assert age_days("2026-12-05T00:00:00Z", now) == pytest.approx(1.0)
    assert age_days("", now) is None
    assert age_days("not a date", now) is None


def test_failing_checks_lists_names():
    rollup = [
        {"status": "COMPLETED", "conclusion": "FAILURE", "name": "test (windows)"},
        {"status": "COMPLETED", "conclusion": "SUCCESS", "name": "lint"},
        {"state": "ERROR", "context": "ci/status"},
    ]
    assert failing_checks(rollup) == ["test (windows)", "ci/status"]


def test_last_changes_requested():
    pr = {
        "reviews": [
            {"state": "APPROVED", "author": {"login": "a"}},
            {"state": "CHANGES_REQUESTED", "author": {"login": "b"}},
            {"state": "COMMENTED", "author": {"login": "c"}},
        ]
    }
    assert last_changes_requested(pr) == "b"
    assert last_changes_requested({"reviews": []}) == ""
