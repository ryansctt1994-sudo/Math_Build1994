# CMA Assurance Kernel v1

A receipt has exactly seven string fields before sealing:

| Field | Value |
| --- | --- |
| version | `cma-assurance/1` |
| adapter | Registry key |
| commit | The adapter's pinned Git commit, 40 lowercase hex digits |
| claim | The exact claim in the registry |
| correctness | PASS, FAIL, or NOT_ASSESSED |
| reproducibility | PASS, FAIL, or NOT_ASSESSED |
| authorization | HOLD |

An adapter assesses only its registered dimension. Its other dimension is NOT_ASSESSED. Successful process exit yields PASS, nonzero exit yields FAIL, and an unavailable tool, wrong pin or timeout yields no receipt. There is no authorization transition in v1.

Compute SHA-256 over the body serialized as compact JSON with keys sorted lexicographically and ASCII output, without a trailing newline. Registered keys and values are printable ASCII. Escape JSON quotes and backslashes, but leave slashes unescaped. Checksums are lowercase hex. Add the checksum as the eighth field, `sha256`. Reject duplicate fields, unknown fields, nonstring values, mismatched digests, claims or revisions outside the registry, and receipts above 16,384 bytes.

Successful receipt inspection reports integrity PASS and both scientific dimensions as NOT_ASSESSED. A digest establishes internal consistency. A party can recompute a digest over a fabricated PASS, so a portable receipt needs a trusted rerun or an authenticated attestation to establish the underlying result. V1 implements local reruns and has no signer or authorization authority.

A SacredGeoCore rerun checks committed receipt reproduction under the upstream verifier. An ATOM run checks the upstream test-evidence regression suite. Neither adapter establishes a broader scientific claim or independent-party replication.

`vectors.json` provides language-neutral verification fixtures. The Python suite consumes them directly. Additional implementations can consume the same file and compare verdicts.
