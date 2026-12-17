"""Replay a real npm dist-tag and its untouched tarball through GenLayer Direct Mode.

No wallet is required. The script downloads the authoritative `latest` record and
its tarball over HTTPS, verifies the declared integrity locally, then feeds the
same bytes through the contract and its captured validator.
"""
from pathlib import Path
import base64
import hashlib
import json
import re
import requests
from gltest.direct import VMContext, create_address, deploy_contract

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "npm_tag_integrity_gate.py"
ENDPOINT = "https://registry.npmjs.org/is-number/latest"
vm = VMContext()
vm.check_pickling = True


def get(url):
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return response


def feed(record, body, tarball):
    vm.clear_mocks()
    vm.mock_web("^" + re.escape(ENDPOINT) + "$", {"status": 200, "body": record.content})
    vm.mock_web("^" + re.escape(tarball) + "$", {"status": 200, "body": body})


record = get(ENDPOINT)
doc = record.json()
version = doc["version"]
tarball = doc["dist"]["tarball"]
body = get(tarball).content
assert len(body) <= 350_000
assert "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode() == doc["dist"]["integrity"]
assert hashlib.sha1(body).hexdigest() == doc["dist"]["shasum"]

with vm.activate(), vm.prank(create_address("npm-replay-owner")):
    c = deploy_contract(CONTRACT, vm, "is-number", "latest", 20)
    feed(record, body, tarball)
    first = c.evaluate(version)
    assert vm.run_validator() is True
    first_decision = json.loads(first)["decision"]
    assert first_decision["admitted"] and first_decision["bytes_verified"]
    assert c.current() == first

    # A fresh consensus round observes the same published tag. The proposal is
    # newer than the active pin but is not what the tag points to, so the gate
    # records a policy rejection while keeping the first pin active.
    feed(record, body, tarball)
    proposed = f"{version.split('.')[0]}.{int(version.split('.')[1]) + 1}.0"
    second = c.evaluate(proposed)
    assert vm.run_validator() is True
    second_decision = json.loads(second)["decision"]
    assert second_decision["reasons"] == ["dist_tag_mismatch"]
    assert second_decision["selected"] == {}
    assert c.current() == first and c.evaluation(2) == second

receipts = [json.loads(first), json.loads(second)]
out = ROOT / "evidence" / "replay_output.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipts, indent=2))
