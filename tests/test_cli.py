import json

import pytest

from prsweep import cli, gh


@pytest.fixture
def fake_gh(monkeypatch, make_pr):
    state = {
        "prs": {"fadiuniv1/demo": [make_pr(number=7, title="Fix demo")]},
        "authored": [],
        "review_requested": [],
        "details": {},
        "private_repos": set(),
        "warnings": [],
    }

    def bulk(login, include_review_requested=False):
        owned = [
            {"repo": repo, "pr": pr, "private": False}
            for repo, prs in state["prs"].items()
            for pr in prs
        ]

        def group(items):
            return [
                {
                    "repo": item["repository"]["nameWithOwner"],
                    "pr": state["details"][
                        (item["repository"]["nameWithOwner"], item["number"])
                    ],
                    "private": item["repository"]["nameWithOwner"].lower()
                    in state["private_repos"],
                }
                for item in items
            ]

        return {
            "owned": owned,
            "authored": group(state["authored"]),
            "review_requested": group(state["review_requested"])
            if include_review_requested
            else [],
            "warnings": state["warnings"],
        }

    monkeypatch.setattr(gh, "current_login", lambda: "fadiuniv1")
    monkeypatch.setattr(gh, "bulk_open_prs", bulk)
    return state


def _config(tmp_path, extra=""):
    path = tmp_path / "prsweep.toml"
    path.write_text("[settings]\ninclude_authored = false\n" + extra, encoding="utf-8")
    return path


def test_second_run_reports_no_changes(tmp_path, fake_gh, capsys):
    args = [
        "--config",
        str(_config(tmp_path)),
        "--state",
        str(tmp_path / "state.json"),
    ]
    assert cli.main(args) == 0
    first = capsys.readouterr().out
    assert "new since the last check" in first

    assert cli.main(args) == 0
    second = capsys.readouterr().out
    assert "no changes in the last check" in second


def test_attention_sets_exit_code(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["prs"]["fadiuniv1/demo"] = [
        make_pr(number=8, checks=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
    ]
    code = cli.main(
        ["--config", str(_config(tmp_path)), "--state", str(tmp_path / "state.json")]
    )
    assert code == 1
    assert "needs attention" in capsys.readouterr().out


def test_paused_watcher_is_reported(tmp_path, fake_gh, capsys):
    extra = '\n[[watch]]\nrepo = "fadiuniv1/demo"\npr = 7\npaused = true\nnote = "waiting on maintainer"\n'
    code = cli.main(
        [
            "--config",
            str(_config(tmp_path, extra)),
            "--state",
            str(tmp_path / "state.json"),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "paused" in out
    assert "waiting on maintainer" in out


def test_json_output(tmp_path, fake_gh, capsys):
    cli.main(
        [
            "--config",
            str(_config(tmp_path)),
            "--state",
            str(tmp_path / "state.json"),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["results"][0]["number"] == 7
    assert payload["results"][0]["repo"] == "fadiuniv1/demo"


def test_authored_pr_details_are_fetched(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["authored"] = [
        {
            "number": 5,
            "title": "External",
            "url": "https://example/5",
            "repository": {"nameWithOwner": "other/repo"},
        }
    ]
    fake_gh["details"][("other/repo", 5)] = make_pr(number=5, title="External")
    path = tmp_path / "prsweep.toml"
    path.write_text("[settings]\ninclude_owned = false\n", encoding="utf-8")
    cli.main(["--config", str(path), "--state", str(tmp_path / "state.json")])
    assert "other/repo#5" in capsys.readouterr().out


def test_authored_private_repo_is_skipped(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["authored"] = [
        {
            "number": 5,
            "title": "Private",
            "url": "https://example/5",
            "repository": {"nameWithOwner": "me/private"},
        }
    ]
    fake_gh["details"][("me/private", 5)] = make_pr(number=5, title="Private")
    fake_gh["private_repos"].add("me/private")
    path = tmp_path / "prsweep.toml"
    path.write_text("[settings]\ninclude_owned = false\n", encoding="utf-8")
    cli.main(["--config", str(path), "--state", str(tmp_path / "state.json")])
    assert "me/private#5" not in capsys.readouterr().out


def test_partial_sweep_keeps_unrelated_state(tmp_path, fake_gh):
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "version": 1,
                "prs": {"other/repo#3": {"title": "Elsewhere", "review": "APPROVED"}},
            }
        ),
        encoding="utf-8",
    )
    cli.main(
        [
            "--config",
            str(_config(tmp_path)),
            "--state",
            str(state_path),
            "--repo",
            "fadiuniv1/demo",
        ]
    )
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert "other/repo#3" in saved["prs"]
    assert "fadiuniv1/demo#7" in saved["prs"]


def test_init_writes_template_and_refuses_overwrite(tmp_path, capsys):
    target = tmp_path / "prsweep.toml"
    assert cli.main(["--init", str(target)]) == 0
    assert target.read_text(encoding="utf-8").startswith("# prsweep configuration")
    assert cli.main(["--init", str(target)]) == 2
    assert "already exists" in capsys.readouterr().err


def test_append_log(tmp_path, fake_gh):
    log = tmp_path / "log.md"
    config = tmp_path / "prsweep.toml"
    config.write_text(
        "[settings]\ninclude_authored = false\nlog_path = \"" + log.as_posix() + "\"\n",
        encoding="utf-8",
    )
    cli.main(
        [
            "--config",
            str(config),
            "--state",
            str(tmp_path / "state.json"),
            "--append-log",
        ]
    )
    text = log.read_text(encoding="utf-8")
    assert "### prsweep" in text
    assert "fadiuniv1/demo#7" in text
    assert "no changes in the last check" not in text  # first run has changes


def test_no_save_leaves_state_untouched(tmp_path, fake_gh):
    state_path = tmp_path / "state.json"
    cli.main(
        [
            "--config",
            str(_config(tmp_path)),
            "--state",
            str(state_path),
            "--no-save",
        ]
    )
    assert not state_path.exists()


def test_quiet_prints_nothing_when_unchanged(tmp_path, fake_gh, capsys):
    args = [
        "--config",
        str(_config(tmp_path)),
        "--state",
        str(tmp_path / "state.json"),
        "--quiet",
    ]
    assert cli.main(args) == 0
    assert "new since the last check" in capsys.readouterr().out

    assert cli.main(args) == 0
    assert capsys.readouterr().out == ""


def test_quiet_json_still_prints_valid_json_when_unchanged(tmp_path, fake_gh, capsys):
    import json

    args = [
        "--config",
        str(_config(tmp_path)),
        "--state",
        str(tmp_path / "state.json"),
        "--quiet",
        "--json",
    ]
    assert cli.main(args) == 0
    capsys.readouterr()

    assert cli.main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["changes"] == []


def test_quiet_still_prints_attention(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["prs"]["fadiuniv1/demo"] = [
        make_pr(number=8, checks=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
    ]
    code = cli.main(
        [
            "--config",
            str(_config(tmp_path)),
            "--state",
            str(tmp_path / "state.json"),
            "--quiet",
        ]
    )
    assert code == 1
    assert "needs attention" in capsys.readouterr().out


def test_stale_days_override(tmp_path, fake_gh, capsys, make_pr):
    from datetime import datetime, timedelta, timezone

    updated = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat().replace(
        "+00:00", "Z"
    )
    fake_gh["prs"]["fadiuniv1/demo"] = [make_pr(number=7, updated=updated)]
    base = [
        "--config",
        str(_config(tmp_path)),
        "--state",
        str(tmp_path / "state.json"),
        "--no-save",
    ]
    cli.main(base)
    assert "stale" not in capsys.readouterr().out

    cli.main(base + ["--stale-days", "1"])
    assert "stale: no activity for 2 days" in capsys.readouterr().out


def test_negative_stale_days_is_rejected(tmp_path, fake_gh, capsys):
    assert cli.main(["--stale-days", "-1"]) == 2
    assert "cannot be negative" in capsys.readouterr().err


def test_review_requested_pr_is_attention(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["review_requested"] = [
        {
            "number": 9,
            "title": "Review me",
            "url": "https://example/9",
            "repository": {"nameWithOwner": "other/repo"},
        }
    ]
    fake_gh["details"][("other/repo", 9)] = make_pr(number=9, title="Review me")
    path = tmp_path / "prsweep.toml"
    path.write_text(
        "[settings]\ninclude_owned = false\ninclude_authored = false\ninclude_review_requested = true\n",
        encoding="utf-8",
    )
    code = cli.main(["--config", str(path), "--state", str(tmp_path / "state.json")])
    assert code == 1
    out = capsys.readouterr().out
    assert "other/repo#9" in out
    assert "review requested from you" in out


def test_failing_check_name_and_url_are_shown(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["prs"]["fadiuniv1/demo"] = [
        make_pr(
            number=8,
            checks=[
                {
                    "status": "COMPLETED",
                    "conclusion": "FAILURE",
                    "name": "test (windows-latest, 3.13)",
                }
            ],
            url="https://github.com/fadiuniv1/demo/pull/8",
        )
    ]
    code = cli.main(
        ["--config", str(_config(tmp_path)), "--state", str(tmp_path / "state.json")]
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "failed checks: test (windows-latest, 3.13)" in out
    assert "https://github.com/fadiuniv1/demo/pull/8" in out


def test_changes_requested_author_is_shown(tmp_path, fake_gh, capsys, make_pr):
    fake_gh["prs"]["fadiuniv1/demo"] = [
        make_pr(
            number=8,
            review="CHANGES_REQUESTED",
            reviews=[{"state": "CHANGES_REQUESTED", "author": {"login": "reviewer"}}],
        )
    ]
    cli.main(["--config", str(_config(tmp_path)), "--state", str(tmp_path / "state.json")])
    assert "changes requested by @reviewer" in capsys.readouterr().out


def test_color_flag(tmp_path, fake_gh, capsys):
    base = ["--config", str(_config(tmp_path)), "--state", str(tmp_path / "state.json")]
    cli.main(base + ["--color", "always"])
    assert "\x1b[" in capsys.readouterr().out

    cli.main(base + ["--color", "never"])
    assert "\x1b[" not in capsys.readouterr().out


def test_fail_on_none_suppresses_exit_code(tmp_path, fake_gh, make_pr):
    fake_gh["prs"]["fadiuniv1/demo"] = [
        make_pr(number=8, checks=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
    ]
    assert (
        cli.main(
            [
                "--config",
                str(_config(tmp_path)),
                "--state",
                str(tmp_path / "state.json"),
                "--fail-on",
                "none",
            ]
        )
        == 0
    )


def test_fail_on_stale(tmp_path, fake_gh, make_pr):
    fake_gh["prs"]["fadiuniv1/demo"] = [
        make_pr(number=8, updated="2020-01-01T00:00:00Z")
    ]
    base = [
        "--config",
        str(_config(tmp_path)),
        "--state",
        str(tmp_path / "state.json"),
        "--no-save",
    ]
    assert cli.main(base) == 0
    assert cli.main(base + ["--fail-on", "stale"]) == 1


def test_warnings_are_printed(tmp_path, fake_gh, capsys):
    fake_gh["warnings"] = [
        "authored search: more than 100 results; only the first 100 were checked"
    ]
    cli.main(["--config", str(_config(tmp_path)), "--state", str(tmp_path / "state.json")])
    assert "warning: authored search" in capsys.readouterr().out
