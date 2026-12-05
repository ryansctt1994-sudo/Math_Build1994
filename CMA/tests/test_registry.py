"""Regression checks for the non-authorizing registry boundary."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cma.__main__ import (
    REGISTRY, canonical, digest, load_registry, receipt, run_adapter,
    validate_registry, verify,
)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = load_registry(REGISTRY)
        self.adapter = "sacredgeocore"

    def test_benign_receipt(self):
        body = receipt(self.adapter, self.registry[self.adapter], "PASS")
        self.assertEqual(body["authorization"], "HOLD")
        self.assertEqual(verify(canonical(body), self.registry)["authorization"], "HOLD")

    def test_authority_dimension_refused_before_execution(self):
        entry = {**self.registry[self.adapter], "dimension": "authorization"}
        with self.assertRaises(ValueError):
            receipt(self.adapter, entry, "PASS")
        with patch("cma.__main__.subprocess.check_output") as run:
            with self.assertRaises(ValueError):
                run_adapter(self.adapter, entry, Path("."))
            run.assert_not_called()

    def test_resealed_forged_authority_refused(self):
        registry = copy.deepcopy(self.registry)
        body = receipt(self.adapter, registry[self.adapter], "PASS")
        registry[self.adapter]["dimension"] = "authorization"
        body.pop("sha256")
        body["reproducibility"] = "NOT_ASSESSED"
        body["authorization"] = "PASS"
        body["sha256"] = digest(body)
        with self.assertRaises(ValueError):
            verify(canonical(body), registry)

    def test_malformed_registry_entries(self):
        for field, value in (
            ("commit", "main"), ("claim", "\n"), ("argv", "python3"),
            ("argv", [False]), ("argv", []), ("dimension", []),
            ("repository", "file:///tmp/repo"), ("authority", "GRANTED"),
        ):
            with self.subTest(field=field, value=value):
                registry = copy.deepcopy(self.registry)
                registry[self.adapter][field] = value
                with self.assertRaises(ValueError):
                    validate_registry(registry)

    def test_invalid_outcomes(self):
        for value in (True, None, [], "GRANTED", "NOT_ASSESSED"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                receipt(self.adapter, self.registry[self.adapter], value)

    def test_duplicate_registry_key(self):
        entry = json.dumps(self.registry[self.adapter])
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "registry.json"
            file.write_text('{"sacredgeocore":'+entry+',"sacredgeocore":'+entry+'}')
            with self.assertRaisesRegex(ValueError, "duplicate field"):
                load_registry(file)

    def test_bad_registry_cli_returns_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "registry.json"
            file.write_text('{"invalid":{}}')
            with patch("cma.__main__.REGISTRY", file):
                from cma.__main__ import main
                self.assertEqual(main(), 2)


if __name__ == "__main__":
    unittest.main()
