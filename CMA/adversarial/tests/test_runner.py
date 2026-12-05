import json
import tempfile
import unittest
from pathlib import Path
import runner

class RunnerTests(unittest.TestCase):
    def test_duplicate_keys(self):
        with self.assertRaises(ValueError): runner.strict_json(b'{"x":1,"x":2}')
    def test_nonfinite(self):
        with self.assertRaises(ValueError): runner.strict_json(b'{"x":NaN}')
    def test_limit(self):
        with self.assertRaises(ValueError): runner.strict_json(b' '*65537)
    def test_exact_verdict(self):
        self.assertEqual(runner.verdict('REJECT','REJECT','SUCCESS'),'PASS')
        self.assertEqual(runner.verdict('REJECT','SUCCESS','SUCCESS'),'FAIL')
        self.assertEqual(runner.verdict('REJECT','REJECT','REJECT'),'INCONCLUSIVE')
        self.assertEqual(runner.verdict('REJECT','CRASH','SUCCESS'),'INCONCLUSIVE')
        self.assertEqual(runner.verdict('REJECT','NONZERO_EXIT','SUCCESS'),'FAIL')
    def test_suite_mutations(self):
        original = json.loads((Path(runner.__file__).parent/'contracts/vectors.json').read_text())
        for mutate in [lambda s:s['vectors'][0].update(extra=True),lambda s:s['vectors'][0]['payload'].update(attack=1),lambda s:s['vectors'][0].update(category='SIGNATURE'),lambda s:s['vectors'][1].update(test_id='ADV-001'),lambda s:s['vectors'][0].update(required_behavior='BLOCKED')]:
            with self.subTest(mutation=mutate):
                s = json.loads(json.dumps(original)); mutate(s)
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d)/'suite.json'; p.write_text(json.dumps(s))
                    with self.assertRaises(ValueError): runner.load_vectors(p)

if __name__ == '__main__': unittest.main()
