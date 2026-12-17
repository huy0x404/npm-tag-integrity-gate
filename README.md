# npm Tag Integrity Gate

A standalone GenLayer Intelligent Contract that pins a JavaScript package version to an **immutable, byte-verified content digest** only after validators agree on a canonical verdict. It turns a mutable npm dist-tag (for example `latest`) into an auditable, monotone release pin for downstream build systems.

## Why this exists

A dist-tag is a mutable pointer: the tag you reviewed yesterday can point to different bytes today. Build pipelines that record only `package@latest` cannot reproduce a release. This contract records a **decision receipt** that binds:

- the tag that was observed,
- the exact version the tag resolved to,
- the canonical tarball URL,
- the declared SHA-512 integrity and SHA-1 shasum,
- the SHA-512 digest computed locally from the downloaded bytes, and
- the Node.js engine decision under a fixed policy.

A version becomes *active* only when every check passes and validators reproduce the same verdict. A policy rejection is recorded and auditable but never activates. An inconsistent or unavailable upstream source produces no receipt at all.

## GenLayer consensus

At deployment the owner fixes a canonical lowercase npm package name, one dist-tag, and a required Node.js major version. Empty or omitted constructor arguments resolve to the documented default policy (`is-number`, `latest`, Node 20); explicit values are strictly validated. For a proposed stable `X.Y.Z` version:

1. **Leader observation.** The leader reads `https://registry.npmjs.org/<package>/<tag>` — npm's authoritative dist-tag resolution endpoint — using bounded JSON with duplicate-key rejection. It checks registry identity, tag alignment, deprecation, a deliberately limited engine-expression subset, and canonical tarball URL / digest formats. If the policy checks pass, it downloads the tarball once and computes SHA-512 (base64) and SHA-1 over the bytes.
2. **Independent validation.** Each validator re-reads the same public endpoints, recomputes the entire canonical verdict (including negative reasons), and compares it with the leader's result. Nothing is taken from the leader's output except as a candidate. The equivalence function tolerates irrelevant registry fields and JSON key order, but rejects a changed admission flag, tag target, engine decision, digest, shasum, tarball URL, byte count, or reason list.
3. **One source, one authority.** Registry metadata and the npm CDN are operated by the same publisher, so this is not a claim of two independent attestations. The consensus guarantee is that all validators saw the same published artifact at the same round; the result is an observation, not a permanent truth about the package.

Both metadata and file host are constrained to npm's standard URLs. The contract never installs or executes package content.

## State and calls

| Call | Result |
| --- | --- |
| `policy()` | Immutable owner, canonical package, dist-tag and required Node major |
| `evaluate(version)` | Owner-only; observes a stable version newer than the active pin and records a complete verdict |
| `current()` | Latest admitted receipt, or empty string |
| `evaluation(number)` | An exact historic receipt, or empty string |

Eligibility is separate from activation. `dist_tag_mismatch`, `deprecated_release`, `engine_not_satisfied` and `unsupported_engine_declaration` are recorded reasons that never replace the working pin. Network failure, malformed metadata, noncanonical URLs, duplicate JSON keys, or bytes that disagree with the declared integrity cause an atomic revert with no receipt. The audit counter advances on every successful observation, including agreed policy rejections.

## Verdict shape

```json
{
  "pkg": "is-number",
  "version": "7.0.0",
  "tag": "latest",
  "node_major": 20,
  "tag_version": "7.0.0",
  "engine": ">=0.12",
  "selected": {
    "tarball": "https://registry.npmjs.org/is-number/-/is-number-7.0.0.tgz",
    "integrity": "sha512-...==",
    "shasum": "40 hex chars",
    "size": 1234
  },
  "bytes_verified": true,
  "reasons": [],
  "admitted": true
}
```

## Scope and bounds

This is a dist-tag-to-digest pin gate, **not** a vulnerability scanner, a full semver resolver, an install guarantee, or a supply-chain trust score. It supports stable `X.Y.Z` versions only, and engine expressions limited to `>=A`, `>=A,<B`, `>=A <B` with optional `.minor` / `.patch` components; anything else is rejected rather than guessed. Policy permits at most 350 KB of metadata and 2 MiB of tarball bytes, and accepts only npm's canonical registry host and archive path.

The policy's Node major comparison is intentionally coarse: patch-level engine differences do not change the decision, and the normalized engine field records only major and minor.

## Reproduce (no wallet required)

```
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:GENVM_VERSION="v0.6.0-rc19"; .\.venv\Scripts\python.exe -m pytest -q
$env:GENVM_VERSION="v0.6.0-rc19"; .\.venv\Scripts\python.exe scripts/replay_npm.py
```

On macOS/Linux use `python3.12 -m venv .venv`, `source .venv/bin/activate` and the same pytest / replay commands with a normal shell export.

The replay downloads a real npm release's metadata and tarball over HTTPS, verifies its integrity, and feeds them through the same Direct Mode contract and captured validator. The first evaluation of `is-number` at `latest` admits the release and verifies its bytes; a second proposal for a not-yet-released newer version is recorded as `dist_tag_mismatch` and leaves the active pin unchanged. Output is written to `evidence/replay_output.json`.

## Studio deployment

See [DEPLOY.md](DEPLOY.md) for the exact constructor arguments (`package`, `tag`, `node_major`) and the two example `evaluate` calls. Do not deploy with empty arguments — the constructor rejects them.

## Layout

- `contracts/npm_tag_integrity_gate.py` — the Intelligent Contract
- `tests/test_gate.py` — Direct Mode test suite (state transitions, failures, validator equivalence)
- `scripts/replay_npm.py` — live npm replay with no wallet
- `evidence/` — local verification and replay output
- `verification.json` — machine-readable verification record

[npm registry JSON API](https://github.com/npm/registry/blob/master/docs/REGISTRY-API.md) · [npm integrity field](https://github.com/npm/registry/blob/master/docs/responses/package-metadata.md) · [GenLayer Direct Mode](https://docs.genlayer.com/api-references/genlayer-test/direct)
