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


def receipt(adapter, entry, outcome):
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
    pin = entry["commit"]
    if re.fullmatch(r"[0-9a-f]{40}", pin) is None:
        raise ValueError("adapter requires a full commit pin")
    actual = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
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
    return receipt(adapter, entry, "PASS" if result.returncode == 0 else "FAIL")


def main():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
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
