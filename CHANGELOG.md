# Changelog

## Unreleased

### Fixed

- A negative `stale_after_days` in `prsweep.toml` is rejected instead of
  marking every pull request stale.

## 0.2.0 - 2026-12-06

### Added

- `--quiet` prints nothing when there are no changes and nothing needs
  attention, which keeps scheduled runs silent.
- `--review-requested` (or `include_review_requested = true`) also sweeps pull
  requests where your review is requested. Those are marked `review requested
  from you` and count as needing attention.
- `--stale-days N` overrides `stale_after_days` for a single run.
- `--fail-on attention|stale|none` controls what makes the exit code non-zero.
- `--color auto|always|never` colorizes text output on a TTY.
- Attention reports name the failing checks, the reviewer who requested
  changes, and the PR URL.

### Changed

- The sweep now uses one GraphQL request instead of one `gh` call per
  repository, so runtime does not grow with the number of repos.
- Truncated result sets (more than 100 repos, 20 PRs per repo, or 100 search
  results) print a warning instead of silently dropping data.

## 0.1.0 - 2026-12-06

- Initial release: read-only sweep of owned public repos and authored PRs,
  per-PR fingerprints with `no changes in the last check`, a paused watchlist,
  prompt-injection flagging, JSON output, and optional Markdown logging.
