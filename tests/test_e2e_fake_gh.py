"""End-to-end test with a fake `gh` executable shim.

Runs the real `python -m prsweep` CLI in a subprocess against a fake
`gh` executable on PATH that returns canned GraphQL data. No network,
no GitHub token, no real GitHub. Temp HOME + temp state.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"

PR_NODE = {
    "number": 1,
    "title": "Fix a thing",
    "url": "https://github.com/me/demo/pull/1",
    "state": "OPEN",
    "isDraft": False,
    "body": "",
    "reviewDecision": "",
    "mergeable": "MERGEABLE",
    "mergeStateStatus": "CLEAN",
    "updatedAt": "2026-12-06T10:00:00Z",
    "baseRefName": "main",
    "isCrossRepository": False,
    "headRepositoryOwner": {"login": "me"},
    "labels": {"nodes": []},
    "comments": {"nodes": []},
    "reviews": {"nodes": []},
    "statusCheckRollup": {
        "contexts": {
            "nodes": [
                {"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": "FAILURE"},
            ]
        }
    },
}

PAYLOAD = {
    "data": {
        "viewer": {
            "login": "me",
            "repositories": {
                "pageInfo": {"hasNextPage": False},
                "nodes": [
                    {
                        "nameWithOwner": "me/demo",
                        "pullRequests": {"pageInfo": {"hasNextPage": False}, "nodes": [PR_NODE]},
                    }
                ],
            },
        },
        "authored": {"pageInfo": {"hasNextPage": False}, "nodes": []},
    }
}

FAKE_GH = r"""
import json, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
args = sys.argv[1:]
if args[:2] == ["api", "user"]:
    print("me")
elif args[:2] == ["api", "graphql"]:
    print((here / "fake_gh_payload.json").read_text(encoding="utf-8"))
else:
    print("{}")
"""


def _write_fake_gh(bindir: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    (bindir / "fake_gh_payload.json").write_text(json.dumps(PAYLOAD), encoding="utf-8")
    (bindir / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
    if os.name == "nt":
        (bindir / "gh.cmd").write_text(f'@"{sys.executable}" "%~dp0fake_gh.py" %*\r\n', encoding="utf-8")
    else:
        shim = bindir / "gh"
        shim.write_text(f"#!{sys.executable}\n" + FAKE_GH, encoding="utf-8")
        shim.chmod(0o755)


def _run(tmp_path: Path, *extra: str, args_config: Path | None = None) -> subprocess.CompletedProcess:
    bindir = tmp_path / "bin"
    if not bindir.exists():
        _write_fake_gh(bindir)
    env = dict(os.environ)
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("GITHUB_TOKEN", None)
    return subprocess.run(
        [sys.executable, "-m", "prsweep", *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=tmp_path, timeout=60, check=False,
    )


def test_sweep_silence_and_json_and_bad_config(tmp_path):
    home = tmp_path / "home"; home.mkdir()
    config = tmp_path / "prsweep.toml"
    config.write_text("[settings]\ninclude_authored = false\n", encoding="utf-8")
    state = tmp_path / "state.json"

    base = ["--config", str(config), "--state", str(state)]

    first = _run(tmp_path, *base, "--repo", "me/demo")
    assert first.returncode == 1, first.stderr  # PR needs attention (failing check)
    assert "new since the last check" in first.stdout
    assert "Fix a thing" in first.stdout

    second = _run(tmp_path, *base, "--repo", "me/demo")
    assert second.returncode == 1
    assert "no changes in the last check" in second.stdout

    quiet_json = _run(tmp_path, *base, "--repo", "me/demo", "--quiet", "--json")
    payload = json.loads(quiet_json.stdout)
    assert payload["changes"] == []

    bad_config = tmp_path / "bad.toml"
    bad_config.write_text("this is = [not toml", encoding="utf-8")
    broken = _run(tmp_path, "--config", str(bad_config), "--state", str(state))
    assert broken.returncode == 2
    assert "invalid config" in broken.stderr
    assert "Traceback" not in broken.stderr
