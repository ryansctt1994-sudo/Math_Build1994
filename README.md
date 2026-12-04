# CMA · Computational Mathematics & Assurance

CMA brings research repositories together through versioned contracts and adapters. The Assurance Kernel ships a small model-independent reference verifier, a pinned registry, and shared conformance vectors. SacredGeoCore and ATOM Trail retain their own implementations, histories and qualification processes.

## Run locally

Requires Python 3.12+ and Git. The ATOM adapter also needs Bun. Use a trusted local checkout at the exact commit listed in the registry. The adapters run upstream code with the caller's permissions. Run them in an isolated environment when the source or toolchain requires isolation.

```sh
python3 -m unittest discover -s tests -v
python3 -m cma run sacredgeocore /path/to/SacredGeoCore > receipt.json
python3 -m cma verify receipt.json
python3 -m cma run atom-trail /path/to/reson8-Labs
```

The runner exports tracked files from the pinned commit to a temporary directory and runs the registered upstream command. It writes deterministic JSON to stdout and forwards command output to stderr. Exit codes are 0 for a successful operation, 1 for a completed adapter check that failed, and 2 for invalid input or an execution error. CLI receipt verification checks integrity and contract conformance. Establishing the underlying result requires rerunning the adapter.

## Scope

| Property | What the first version establishes |
| --- | --- |
| Integrity | Digest and schema consistency |
| Correctness | The ATOM regression command ran successfully at its pinned revision |
| Reproducibility | The SacredGeoCore verifier byte-compared committed and regenerated receipts at its pinned revision |
| Authorization | HOLD for every result |

The initial pins point to the draft PR commits used in local checks. Pin changes require reviewing the upstream diff and rerunning the adapter. Dependencies identify source revisions, and local Python and Bun versions remain environment inputs.

Claim policies beyond the registered claims, Lean verification, authenticated provenance, independent reproduction, and authorization state transitions remain future work. The geometric engine, theorem discovery, observatory and DREAMS orchestration can build on the contract when those components are qualified.

[Assurance contract](contracts/assurance-v1.md) · [Adapter registry](adapters/registry.json)
