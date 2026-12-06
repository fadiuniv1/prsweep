# Changelog

## 0.2.0 - 2026-12-06

### Added

- `--quiet` prints nothing when there are no changes and nothing needs
  attention, which keeps scheduled runs silent.
- `--review-requested` (or `include_review_requested = true`) also sweeps pull
  requests where your review is requested. Those are marked `review requested
  from you` and count as needing attention.
- `--stale-days N` overrides `stale_after_days` for a single run.

### Changed

- Repository privacy lookups are cached per run, so a repo is queried once.

## 0.1.0 - 2026-12-06

- Initial release: read-only sweep of owned public repos and authored PRs,
  per-PR fingerprints with `no changes in the last check`, a paused watchlist,
  prompt-injection flagging, JSON output, and optional Markdown logging.
