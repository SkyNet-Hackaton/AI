import json, os, unittest
from unittest.mock import patch
import httpx
from models import Request
from provider import ChatProvider,JevProvider,OPENROUTER_CHAT,OPENROUTER_DECISIONS
from service import Service

class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'OPENROUTER_API_KEY':'test-key','JEV_PROVIDER':'auto'},clear=True)
        env.start();self.addCleanup(env.stop)
    def answers(self):
        answers={k:{'type':'noul','noul':.96 if k=='billing' else .02} for k in JevProvider.LABELS}
        answers['action']={'type':'choice','choice':'collect','confidence':.95,'probabilities':{'collect':.97,'clarify':.01,'answer':.01,'handoff':.01}}
        return {'answers':answers}
    def test_shared_key_and_defaults(self):
        j=JevProvider();p=ChatProvider()
        self.assertEqual((j.url,j.model,j.key),(OPENROUTER_DECISIONS,'typesafe/jev-1.14','test-key'))
        self.assertEqual((p.url,p.model,p.key),(OPENROUTER_CHAT,'google/gemini-2.5-flash-lite','test-key'))
    def test_decisions_wire_contract(self):
        j=JevProvider();s=Service(jev=j)
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value=self.answers()
            a,m=s.run(Request(text='Не прошел платеж'))
            self.assertEqual(m['backend'],'openrouter_jev');self.assertEqual(a.intents,['billing']);self.assertEqual(a.confidence,.96)
            url=post.call_args.args[0];kw=post.call_args.kwargs
            self.assertEqual(url,OPENROUTER_DECISIONS);self.assertEqual(kw['headers']['Authorization'],'Bearer test-key')
            self.assertEqual(kw['json']['model'],'typesafe/jev-1.14');self.assertEqual(len(kw['json']['questions']),8)
            self.assertIn('text',json.loads(kw['json']['state']))
    def test_chat_wire_contract(self):
        p=ChatProvider()
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value={'choices':[{'message':{'content':'{"confidence":0.8,"action":"clarify"}'}}]}
            self.assertEqual(p.complete({'text':'demo'}).action,'clarify')
            self.assertEqual(post.call_args.args[0],OPENROUTER_CHAT+'/chat/completions')
            self.assertEqual(post.call_args.kwargs['headers']['Authorization'],'Bearer test-key')
    def test_no_shared_key_leak_to_local_llm(self):
        p=ChatProvider('http://localhost:8080/v1','local')
        self.assertEqual(p.key,'');self.assertEqual(p.name,'openai_compatible')
    def test_legacy_direct_mode(self):
        with patch.dict(os.environ,{'JEV_PROVIDER':'typesafe','TYPESAFE_API_KEY':'native-key'}):
            j=JevProvider();self.assertEqual(j.key,'native-key');self.assertEqual(j.name,'typesafe')
    def test_local_override(self):
        with patch.dict(os.environ,{'JEV_PROVIDER':'local'}):self.assertFalse(JevProvider().configured)
    def test_timeout_visible_without_secret(self):
        s=Service()
        with patch('provider.httpx.post',side_effect=httpx.ReadTimeout('test-key')):
            _,m=s.run(Request(text='Платеж не прошел'))
            self.assertEqual(m['backend'],'local_after_jev_error');self.assertEqual(m['provider_error'],'timeout');self.assertNotIn('test-key',str(m))
    def test_invalid_response_falls_back(self):
        s=Service()
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value={'answers':{}}
            a,m=s.run(Request(text='Платеж не прошел'));self.assertEqual(m['backend'],'local_after_jev_error');self.assertIn('billing',a.intents)
    def test_disagreement_preserves_explicit_intents(self):
        s=Service()
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value=self.answers()
            a,m=s.run(Request(text='После оплаты нет интернета'));self.assertEqual(set(a.intents),{'technical','billing'});self.assertEqual(m['decision_source'],'local_policy');self.assertEqual(m['cloud_decision']['intents'],['billing'])
    def test_only_one_action_omits_choice(self):
        j=JevProvider()
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value=self.answers()
            _,action,_=j.decide(Request(text='Платеж',allowed_actions=['clarify']))
            self.assertEqual(action,'clarify');self.assertNotIn('action',post.call_args.kwargs['json']['questions'])
if __name__=='__main__':unittest.main()
