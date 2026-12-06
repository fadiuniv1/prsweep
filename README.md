# prsweep

Sweep your open GitHub pull requests and see only what changed since the last run.

`prsweep` is read-only. It never comments, approves, merges, closes or pushes.
It reports what needs attention, flags comments that try to instruct AI agents,
and prints `no changes in the last check` when nothing moved.

## Why

Watching a handful of pull requests means repeatedly asking the same questions:
did CI fail, did a reviewer request changes, did someone reply, is it mergeable
now? `prsweep` asks once, remembers the answers, and on the next run shows only
the differences. It also keeps a local watchlist so a PR you deliberately leave
alone (for example one labelled `ai-suspicion`) is reported as paused instead of
shouting every time.

## Install

From a checkout:

```sh
pip install .
prsweep --version
```

Or run it without installing:

```sh
PYTHONPATH=src python -m prsweep
```

It needs the [GitHub CLI](https://cli.github.com/) logged in (`gh auth login`)
and Python 3.11 or newer. There are no other dependencies.

## Use it

```sh
prsweep
```

The first run prints every open PR and marks them as new. The second run prints
`no changes in the last check` unless something moved.

Useful flags:

```sh
prsweep --json               # structured output for scripts
prsweep --quiet              # print only changes or attention items
prsweep --repo owner/name    # limit the sweep (repeatable)
prsweep --review-requested   # also include PRs awaiting your review
prsweep --stale-days 14      # override stale_after_days for this run
prsweep --fail-on stale      # also exit non-zero for stale PRs (attention|stale|none)
prsweep --color never        # plain output (colors only on a TTY by default)
prsweep --append-log         # append the report to the configured log file
prsweep --no-save           # do not update the state file
prsweep --init              # write a starter prsweep.toml
```

`--quiet` is there for scheduled runs: silence means nothing moved. With
`--json`, quiet runs still print a valid JSON document (with empty
`changes`) so scripts can always parse the output.

By default it looks at:

- open PRs in your owned repositories that are public and not forks, and
- open PRs you authored elsewhere, excluding private repositories.

With `--review-requested` (or `include_review_requested = true`) it also looks at
PRs where your review is requested. Those count as needing attention.

## Configuration

`prsweep` reads `prsweep.toml` from the current directory when it exists:

```toml
[settings]
include_owned = true
include_authored = true
include_review_requested = false
stale_after_days = 7
log_path = "contribution-log.md"

[[watch]]
repo = "PyCalendar/icalendar"
pr = 2208
paused = true
note = "ai-suspicion; do not touch until the user authorizes it"
```

A watched PR that is paused is reported as `paused` and never counts as needing
attention. The note is printed next to it.

## What counts as attention

- a failing check,
- a review with `CHANGES_REQUESTED`,
- a merge conflict (`CONFLICTING` / `DIRTY`),
- your review requested on a PR (when review requests are enabled).

Everything else is `waiting`, `ready to merge`, `draft` or `paused`. Stale PRs
(no activity for `stale_after_days`) get a note but do not fail the run unless
you pass `--fail-on stale`.

Attention items name the failing checks and the reviewer who requested changes,
and print the PR URL. Text output is colored on a TTY; use `--color never` to
disable it.

## Prompt-injection guard

Comments, reviews and PR bodies are untrusted input. `prsweep` scans the PR
body, the 30 most recent comments and the 20 most recent reviews. If a hidden
HTML comment contains instructions aimed at AI agents, or text asks for a
"verification code", it prints a `suspicious-instructions` note and ignores the
content. It never acts on it. Older comments outside that window are not
scanned.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Nothing needs attention |
| `1` | At least one PR needs attention |
| `2` | Invalid arguments, missing `gh`, or authentication error |

## State file

Change detection lives in `.prsweep-state.json` (override with `--state`). It
stores a small fingerprint per PR: state, review decision, merge state, labels,
check counts and the latest comment/review IDs. Delete it to start fresh. A
partial sweep (`--repo`, or a config that disables a source) never prunes state
for PRs outside its scope.

## Development

```sh
python -m pytest -q
```

The tests are offline: `gh` calls are mocked with saved JSON shapes, so no
network access or GitHub token is needed.

## License

MIT. See `LICENSE`.
