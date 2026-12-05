# CMA-ADV-001 v0.1

Historical-fixture conformance, first tranche ADV-001 through ADV-004. Imported from the locally tested CMA-ADV-001-v0.1 package; all four executable/contract file blob IDs are verified against the local originals. No historical archive, credentials or original Triad source is redistributed.

From this directory run `python -m unittest discover -s tests -v`. With the separately retained original Triad ZIP and its dependencies (cryptography and jsonschema) available, run `python runner.py /path/to/triad_rebuilt.zip`. Expected target exit is 1 (all four violations reproduced, all four benign controls succeed). Exit 0 is conformance, 1 is nonconformance, 2 is inconclusive or blocked. CI runs only harness unit tests; it does not have the original private fixture.

The runner loads only the exact hash-pinned historical ledger module and exercises synthetic events. It is not a sandbox, generic authorization engine, or external anchoring implementation. The checkpoint is locally retained. Rust parity and ADV-005 through ADV-012 remain open. Authorization HOLD; independent reproduction not assessed.
