# Local verification — npm Tag Integrity Gate

Date: 17 December 2026. No wallet was used; all checks ran locally in GenLayer Direct Mode.

## Environment

- Python 3.12.10, `genlayer-test==0.30.2`, `genlayer-py==0.19.2`, `cloudpickle==3.1.3`
- `GENVM_VERSION=v0.6.0-rc19` (the SDK bundle used by the reference genre of contracts)
- Contract source SHA-256: `aac9e0c5c01461dd29928170f283b8ba6cb8777eafd0942c35bebe0f3f05200e`

## Tests

`python -m pytest -q` → **28 passed, 0 failed**.

Coverage includes:

- happy-path admission with byte-level SHA-512/SHA-1 verification;
- valid upgrade replaces the active pin while preserving the earlier receipt;
- dist-tag mismatch recorded as an auditable policy rejection;
- bounded engine expressions (satisfied, unsatisfied, unsupported, missing);
- stable-version input validation and owner-only, monotone proposals;
- upstream failures that revert atomically: wrong bytes, bad integrity, bad shasum, noncanonical URL, identity mismatch, duplicate JSON keys, oversized tarball;
- validator equivalence: accepts irrelevant fields and key reordering, rejects changed admission flag, digest, size, engine, tampered bytes, or a false admission of a tag mismatch;
- scoped npm package names and immutable deployment policy;
- bare, empty (`""`, `""`, `0`) and omitted constructor arguments resolving to the documented default policy (`is-number`, `latest`, Node 20).

The contract was loaded and executed by GenVM v0.6.0-rc19 during every test; no AST-level restriction was encountered.

## Live replay

`python scripts/replay_npm.py` fetched the real npm `is-number` `latest` record and its tarball over HTTPS, verified the declared integrity locally, and replayed both through the same contract and captured validator. Both validators agreed.

1. Evaluation #1 for `7.0.0`: `admitted: true`, `bytes_verified: true`, 3,730 tarball bytes matched both declared hashes. Version became active.
2. Evaluation #2 for `7.1.0`: `admitted: false`, `reasons: ["dist_tag_mismatch"]`, no artifact selected. Active pin stayed at `7.0.0`; receipt was recorded.

Full output: `evidence/replay_output.json`; machine-readable summary: `verification.json`.

## Studio Dev status

This build has **not** been deployed to Studio Dev, because submission-time credentials were unavailable in this environment. On-chain transaction hashes should be appended here after deployment under Full Consensus; the local Direct Mode suite and the live npm replay above are the evidence provided with the contribution.
