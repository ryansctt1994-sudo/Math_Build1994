import json
import unittest

from cma.__main__ import LIMIT, REGISTRY, canonical, verify


class AssuranceTests(unittest.TestCase):
    registry = json.loads(REGISTRY.read_text())
    vectors = json.loads((REGISTRY.parent.parent / "contracts" / "vectors.json").read_text())

    def test_shared_vectors(self):
        for vector in self.vectors:
            with self.subTest(name=vector["name"]):
                raw = canonical(vector["receipt"])
                if vector["valid"]:
                    self.assertEqual(verify(raw, self.registry), {
                        "integrity": "PASS",
                        "correctness": "NOT_ASSESSED",
                        "reproducibility": "NOT_ASSESSED",
                        "authorization": "HOLD",
                    })
                else:
                    with self.assertRaises(ValueError):
                        verify(raw, self.registry)

    def test_duplicate_fields(self):
        raw = canonical(self.vectors[0]["receipt"])
        with self.assertRaisesRegex(ValueError, "duplicate field"):
            verify(b'{"authorization":"HOLD",' + raw[1:], self.registry)

    def test_size_limit(self):
        with self.assertRaisesRegex(ValueError, "size limit"):
            verify(b" " * (LIMIT + 1), self.registry)
