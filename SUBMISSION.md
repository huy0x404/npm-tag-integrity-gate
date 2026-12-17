# GenLayer contribution submission — ready to paste

**Contribution type:** Builder
**Category:** Intelligent Contracts
**Contribution date:** 17/12/2026
**Change type:** New contribution

## Title

npm Tag Integrity Gate — consensus-pinned npm dist-tag digests

## Notes / Description (paste below, under 1,000 characters)

Standalone GenLayer Intelligent Contract that turns a mutable npm dist-tag into an auditable, immutable version pin for build pipelines. The owner fixes a canonical package, one dist-tag and a Node major at deployment. `evaluate(version)` has the leader read npm's authoritative `/<package>/<tag>` record, reject duplicate JSON keys, check tag alignment, deprecation and a bounded engine-expression subset, then fetch the canonical tarball once and verify its SHA-512 and SHA-1 against declared integrity. Validators independently re-read the endpoints and recompute the full canonical verdict; equivalence ignores irrelevant metadata and key order but rejects a changed flag, tag target, engine decision, digest, size or bytes. Policy rejections become auditable receipts; inconsistent sources revert atomically with no receipt. Includes readable source, README, 26 Direct Mode tests, a live npm replay and verification.json. A pin gate, not a scanner or install guarantee.

## Evidence & Supporting Information — URL Link

https://github.com/huy0x404/npm-tag-integrity-gate

Suggested supporting note (if the form has a free-text field):

Public repository with full source, documentation and verification. `verification.json` records 26/26 passing Direct Mode tests under GenVM v0.6.0-rc19 and source SHA-256 `6b5e3acee534bf80094aa275636281b02b7e0fbc7aeca8cd6e9efa6d88a9a69c`. `evidence/replay_output.json` holds the two real npm receipts: release `is-number@7.0.0` admitted with byte-level verification, then a proposed `7.1.0` recorded as `dist_tag_mismatch` with the active pin preserved, both with validator agreement. `evidence/local-verification.md` documents the setup and honestly notes that Studio Dev on-chain evidence is still pending because no wallet was available at submission time.

## How to submit

1. Open the GenLayer contribution form and choose **Builder → Intelligent Contracts**.
2. Paste the title and description above.
3. Set the date to 17/12/2026 and choose change type **New contribution**.
4. Paste the repository URL in **Evidence & Supporting Information → URL Link** and add the supporting note.
5. Submit; add Studio Dev transaction hashes to `evidence/local-verification.md` later if requested.
