from prsweep import gh


def test_private_and_fork_repos_are_excluded(monkeypatch):
    monkeypatch.setattr(
        gh,
        "_json",
        lambda args, timeout=60: [
            {"nameWithOwner": "me/public", "isPrivate": False, "isFork": False},
            {"nameWithOwner": "me/private", "isPrivate": True, "isFork": False},
            {"nameWithOwner": "me/fork", "isPrivate": False, "isFork": True},
        ],
    )
    assert gh.owned_public_repos("me") == [
        {"nameWithOwner": "me/public", "isPrivate": False, "isFork": False}
    ]


def test_repo_is_private_reads_the_api_flag(monkeypatch):
    monkeypatch.setattr(gh, "_run", lambda args, timeout=60: "true\n")
    assert gh.repo_is_private("me/secret") is True
    monkeypatch.setattr(gh, "_run", lambda args, timeout=60: "false\n")
    assert gh.repo_is_private("me/public") is False
