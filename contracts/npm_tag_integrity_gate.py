# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""A consensus gate that pins an npm dist-tag to byte-verified, immutable content."""
import hashlib
import json
import re
import genlayer as gl
from genlayer import Address, u256
from genlayer.storage import TreeMap

MAX_META = 350_000
MAX_TARBALL = 2_097_152
DEFAULT_PACKAGE = "is-number"
DEFAULT_TAG = "latest"
DEFAULT_NODE_MAJOR = 20
PACKAGE = r"(?:@[a-z0-9][a-z0-9._-]{0,38}/)?[a-z0-9][a-z0-9._-]{0,100}"
TAG = r"[a-z][a-z0-9._-]{0,31}"
VERSION = r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}"
INTEGRITY = r"sha512-[A-Za-z0-9+/]{86}=="
SHASUM = r"[0-9a-f]{40}"
NUMBER = r"(?:0|[1-9][0-9]{0,2})"


def dump(v) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def version_number(value: str) -> tuple:
    if not re.fullmatch(VERSION, value):
        raise ValueError("Use a stable version X.Y.Z without leading zeros")
    return tuple(map(int, value.split(".")))


def b64(data: bytes) -> str:
    # Explicit SHA-512 digest to standard base64; avoids relying on an
    # unlisted stdlib module inside GenVM. A 64-byte digest is always 88 chars.
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    out = []
    for i in range(0, len(data), 3):
        chunk = data[i:i + 3]
        n = chunk[0] * 65536 + (chunk[1] if len(chunk) > 1 else 0) * 256 + (chunk[2] if len(chunk) > 2 else 0)
        out.append(alphabet[(n // 262144) % 64])
        out.append(alphabet[(n // 4096) % 64])
        out.append(alphabet[(n // 64) % 64] if len(chunk) > 1 else "=")
        out.append(alphabet[n % 64] if len(chunk) > 2 else "=")
    return "".join(out)


def read_exact(url: str, max_size: int) -> bytes:
    result = gl.nondet.web.get(url)
    data = result.body
    if result.status != 200 or not isinstance(data, bytes) or len(data) > max_size:
        raise ValueError("Source unavailable, non-200, or exceeds the byte limit")
    return data


def tag_url(package: str, tag: str) -> str:
    return f"https://registry.npmjs.org/{package}/{tag}"


def tarball_url(package: str, version: str) -> str:
    basename = package.split("/")[-1]
    return f"https://registry.npmjs.org/{package}/-/{basename}-{version}.tgz"


def version_pair(text: str):
    parts = text.split(".")
    if not 1 <= len(parts) <= 3:
        return None
    for part in parts:
        if not re.fullmatch(NUMBER, part):
            return None
    return (int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)


def engine_result(declared, node_major: int):
    # A deliberately small, decidable subset of npm engine expressions:
    # >=A[.B[.C]] with an optional exclusive upper bound, comma or space
    # separated. Unsupported expressions are a recorded policy rejection,
    # never a guess. Patch components are parsed but not part of the policy.
    if not isinstance(declared, str):
        return False, ""
    terms = declared.strip().replace(",", " ").split()
    if not 1 <= len(terms) <= 2 or not terms[0].startswith(">="):
        return False, ""
    lower = version_pair(terms[0][2:])
    if lower is None:
        return False, ""
    upper = None
    if len(terms) == 2:
        if not terms[1].startswith("<"):
            return False, ""
        upper = version_pair(terms[1][1:])
        if upper is None:
            return False, ""
    point = (node_major, 0)
    ok = point >= lower and (upper is None or point < upper)
    normalized = f">={lower[0]}.{lower[1]}"
    if upper is not None:
        normalized += f",<{upper[0]}.{upper[1]}"
    return ok, normalized


def verdict(doc, package: str, version: str, tag: str, node_major: int) -> dict:
    out = {
        "pkg": package,
        "version": version,
        "tag": tag,
        "node_major": node_major,
        "tag_version": "",
        "engine": "",
        "selected": {},
        "bytes_verified": False,
        "reasons": [],
        "admitted": False,
    }
    if not isinstance(doc, dict) or not isinstance(doc.get("name"), str) or not isinstance(doc.get("version"), str):
        raise ValueError("Invalid npm version record")
    if doc["name"] != package or len(doc["version"]) > 40:
        raise ValueError("Registry identity mismatch")
    observed = doc["version"]
    out["tag_version"] = observed
    if observed != version:
        out["reasons"].append("dist_tag_mismatch")
        return out

    if "deprecated" in doc and doc["deprecated"] not in ("", False, None):
        out["reasons"].append("deprecated_release")

    engines = doc.get("engines")
    if not isinstance(engines, dict):
        out["reasons"].append("unsupported_engine_declaration")
    else:
        ok, normalized = engine_result(engines.get("node"), node_major)
        out["engine"] = normalized
        if not ok:
            out["reasons"].append("engine_not_satisfied" if normalized else "unsupported_engine_declaration")

    dist = doc.get("dist")
    if not isinstance(dist, dict):
        raise ValueError("Missing distribution record")
    url = dist.get("tarball")
    integrity = dist.get("integrity")
    shasum = dist.get("shasum")
    if not isinstance(url, str) or url != tarball_url(package, version):
        raise ValueError("Noncanonical tarball URL")
    if not isinstance(integrity, str) or not re.fullmatch(INTEGRITY, integrity):
        raise ValueError("Invalid SHA-512 integrity")
    if not isinstance(shasum, str) or not re.fullmatch(SHASUM, shasum):
        raise ValueError("Invalid SHA-1 shasum")
    out["selected"] = {"tarball": url, "integrity": integrity, "shasum": shasum, "size": 0}
    if out["reasons"]:
        return out

    data = read_exact(url, MAX_TARBALL)
    if b64(hashlib.sha512(data).digest()) != integrity[7:] or hashlib.sha1(data).hexdigest() != shasum:
        raise ValueError("npm tarball bytes disagree with registry integrity")
    out["selected"]["size"] = len(data)
    out["bytes_verified"] = True
    out["admitted"] = True
    return out


def observe_release(package: str, version: str, tag: str, node_major: int) -> str:
    doc = json.loads(read_exact(tag_url(package, tag), MAX_META), object_pairs_hook=unique)
    return dump(verdict(doc, package, version, tag, node_major))


FIELDS = ["pkg", "version", "tag", "node_major", "tag_version", "engine", "selected", "bytes_verified", "reasons", "admitted"]


def equivalent(expected: str, proposed: str) -> bool:
    # Accepts irrelevant registry fields and JSON ordering because the verdict
    # is canonical. Rejects any material field, including archive size, digest,
    # tag target, engine decision, and the admission flag.
    try:
        a = json.loads(expected)
        b = json.loads(proposed)
    except Exception:
        return False
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    if sorted(a.keys()) != sorted(FIELDS) or sorted(b.keys()) != sorted(FIELDS):
        return False
    for key in FIELDS:
        if key == "selected":
            continue
        if a[key] != b[key]:
            return False
    sa, sb = a["selected"], b["selected"]
    if not isinstance(sa, dict) or not isinstance(sb, dict):
        return False
    if not sa or not sb:
        # Negative verdicts carry no selected artifact.
        return sa == sb
    if sorted(sa.keys()) != sorted(["tarball", "integrity", "shasum", "size"]):
        return False
    if sorted(sb.keys()) != sorted(sa.keys()):
        return False
    for key in sa:
        if sa[key] != sb[key]:
            return False
    return True


class NpmTagIntegrityGate(gl.contract.Contract):
    owner: Address
    package: str
    dist_tag: str
    node_major: u256
    active_version: str
    active_receipt: str
    attempts: u256
    evaluations: TreeMap[u256, str]

    def __init__(self, package: str = DEFAULT_PACKAGE, tag: str = DEFAULT_TAG, node_major: u256 = DEFAULT_NODE_MAJOR):
        # Empty/blank deployment arguments mean "use the documented defaults".
        # This keeps the reviewed example policy deployable from a bare Studio
        # form, while explicit values are still strictly validated.
        if package == "":
            package = DEFAULT_PACKAGE
        if tag == "":
            tag = DEFAULT_TAG
        if int(node_major) == 0:
            node_major = u256(DEFAULT_NODE_MAJOR)
        if len(package) > 120 or not re.fullmatch(PACKAGE, package):
            raise ValueError("Use a canonical lowercase npm package name")
        if not re.fullmatch(TAG, tag):
            raise ValueError("Use a lowercase npm dist-tag name")
        major = int(node_major)
        if not 0 < major <= 99:
            raise ValueError("Node major must be between 1 and 99")
        self.owner = gl.message.sender_address
        self.package = package
        self.dist_tag = tag
        self.node_major = node_major
        self.active_version = ""
        self.active_receipt = ""
        self.attempts = u256(0)

    @gl.public.view
    def policy(self) -> str:
        return dump({"package": self.package, "tag": self.dist_tag, "node_major": int(self.node_major), "owner": str(self.owner)})

    @gl.public.view
    def current(self) -> str:
        return self.active_receipt

    @gl.public.view
    def evaluation(self, number: u256) -> str:
        return self.evaluations.get(number, "")

    @gl.public.write
    def evaluate(self, version: str) -> str:
        if gl.message.sender_address != self.owner:
            raise ValueError("Only the gate owner may propose a release")
        nver = version_number(version)
        current = self.active_version
        if current and nver <= version_number(current):
            raise ValueError("Candidate must be newer than the active release")
        package = self.package
        tag = self.dist_tag
        major = int(self.node_major)

        def observe():
            return observe_release(package, version, tag, major)

        def validate(proposed: gl.vm.Result) -> bool:
            if not isinstance(proposed, gl.vm.Return) or type(proposed.calldata) is not str:
                return False
            try:
                return equivalent(observe(), proposed.calldata)
            except Exception:
                return False

        result = json.loads(gl.vm.run_nondet(observe, validate))
        number = u256(int(self.attempts) + 1)
        receipt = dump({"number": int(number), "previous_active_version": current, "decision": result})
        self.evaluations[number] = receipt
        self.attempts = number
        if result["admitted"]:
            self.active_version = version
            self.active_receipt = receipt
        return receipt
