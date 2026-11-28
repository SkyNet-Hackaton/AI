"""Test real configured provider through running AI service. No secret printing."""
import argparse,os,sys,httpx
p=argparse.ArgumentParser();p.add_argument('mode',choices=['llm','jev']);p.add_argument('--url',default='http://127.0.0.1:8001');args=p.parse_args()
headers={'Authorization':'Bearer '+os.environ['AI_TOKEN']} if os.getenv('AI_TOKEN') else {}
r=httpx.post(args.url.rstrip('/')+'/v1/inspect',headers=headers,json={'mode':args.mode,'text':'Скажите, пожалуйста, что делать, если вчера оплатил интернет, а деньги не поступили?','context':{'state':'identify_intent'},'allowed_actions':['clarify','collect','answer','handoff']},timeout=12,trust_env=False)
r.raise_for_status()
d=r.json()
print('backend:',d['backend'])
print('provider:',d.get('provider'))
print('model:',d.get('model'))
print('provider_error:',d.get('provider_error'))
print('decision_source:',d.get('decision_source'))
print('guard_reason:',d.get('guard_reason'))
print('cloud_decision:',d.get('cloud_decision'))
print('analysis:',d['analysis'])
print('retrieved:',[x['id'] for x in d['retrieved']])
expected={'generative_llm'} if args.mode=='llm' else {'native_jev','openrouter_jev'}
sys.exit(0 if d['backend'] in expected else 1)
