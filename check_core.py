"""Run inside disposable Core container with /qa mounted; synthetic data only."""
import json, os, sys
from collections import Counter
import httpx
from fastapi.testclient import TestClient
sys.path.insert(0,'/')
sys.path.insert(0,os.getcwd())
from qa.acceptance import run_case, CASES
from core.api import create_app
from core.models import Analysis

class InspectAI:
    def __init__(self):
        self.backends=Counter();self.sources=Counter();self.errors=Counter();self.guards=Counter()
        self.headers={'Authorization':'Bearer '+os.environ['AI_TOKEN']} if os.getenv('AI_TOKEN') else {}
    def analyze(self,text,context,mode,allowed_actions):
        try:
            r=httpx.post('http://ai:8001/v1/inspect',headers=self.headers,json={'text':text,'context':context,'mode':mode,'allowed_actions':allowed_actions},timeout=4.0,trust_env=False)
            r.raise_for_status();d=r.json()
            self.backends[(mode,d['backend'])]+=1
            self.sources[(mode,d.get('decision_source','unknown'))]+=1
            if d.get('provider_error'):self.errors[(mode,d['provider_error'])]+=1
            if d.get('guard_reason'):self.guards[d['guard_reason']]+=1
            return Analysis.model_validate(d['analysis'])
        except Exception as exc:
            self.errors[(mode,'core_transport_'+type(exc).__name__)]+=1
            raise

def main():
    ai=InspectAI();cases=json.loads(CASES.read_text());passed=0
    with TestClient(create_app(':memory:',ai,auth_enabled=False)) as client:
        for case in cases:
            r=run_case(client,case);passed+=int(r['pass'])
            print('PASS' if r['pass'] else 'FAIL',r['id'],r['title'],r.get('error',''),r['ms'],'ms',flush=True)
    print(f'TOTAL: {passed}/{len(cases)}')
    for name,counts in [('BACKENDS',ai.backends),('DECISION_SOURCES',ai.sources),('ERRORS',ai.errors),('GUARDS',ai.guards)]:
        print(name,dict(counts))
    return int(passed!=len(cases))

if __name__=='__main__':raise SystemExit(main())
