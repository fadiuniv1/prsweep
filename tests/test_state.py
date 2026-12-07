from prsweep.state import atomic_write_text, diff, load, pr_key, save, snapshot


def test_missing_state_is_empty(tmp_path):
    assert load(tmp_path / "missing.json")["prs"] == {}


def test_corrupt_state_is_ignored(tmp_path, capsys):
    path = tmp_path / "state.json"
    path.write_text("not json", encoding="utf-8")
    assert load(path)["prs"] == {}
    err = capsys.readouterr().err
    assert "warning" in err
    assert "state.json" in err


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "state.json"
    data = {"a/b#1": {"title": "T", "review": "APPROVED"}}
    save(path, data)
    assert load(path)["prs"] == data
    # Atomic write leaves no temp files behind.
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


def test_atomic_write_text_round_trip(tmp_path):
    path = tmp_path / "log.md"
    atomic_write_text(path, "one\n")
    atomic_write_text(path, "one\ntwo\n")
    assert path.read_text(encoding="utf-8") == "one\ntwo\n"
    assert [p.name for p in tmp_path.iterdir()] == ["log.md"]


def test_diff_reports_field_changes():
    old = {"review": "APPROVED", "comment": "1", "checks": "1p/0f/0q/0s"}
    new = {"review": "CHANGES_REQUESTED", "comment": "2", "checks": "1p/0f/0q/0s"}
    changes = diff(old, new)
    assert "review: APPROVED -> CHANGES_REQUESTED" in changes
    assert "latest comment changed" in changes
    assert not any(change.startswith("checks") for change in changes)


def test_pr_key_ignores_case():
    assert pr_key("Owner/Repo", 3) == pr_key("owner/repo", 3)


def test_snapshot_captures_latest_activity(make_pr):
    pr = make_pr(comments=[{"id": "c1"}, {"id": "c2"}], reviews=[{"id": "r1"}])
    snap = snapshot(
        pr,
        {"pass": 2, "fail": 0, "pending": 0, "skipping": 1, "other": 0, "total": 3},
    )
    assert snap["comment"] == "c2"
    assert snap["review_id"] == "r1"
    assert snap["checks"] == "2p/0f/0q/1s"
