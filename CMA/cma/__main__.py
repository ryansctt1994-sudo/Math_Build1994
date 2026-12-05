"""CMA assurance reference CLI."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent.parent / "adapters" / "registry.json"
RESULT_FIELDS = {"version", "adapter", "commit", "claim", "correctness",
                 "reproducibility", "authorization"}
LIMIT = 16_384


def canonical(record):
    return json.dumps(record, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(record):
    return hashlib.sha256(canonical(record)).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field: {key}")
        result[key] = value
    return result


REGISTRY_LIMIT = 65_536
ENTRY_FIELDS = {"repository", "commit", "claim", "dimension", "argv"}
DIMENSIONS = {"correctness", "reproducibility"}


def ascii_text(value, maximum):
    return (type(value) is str and 0 < len(value) <= maximum
            and all(32 <= ord(char) <= 126 for char in value))


def validate_entry(adapter, entry):
    if not ascii_text(adapter, 80) or re.fullmatch(r"[a-z][a-z0-9-]*", adapter) is None:
        raise ValueError("invalid adapter identifier")
    if type(entry) is not dict or set(entry) != ENTRY_FIELDS:
        raise ValueError("unexpected registry entry fields")
    repo = entry["repository"]
    if (not ascii_text(repo, 512)
            or re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
            is None):
        raise ValueError("invalid registry repository")
    pin = entry["commit"]
    if not ascii_text(pin, 40) or re.fullmatch(r"[0-9a-f]{40}", pin) is None:
        raise ValueError("adapter requires a full commit pin")
    if not ascii_text(entry["claim"], 1024):
        raise ValueError("invalid registry claim")
    dimension = entry["dimension"]
    if type(dimension) is not str or dimension not in DIMENSIONS:
        raise ValueError("adapter may assess correctness or reproducibility only")
    argv = entry["argv"]
    if (type(argv) is not list or not 1 <= len(argv) <= 32
            or not all(ascii_text(arg, 2048) for arg in argv)):
        raise ValueError("invalid registry command")


def validate_registry(registry):
    if type(registry) is not dict or not 1 <= len(registry) <= 64:
        raise ValueError("invalid registry")
    for adapter, entry in registry.items():
        validate_entry(adapter, entry)
    return registry


def load_registry(path):
    with path.open("rb") as stream:
        raw = stream.read(REGISTRY_LIMIT + 1)
    if len(raw) > REGISTRY_LIMIT:
        raise ValueError("registry exceeds size limit")
    return validate_registry(json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object))


def receipt(adapter, entry, outcome):
    validate_entry(adapter, entry)
    if type(outcome) is not str or outcome not in {"PASS", "FAIL"}:
        raise ValueError("invalid assessment outcome")
    body = {
        "version": "cma-assurance/1",
        "adapter": adapter,
        "commit": entry["commit"],
        "claim": entry["claim"],
        "correctness": "NOT_ASSESSED",
        "reproducibility": "NOT_ASSESSED",
        "authorization": "HOLD",
    }
    body[entry["dimension"]] = outcome
    return {**body, "sha256": digest(body)}


def verify(raw, registry):
    validate_registry(registry)
    if len(raw) > LIMIT:
        raise ValueError("receipt exceeds size limit")
    record = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(record, dict) or record.keys() != RESULT_FIELDS | {"sha256"}:
        raise ValueError("unexpected receipt fields")
    if any(type(value) is not str for value in record.values()):
        raise ValueError("receipt fields must be strings")
    body = {key: value for key, value in record.items() if key != "sha256"}
    if digest(body) != record["sha256"]:
        raise ValueError("receipt digest mismatch")
    entry = registry.get(body["adapter"])
    if entry is None:
        raise ValueError("unknown adapter")
    outcome = body[entry["dimension"]]
    if outcome not in {"PASS", "FAIL"} or record != receipt(body["adapter"], entry, outcome):
        raise ValueError("receipt exceeds the pinned adapter's claim or authority")
    return {"integrity": "PASS", "correctness": "NOT_ASSESSED",
            "reproducibility": "NOT_ASSESSED", "authorization": "HOLD"}


def run_adapter(adapter, entry, checkout):
    validate_entry(adapter, entry)
    pin = entry["commit"]
    actual = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(checkout), "rev-parse",
         "--verify", "HEAD^{commit}"],
        text=True, timeout=10,
    ).strip()
    if actual != pin:
        raise ValueError(f"pin mismatch: expected {pin}, got {actual}")
    with tempfile.TemporaryDirectory() as directory:
        # Export tracked content from the pinned object, excluding worktree edits.
        archive = Path(directory) / "snapshot.tar"
        tree = Path(directory) / "source"
        tree.mkdir()
        subprocess.run(["git", "--no-replace-objects", "-C", str(checkout),
                        "archive", "-o", str(archive), pin],
                       check=True, timeout=30)
        with tarfile.open(archive) as snapshot:
            snapshot.extractall(tree, filter="data")
        result = subprocess.run(entry["argv"], cwd=tree, stdout=sys.stderr, timeout=120)
    if result.returncode < 0:
        raise ValueError("adapter terminated by signal; no assessment receipt")
    return receipt(adapter, entry, "PASS" if result.returncode == 0 else "FAIL")


def main():
    try:
        registry = load_registry(REGISTRY)
    except (OSError, ValueError, RecursionError) as error:
        print(f"cma: registry refused: {error}", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="execute a trusted pinned adapter locally")
    run.add_argument("adapter", choices=sorted(registry))
    run.add_argument("checkout", type=Path)
    inspect = commands.add_parser("verify", help="verify receipt structure and integrity")
    inspect.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            with args.receipt.open("rb") as stream:
                result = verify(stream.read(LIMIT + 1), registry)
            code = 0
        else:
            entry = registry[args.adapter]
            result = run_adapter(args.adapter, entry, args.checkout.resolve())
            code = int(result[entry["dimension"]] != "PASS")
        print(canonical(result).decode("ascii"))
        return code
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError,
            tarfile.TarError) as error:
        print(f"cma: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
