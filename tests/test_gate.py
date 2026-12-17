from pathlib import Path
import base64
import hashlib
import json
import re
import pytest
from gltest.direct import VMContext, create_address, deploy_contract

SRC = Path(__file__).resolve().parents[1] / "contracts" / "npm_tag_integrity_gate.py"
OWNER = create_address("npm-owner")
OTHER = create_address("npm-other")
BODY = b"npm-gate-body-v7\x00\xff"


def dump(v) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def fixture(version="7.0.0", body=BODY):
    url = f"https://registry.npmjs.org/is-number/-/is-number-{version}.tgz"
    doc = {
        "name": "is-number",
        "version": version,
        "_id": f"is-number@{version}",
        "dist": {
            "tarball": url,
            "integrity": "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode(),
            "shasum": hashlib.sha1(body).hexdigest(),
            "signatures": [{"keyid": "SHA256:test"}],
        },
        "engines": {"node": ">=0.12.0"},
        "time": {"created": "2020-01-01T00:00:00.000Z"},
    }
    return doc, {url: body}


def feed(vm, doc, blobs, package="is-number", tag="latest"):
    vm.clear_mocks()
    endpoint = f"https://registry.npmjs.org/{package}/{tag}"
    vm.mock_web("^" + re.escape(endpoint) + "$", {"status": 200, "body": dump(doc)})
    for url, body in blobs.items():
        vm.mock_web("^" + re.escape(url) + "$", {"status": 200, "body": body})


@pytest.fixture
def node():
    vm = VMContext()
    vm.check_pickling = True
    with vm.activate(), vm.prank(OWNER):
        yield vm, deploy_contract(SRC, vm, "is-number", "latest", 20)


def test_good_then_deprecated_does_not_activate(node):
    vm, c = node
    feed(vm, *fixture())
    first = c.evaluate("7.0.0")
    decision = json.loads(first)["decision"]
    assert decision["admitted"] and decision["bytes_verified"]
    assert decision["engine"] == ">=0.12"
    assert decision["selected"]["size"] == len(BODY)
    assert c.current() == first and c.evaluation(1) == first
    doc, blobs = fixture("7.0.1")
    doc["deprecated"] = "Use a maintained release"
    feed(vm, doc, blobs)
    second = json.loads(c.evaluate("7.0.1"))
    assert second["previous_active_version"] == "7.0.0"
    assert second["decision"]["reasons"] == ["deprecated_release"]
    assert not second["decision"]["admitted"] and not second["decision"]["bytes_verified"]
    assert c.current() == first and json.loads(c.evaluation(2)) == second


def test_valid_upgrade_replaces_active_keeps_old_receipt(node):
    vm, c = node
    feed(vm, *fixture())
    first = c.evaluate("7.0.0")
    feed(vm, *fixture("7.0.1"))
    second = c.evaluate("7.0.1")
    assert c.current() == second and second != first and c.evaluation(1) == first
    assert json.loads(second)["previous_active_version"] == "7.0.0"


def test_dist_tag_mismatch_is_auditable(node):
    vm, c = node
    doc, blobs = fixture("7.0.1")
    feed(vm, doc, {})
    result = json.loads(c.evaluate("7.0.0"))["decision"]
    assert result["tag_version"] == "7.0.1"
    assert result["reasons"] == ["dist_tag_mismatch"]
    assert result["selected"] == {} and not result["admitted"]
    assert c.current() == ""
    assert vm.run_validator() is True


@pytest.mark.parametrize("expression,reasons,normalized", [
    (">=21", ["engine_not_satisfied"], ">=21.0"),
    ("^20", ["unsupported_engine_declaration"], ""),
    (">=18 <21", [], ">=18.0,<21.0"),
    (">=18.17.0", [], ">=18.17"),
])
def test_engine_policy_is_bounded_and_decidable(node, expression, reasons, normalized):
    vm, c = node
    doc, blobs = fixture()
    doc["engines"] = {"node": expression}
    feed(vm, doc, blobs)
    result = json.loads(c.evaluate("7.0.0"))["decision"]
    assert result["reasons"] == reasons and result["engine"] == normalized
    if reasons:
        assert not result["admitted"] and c.current() == ""


def test_missing_engine_is_recorded_not_guessed(node):
    vm, c = node
    doc, blobs = fixture()
    del doc["engines"]
    feed(vm, doc, blobs)
    result = json.loads(c.evaluate("7.0.0"))["decision"]
    assert result["reasons"] == ["unsupported_engine_declaration"]
    assert c.current() == ""


@pytest.mark.parametrize("bad", ["7.0.0?x=1", "../x", "7.0", "07.0.0", "7.0.0-rc.1", "7.0.0+build"])
def test_bad_versions_do_not_leave_receipt(node, bad):
    vm, c = node
    with vm.expect_revert("stable version"):
        c.evaluate(bad)
    assert c.evaluation(1) == ""


def test_owner_and_monotonic_version(node):
    vm, c = node
    with vm.prank(OTHER), vm.expect_revert("Only the gate owner"):
        c.evaluate("7.0.0")
    feed(vm, *fixture())
    c.evaluate("7.0.0")
    for bad in ("7.0.0", "6.99.99"):
        with vm.expect_revert("newer"):
            c.evaluate(bad)
    assert c.evaluation(2) == ""


@pytest.mark.parametrize("bad", ["bytes", "bad_integrity", "bad_shasum", "noncanonical_url", "wrong_name", "duplicate_key", "oversized"])
def test_invalid_upstream_blocks_atomic_state(node, bad):
    vm, c = node
    doc, blobs = fixture()
    url = doc["dist"]["tarball"]
    if bad == "bytes":
        blobs[url] = b"X" + BODY[1:]
    if bad == "bad_integrity":
        doc["dist"]["integrity"] = "sha512-!" + "a" * 85 + "=="
    if bad == "bad_shasum":
        doc["dist"]["shasum"] = "!" + "a" * 39
    if bad == "noncanonical_url":
        new = url.replace("registry.npmjs.org", "example.test", 1)
        doc["dist"]["tarball"] = new
        blobs = {new: BODY}
    if bad == "wrong_name":
        doc["name"] = "other-package"
    if bad == "oversized":
        blobs[url] = b"x" * 2_097_153
    feed(vm, doc, blobs)
    if bad == "duplicate_key":
        vm.clear_mocks()
        body = dump(doc)[:-1] + ',"version":"7.0.1"}'
        vm.mock_web("^" + re.escape("https://registry.npmjs.org/is-number/latest") + "$", {"status": 200, "body": body})
    with vm.expect_revert():
        c.evaluate("7.0.0")
    assert c.current() == "" and c.evaluation(1) == ""


def test_validator_checks_material_fields_and_ignores_noise(node):
    vm, c = node
    doc, blobs = fixture()
    feed(vm, doc, blobs)
    first = json.loads(c.evaluate("7.0.0"))["decision"]
    doc["time"] = {"irrelevant": True}
    doc["dist"]["signatures"] = []
    reordered = {k: doc[k] for k in reversed(list(doc.keys()))}
    feed(vm, reordered, blobs)
    assert vm.run_validator() is True

    bad = json.loads(dump(first))
    bad["admitted"] = False
    assert vm.run_validator(leader_result=dump(bad)) is False
    bad = json.loads(dump(first))
    bad["selected"]["integrity"] = "sha512-" + "A" * 86 + "=="
    assert vm.run_validator(leader_result=dump(bad)) is False
    bad = json.loads(dump(first))
    bad["selected"]["size"] += 1
    assert vm.run_validator(leader_result=dump(bad)) is False
    bad = json.loads(dump(first))
    bad["engine"] = ">=99.0"
    assert vm.run_validator(leader_result=dump(bad)) is False

    blobs[next(iter(blobs))] = b"X" + BODY[1:]
    feed(vm, reordered, blobs)
    assert vm.run_validator() is False


def test_validator_cannot_claim_a_tag_mismatch_is_admitted(node):
    vm, c = node
    doc, _ = fixture("7.0.1")
    feed(vm, doc, {})
    c.evaluate("7.0.0")
    bad = {"pkg": "is-number", "version": "7.0.0", "tag": "latest", "node_major": 20,
           "tag_version": "7.0.1", "engine": "", "selected": {}, "bytes_verified": False,
           "reasons": [], "admitted": True}
    assert vm.run_validator(leader_result=dump(bad)) is False


def test_scoped_package_uses_basename_in_canonical_tarball():
    vm = VMContext()
    vm.check_pickling = True
    owner = create_address("npm-scoped-owner")
    with vm.activate(), vm.prank(owner):
        c = deploy_contract(SRC, vm, "@scope/pkg", "beta", 20)
        url = "https://registry.npmjs.org/@scope/pkg/-/pkg-1.0.0.tgz"
        body = b"scoped-body"
        doc = {
            "name": "@scope/pkg",
            "version": "1.0.0",
            "dist": {
                "tarball": url,
                "integrity": "sha512-" + base64.b64encode(hashlib.sha512(body).digest()).decode(),
                "shasum": hashlib.sha1(body).hexdigest(),
            },
            "engines": {"node": ">=18"},
        }
        feed(vm, doc, {url: body}, package="@scope/pkg", tag="beta")
        result = json.loads(c.evaluate("1.0.0"))["decision"]
        assert result["admitted"] and result["bytes_verified"]
        assert result["selected"]["tarball"] == url


def test_deployment_policy_is_immutable(node):
    vm, c = node
    policy = json.loads(c.policy())
    assert policy["package"] == "is-number" and policy["tag"] == "latest"
    assert policy["node_major"] == 20
    assert policy["owner"].lower() == "0x" + bytes(OWNER).hex()


def test_empty_deploy_args_use_default_policy():
    vm = VMContext()
    vm.check_pickling = True
    owner = create_address("npm-default-owner")
    with vm.activate(), vm.prank(owner):
        c = deploy_contract(SRC, vm, "", "", 0)
        policy = json.loads(c.policy())
        assert policy["package"] == "is-number" and policy["tag"] == "latest"
        assert policy["node_major"] == 20
        feed(vm, *fixture())
        result = json.loads(c.evaluate("7.0.0"))["decision"]
        assert result["admitted"] and result["bytes_verified"]
        assert policy["owner"].lower() == "0x" + bytes(owner).hex()


def test_no_deploy_args_use_default_policy():
    vm = VMContext()
    vm.check_pickling = True
    owner = create_address("npm-noargs-owner")
    with vm.activate(), vm.prank(owner):
        c = deploy_contract(SRC, vm)
        policy = json.loads(c.policy())
        assert policy["package"] == "is-number" and policy["tag"] == "latest"
        assert policy["node_major"] == 20
        feed(vm, *fixture())
        assert json.loads(c.evaluate("7.0.0"))["decision"]["admitted"] is True
