#!/usr/bin/env bash
# GitHub-hosted Linux x86-64 bootstrap. Do not modify the tracked Lean pins.
set -euo pipefail
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]]
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
curl --proto '=https' --tlsv1.2 --fail --silent --show-error --location \
  https://github.com/leanprover/elan/releases/download/v4.5.0/elan-x86_64-unknown-linux-gnu.tar.gz \
  --output "$work/elan.tar.gz"
printf '%s  %s\n' '797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4' "$work/elan.tar.gz" | sha256sum --check --strict
tar -xzf "$work/elan.tar.gz" -C "$work"
"$work/elan-init" -y --default-toolchain none --no-modify-path
export PATH="$HOME/.elan/bin:$PATH"
printf '%s\n' "$HOME/.elan/bin" >> "$GITHUB_PATH"
lean --version
lake --version
# Verification consumes the committed lock; dependency updates are separate reviewable changes.
git ls-files --error-unmatch lake-manifest.json >/dev/null
test -s lake-manifest.json
git diff --exit-code HEAD -- lean-toolchain lakefile.lean lake-manifest.json
python3 - <<'PY'
import json
import re
from pathlib import Path

manifest = json.loads(Path("lake-manifest.json").read_text())
packages = manifest["packages"]
assert isinstance(packages, list) and packages, "missing dependency packages"
matches = [p for p in packages if p.get("name") == "mathlib"]
assert len(matches) == 1, "expected exactly one Mathlib dependency"
mathlib = matches[0]
assert mathlib.get("url", "").removesuffix(".git") == "https://github.com/leanprover-community/mathlib4", "Mathlib origin drift"
assert mathlib.get("rev") == "d568c8c09630de097a046763c17b9ea99f95f950", "Mathlib revision drift"
for p in packages:
    assert p.get("type") == "git" and re.fullmatch(r"[0-9a-f]{40}", p.get("rev", "")), "unlocked dependency"
PY
sha256sum lake-manifest.json
# Publish the resolved dependency graph in the job log for later lock review.
cat lake-manifest.json
