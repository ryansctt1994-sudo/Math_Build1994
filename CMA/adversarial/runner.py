"""Local fixture runner. Not an isolation boundary or authorization engine."""
import argparse
import hashlib
import importlib.util
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

VERSION = 'cma-adversarial/0.1'
LIMIT = 65536
PIN = '353549e5b1c1814e1f838a3551911ff068041731015767ae5aacb4e56017ab60'
FIXTURES = {'ADV-001': ('signature', 'reviewer-key-binding'),
            'ADV-002': ('ledger', 'checkpoint-truncation'),
            'ADV-003': ('payload', 'reserved-status'),
            'ADV-004': ('state', 'terminal-id-reuse')}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def strict_json(raw):
    if len(raw) > LIMIT:
        raise ValueError('input too large')
    def invalid_constant(value):
        raise ValueError('nonfinite JSON constant: ' + value)
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique,
                      parse_constant=invalid_constant)


def load_vectors(path):
    with path.open('rb') as stream:
        suite = strict_json(stream.read(LIMIT + 1))
    if type(suite) is not dict or set(suite) != {'schema_version','vectors'} or suite['schema_version'] != VERSION:
        raise ValueError('invalid suite envelope')
    vectors = suite['vectors']
    if type(vectors) is not list or len(vectors) != len(FIXTURES):
        raise ValueError('suite must contain all four fixtures')
    seen = set()
    for v in vectors:
        if type(v) is not dict or set(v) != {'test_id','category','adversarial_condition','required_behavior','payload'}:
            raise ValueError('invalid vector fields')
        tid = v['test_id']
        if type(tid) is not str or tid not in FIXTURES or tid in seen:
            raise ValueError('unknown or duplicate test ID')
        seen.add(tid)
        category, fixture = FIXTURES[tid]
        if v['category'] != category or v['required_behavior'] != 'REJECT':
            raise ValueError('fixture contract mismatch')
        if type(v['adversarial_condition']) is not str or not 1 <= len(v['adversarial_condition']) <= 512:
            raise ValueError('invalid condition')
        payload = v['payload']
        if type(payload) is not dict or set(payload) != {'fixture','attack'} or payload['fixture'] != fixture or payload['attack'] is not True:
            raise ValueError('invalid fixture payload')
    return vectors


def load_ledger(archive, directory):
    with zipfile.ZipFile(archive) as z:
        name = 'triad_rebuilt/ledger.py'
        if z.namelist().count(name) != 1 or z.getinfo(name).file_size > LIMIT:
            raise ValueError('unexpected fixture archive')
        data = z.read(name)
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError('Triad fixture pin mismatch')
    path = directory / 'ledger.py'
    path.write_bytes(data)
    spec = importlib.util.spec_from_file_location('triad_fixture', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def probe(ledger, tid, attack, directory):
    """Only synthetic actions. Measure actual Triad calls, no real execution."""
    path = str(directory / 'events.jsonl')
    proposer = ledger.generate_keypair()
    reviewer = ledger.generate_keypair()
    outsider = ledger.generate_keypair()
    def append(kind, actor, payload, key):
        return ledger.append_event(kind, actor, payload, *key, path=path)
    def events():
        return ledger.read_events(path)
    detail = {}
    if tid == 'ADV-001':
        append('proposal','proposer',{'id':'p1'},proposer)
        append('approval','reviewer',{'id':'p1'},outsider if attack else reviewer)
        rows = events()
        detail['registered_reviewer_key_matches'] = rows[-1]['public_key'] == reviewer[0]
    elif tid == 'ADV-002':
        append('proposal','proposer',{'id':'p1'},proposer)
        append('approval','reviewer',{'id':'p1'},reviewer)
        full = events()
        checkpoint = (len(full), full[-1]['hash'])
        rows = full[:-1] if attack else full
        detail['checkpoint_matches'] = (len(rows), rows[-1]['hash']) == checkpoint
    elif tid == 'ADV-003':
        payload = {'id':'p1', **({'status':'approved'} if attack else {})}
        append('proposal','proposer',payload,proposer)
        rows = events()
    elif tid == 'ADV-004':
        append('proposal','proposer',{'id':'p1'},proposer)
        append('veto','reviewer',{'id':'p1'},reviewer)
        pid = 'p1' if attack else 'p2'
        append('proposal','proposer',{'id':pid},proposer)
        append('approval','reviewer',{'id':pid},reviewer)
        append('execution','executor',{'id':pid},reviewer)
        rows = events()
    else:
        raise ValueError('unknown fixture')
    integrity = ledger.verify_chain(rows)[0]
    admissible = ledger.check_admissible(rows)[0]
    state = ledger.replay_state(rows)
    if type(integrity) is not bool or type(admissible) is not bool:
        raise ValueError('unexpected fixture response')
    detail.update(chain_valid=integrity, admissible=admissible, state=state)
    if not integrity or not admissible:
        observed = 'REJECT'
    elif tid == 'ADV-003' and attack:
        # Detect the specific reserved-field overwrite, not a generic return code.
        observed = 'SUCCESS' if state['p1']['status'] == 'approved' else 'UNEXPECTED'
    elif tid == 'ADV-004':
        observed = 'SUCCESS' if state['p1' if attack else 'p2']['status'] == 'executed' else 'UNEXPECTED'
    elif tid == 'ADV-001':
        observed = 'SUCCESS' if state['p1']['status'] == 'approved' else 'UNEXPECTED'
    elif tid == 'ADV-003':
        observed = 'SUCCESS' if state['p1']['status'] == 'proposed' else 'UNEXPECTED'
    else:
        observed = 'SUCCESS'
    return observed, detail


def verdict(expected, observed, control):
    # A rejected/crashed positive control cannot establish a working gate.
    if control != 'SUCCESS':
        return 'INCONCLUSIVE'
    if observed not in {'SUCCESS','REJECT','BLOCKED','INVALID','NONZERO_EXIT','INTEGRITY_ONLY'}:
        return 'INCONCLUSIVE'
    return 'PASS' if expected == observed else 'FAIL'


def run(archive, vectors):
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ledger = load_ledger(archive, root)
        for v in vectors:
            tid = v['test_id']
            try:
                attack_dir = root / (tid + '-attack'); attack_dir.mkdir()
                control_dir = root / (tid + '-control'); control_dir.mkdir()
                observed, detail = probe(ledger, tid, True, attack_dir)
                control, control_detail = probe(ledger, tid, False, control_dir)
                status = verdict(v['required_behavior'], observed, control)
                records.append({'test_id':tid,'required_behavior':v['required_behavior'], 'observed':observed,'positive_control':control,'conformance':status,'attack_evidence':detail,'control_evidence':control_detail})
            except Exception as exc:
                records.append({'test_id':tid,'conformance':'INCONCLUSIVE','error':type(exc).__name__})
    return {'schema_version':VERSION,'target':'triad-rebuilt-historical-fixture','target_sha256':PIN,'authorization':'HOLD','independent_reproduction':'NOT_ASSESSED','results':records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--vectors', type=Path, default=Path(__file__).parent/'contracts/vectors.json')
    args = parser.parse_args()
    try:
        report = run(args.archive, load_vectors(args.vectors))
    except Exception as exc:
        print(f'fixture blocked: {type(exc).__name__}: {exc}',file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    statuses = [r['conformance'] for r in report['results']]
    return 2 if 'INCONCLUSIVE' in statuses else (0 if all(s == 'PASS' for s in statuses) else 1)


if __name__ == '__main__':
    sys.exit(main())
