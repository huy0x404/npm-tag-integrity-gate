# Studio deployment — constructor arguments

Earlier deployments with `{"args":["","",0]}` failed because the constructor rejected empty values. The current contract now treats empty/omitted arguments as "use the default policy" (`is-number`, `latest`, Node 20), so that input deploys successfully. Explicit values are still validated; use them when you want a different policy. Paste the **current** source from `contracts/npm_tag_integrity_gate.py` — the earlier transactions used an older source with a different `PACKAGE` regex.

**How to read the explorer:** a deploy can be `FINALIZED` with `Consensus Result: Accepted` and still have `GenVM Result: ERROR` — that means validators agreed on an error, not that the contract was deployed. Only a `SUCCESS` GenVM result means the contract exists at the printed address. Decode the `calldata` in the Data tab to confirm the constructor arguments; `{"args":["","",0]}` decodes to `['', '', 0]` and is invalid.

Paste the source from `contracts/npm_tag_integrity_gate.py` unchanged. An edited `PACKAGE` regex (for example `[a-z0-9.*-]`) is not the reviewed version.

## Constructor

`__init__(package: str, tag: str, node_major: u256)`

| Position | Field | Example | Rules |
| --- | --- | --- | --- |
| 0 | `package` | `"is-number"` | lowercase npm name; optional `@scope/name`; max 120 chars |
| 1 | `tag` | `"latest"` | lowercase dist-tag, e.g. `latest`, `next`, `beta` |
| 2 | `node_major` | `20` | integer from 1 to 99 |

Valid deployment input (no trailing comma):

```json
{"args":["is-number","latest",20]}
```

If the Studio form requires strings for every argument, use `["is-number","latest","20"]`; the contract converts it with `int(node_major)`.

**If the deploy dialog asks for raw calldata instead of a JSON args field**, paste this exact base64 value (it encodes the three explicit arguments above):

```
DgRhcmdzHUxpcy1udW1iZXI0bGF0ZXN0oQE=
```

With the current contract, the old calldata `DgRhcmdzHQQEAQ==` (`{'args': ['', '', 0]}`) also deploys, but it selects the default policy instead of stating it explicitly. Prefer the explicit calldata above so the deployed policy is self-documenting. Keep the other deploy fields (`fee_value`, `salt_nonce`, `user_value`, `valid_until`) as they are; only replace the constructor payload.

## After deployment

1. Wait for the deployment transaction to finalize with `FINALIZED` / `SUCCESS`.
2. Call view `policy()` and confirm it returns `package`, `tag`, `node_major` and the owner address.
3. Call write `evaluate("7.0.0")` — the owner wallet must send it. Expect `admitted: true`, `bytes_verified: true`.
4. Call write `evaluate("7.1.0")` — expect `admitted: false`, `reasons: ["dist_tag_mismatch"]`, and `current()` unchanged.
5. Send the deployment and evaluation transaction hashes back so they can be recorded in `evidence/local-verification.md`.

The same flow works on Studio Dev (chain 61999). Each write spends a small amount of test GEN; use the faucet if the wallet has none.
