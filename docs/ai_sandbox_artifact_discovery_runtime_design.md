# AI Sandbox Artifact Discovery Runtime Design

## Scope

This is docs/design-only.

The goal is to design a future artifact discovery runtime. This phase does not implement a scanner, does not read a real artifact directory, does not add a watcher, does not write a DB/index, does not connect a UI route, does not call a provider, does not enqueue review, and does not mutate canonical state.

## Prior Readiness Summary

Phase 22F concluded that the artifact discovery pipeline is ready for runtime design, not runtime implementation.

- contract ready.
- fixtures ready.
- discovery-to-browser adapter ready.
- discovery-derived static mock ready.
- visual/source smoke ready.
- runtime discovery still not proven.
- filesystem scan still no-go before design.

## Runtime Design Goals

- explicit source roots only.
- read-only discovery.
- `tmp_path`-first tests.
- safe relative path labels.
- path traversal rejection.
- allowlisted candidate file names/extensions.
- no source of truth claims.
- no DB/index persistence.
- no review enqueue.
- no canonical mutation.
- no provider/model/shim.
- no watcher in first version.

The runtime should produce discovery candidates, not authoritative artifacts. It should preserve the Phase 22 contract language: discovery-only, not-source-of-truth, not-authoritative, and fingerprint/ref-only wherever possible.

## Source Root Allowlist

Future runtime source root rules:

- root must be explicitly provided by the caller or test.
- root must be normalized/resolved before use.
- root cannot be a production DB path.
- root cannot be `data/coc_runner.db`.
- root cannot be a home/global system root.
- root cannot be a drive root.
- root cannot use path traversal.
- root can be `tmp_path` in tests.
- root metadata remains fingerprint-only.

The first runtime should reject ambiguous roots instead of guessing. It should not default to `build-artifacts/`, production data paths, user home directories, or drive roots.

## Candidate Discovery Rules

Future scanner recognition should be limited to:

- JSON artifacts.
- Markdown previews.
- HTML reports.
- visual smoke JSON/Markdown/PNG.
- replay/export package artifacts.
- review handoff package artifacts.
- skip reports.

Rules:

- no file content loading in the first implementation except minimal metadata if explicitly allowed later.
- first implementation should collect path labels, suffix, size, optional mtime label, and fingerprints from path metadata only if safe.
- no raw artifact body persisted.
- unknown files become UNKNOWN candidates or skipped warnings.
- no recursive unbounded scan.
- max depth / max files limits are required.

## Path Safety

Future runtime path safety must include:

- resolve root and candidate path.
- candidate must stay under the allowed root.
- reject symlink escape or document it as no-go until handled.
- reject absolute production paths as labels.
- labels must be relative.
- reject `..`.
- reject `data/coc_runner.db`.
- reject hidden/system dirs if needed.
- deterministic path fingerprint.

Relative labels are the only labels that should enter `AiSandboxArtifactPathCandidate`. A scanner may inspect a resolved candidate path to derive metadata, but it must never expose an absolute production path as the browser-facing label.

## Runtime Output Shape

Runtime should output:

- `AiSandboxArtifactDiscoveryResult`.
- source roots.
- path candidates.
- manifest candidates inferred from safe naming/grouping.
- summary with:
  - `no_db_read=True`.
  - `no_provider_call=True`.
  - `no_files_read` may remain true for metadata-only mode if no content bodies are read.
- not-authoritative.
- not-source-of-truth.
- discovery-only.

The output is a discovery summary, not a route response, not an app state mutation, and not a review handoff execution.

## Metadata / Content Policy

Runtime metadata policy:

- no raw provider body.
- no raw model output.
- no raw context.
- no session_json.
- no private notes.
- no secret markers.
- no review/action execution markers.
- no canonical progression wording.
- no behavior memory update.

Metadata should describe only safe refs, classifications, fingerprints, and high-level discovery status.

## Test Strategy

Future runtime tests should use `tmp_path` only:

- safe explicit root succeeds.
- missing root rejected.
- path traversal rejected.
- `data/coc_runner.db` rejected.
- symlink escape rejected or skipped with explicit no-go.
- remote path rejected.
- max depth enforced.
- max files enforced.
- candidates map to discovery contract.
- no DB/provider/review/table-loop imports.
- no file content body persisted.
- no artifact runtime loader beyond metadata.
- deterministic discovery result fingerprint.

Tests must not point at real `build-artifacts/`, production data paths, or the operator's global filesystem.

## First Runtime Implementation Boundary

Phase 23B, if implemented later, should be:

- `tmp_path`-only tests.
- explicit root only.
- shallow scan or bounded recursive scan.
- metadata-only.
- no DB/index.
- no watcher.
- no route integration.
- no production roots.
- no content body ingestion.
- no review enqueue.
- no canonical mutation.

## Go / No-Go

Go:

- proceed to Phase 23B artifact discovery runtime scaffold only after this design is accepted.
- scaffold must be read-only, explicit-root, `tmp_path`-tested, and metadata-only.

No-Go:

- no production artifact roots.
- no unbounded scan.
- no watcher.
- no DB/index persistence.
- no route integration.
- no artifact content ingestion.
- no provider/model startup.
- no review enqueue.
- no canonical mutation.

## Recommended Next Step

Next should be **Phase 23B: artifact discovery runtime scaffold with tmp_path-only tests**.

It must implement the smallest read-only explicit-root metadata scanner. It must not scan real build-artifacts or production paths.
