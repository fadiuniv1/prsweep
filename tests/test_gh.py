from prsweep import gh


def test_normalize_pr_flattens_connections():
    pr = {
        "labels": {"nodes": [{"name": "bug"}]},
        "comments": {"nodes": [{"id": "c1"}]},
        "reviews": {"nodes": [{"id": "r1"}]},
        "statusCheckRollup": {
            "contexts": {"nodes": [{"name": "ci", "conclusion": "SUCCESS"}]}
        },
    }
    normalized = gh._normalize_pr(pr)
    assert normalized["labels"] == [{"name": "bug"}]
    assert normalized["comments"] == [{"id": "c1"}]
    assert normalized["reviews"] == [{"id": "r1"}]
    assert normalized["statusCheckRollup"] == [{"name": "ci", "conclusion": "SUCCESS"}]


def test_normalize_pr_handles_missing_fields():
    normalized = gh._normalize_pr({"number": 1})
    assert normalized["labels"] == []
    assert normalized["comments"] == []
    assert normalized["reviews"] == []
    assert normalized["statusCheckRollup"] == []


def test_bulk_open_prs_splits_groups_and_warns(monkeypatch):
    data = {
        "viewer": {
            "repositories": {
                "pageInfo": {"hasNextPage": True},
                "nodes": [
                    {
                        "nameWithOwner": "me/demo",
                        "pullRequests": {
                            "pageInfo": {"hasNextPage": False},
                            "nodes": [{"number": 1, "labels": {"nodes": []}}],
                        },
                    }
                ],
            }
        },
        "authored": {
            "pageInfo": {"hasNextPage": False},
            "nodes": [
                {
                    "number": 2,
                    "repository": {"nameWithOwner": "other/repo", "isPrivate": False},
                }
            ],
        },
        "reviewRequested": {
            "pageInfo": {"hasNextPage": False},
            "nodes": [
                {
                    "number": 3,
                    "repository": {"nameWithOwner": "me/secret", "isPrivate": True},
                }
            ],
        },
    }
    monkeypatch.setattr(gh, "_graphql", lambda query: data)
    result = gh.bulk_open_prs("me", include_review_requested=True)
    assert [item["pr"]["number"] for item in result["owned"]] == [1]
    assert result["authored"][0]["repo"] == "other/repo"
    assert result["review_requested"][0]["private"] is True
    assert any("100 owned repositories" in warning for warning in result["warnings"])


def test_bulk_open_prs_skips_review_search_when_disabled(monkeypatch):
    seen = {}

    def fake(query):
        seen["query"] = query
        return {
            "viewer": {"repositories": {"pageInfo": {}, "nodes": []}},
            "authored": {"pageInfo": {}, "nodes": []},
        }

    monkeypatch.setattr(gh, "_graphql", fake)
    result = gh.bulk_open_prs("me", include_review_requested=False)
    assert result["review_requested"] == []
    assert "review-requested" not in seen["query"]
