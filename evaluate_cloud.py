"""Small synthetic benchmark: separate cloud success, raw and guarded accuracy.
Run with configured providers. Never print request context or secrets.
"""
import argparse
import json
import time
from collections import Counter
from classifier import DATA
from models import Request
from service import Service


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['jev', 'llm'], default='jev')
    parser.add_argument('--local-only', action='store_true', help='Disable both providers, measure fallback without cloud requests')
    args = parser.parse_args()
    service = Service()
    if args.local_only:
        service.jev.key = ''
        service.provider.url = ''
    if not args.local_only and not (service.jev if args.mode == 'jev' else service.provider).configured:
        parser.error('Selected provider is not configured')
    cases = json.loads((DATA / 'cloud_holdout.json').read_text())
    counts = Counter(total=len(cases)); times = []
    for case in cases:
        expected = set(case['expected'])
        start = time.monotonic()
        a, meta = service.run(Request(text=case['text'], context=case.get('context', {}), mode=args.mode))
        elapsed = time.monotonic() - start; times.append(elapsed)
        raw = meta.get('cloud_decision')
        raw_ok = raw is not None and set(raw['intents']) == expected
        final_ok = set(a.intents) == expected
        counts['cloud_responses'] += int(raw is not None)
        counts['raw_exact'] += int(raw_ok)
        counts['final_exact'] += int(final_ok)
        counts['raw_action_exact'] += int(raw is not None and raw['action'] == case['action'])
        counts['final_action_exact'] += int(a.action == case['action'])
        counts['cloud_selected'] += int(meta['decision_source'] == args.mode)
        counts['guarded'] += int(bool(meta.get('guard_reason')))
        counts['errors'] += int(bool(meta.get('provider_error')))
        print(case['id'], 'raw=' + ('DISABLED' if args.local_only else 'PASS' if raw_ok else 'FAIL' if raw else 'NO_RESPONSE'),
              'final=' + ('PASS' if final_ok else 'FAIL'),
              'expected=' + ','.join(sorted(expected)), 'raw_intents=' + ','.join(raw['intents'] if raw else []),
              'final_intents=' + ','.join(a.intents), 'source=' + meta['decision_source'],
              'error=' + str(meta.get('provider_error')), f'{elapsed:.3f}s', flush=True)
    print('TOTAL', json.dumps(dict(counts), sort_keys=True))
    print('LATENCY', f'avg={sum(times)/len(times):.3f}s max={max(times):.3f}s')
    if args.local_only:
        print('Cloud disabled. Final accuracy denominator: total. Synthetic regression benchmark only.')
    else:
        print('Raw accuracy denominator: cloud_responses. Final accuracy denominator: total. Synthetic benchmark only.')

if __name__ == '__main__':
    main()
