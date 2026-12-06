import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture
def make_pr():
    def _make_pr(
        number=1,
        title="Fix a thing",
        state="OPEN",
        review="",
        mergeable="MERGEABLE",
        merge_state="CLEAN",
        checks=None,
        labels=None,
        draft=False,
        updated="2026-12-06T10:00:00Z",
        body="",
        comments=None,
        reviews=None,
        url=None,
    ):
        return {
            "number": number,
            "title": title,
            "state": state,
            "url": url or f"https://github.com/fadiuniv1/demo/pull/{number}",
            "isDraft": draft,
            "body": body,
            "labels": labels or [],
            "reviewDecision": review,
            "mergeable": mergeable,
            "mergeStateStatus": merge_state,
            "statusCheckRollup": checks or [],
            "latestReviews": [],
            "reviews": reviews or [],
            "comments": comments or [],
            "updatedAt": updated,
            "headRepositoryOwner": {"login": "fadiuniv1"},
            "isCrossRepository": False,
            "baseRefName": "main",
        }

    return _make_pr
