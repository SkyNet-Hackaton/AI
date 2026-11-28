import unittest
from unittest.mock import patch
from models import Analysis,Request
from provider import JevProvider,ChatProvider
from service import Service

class CloudGuardTests(unittest.TestCase):
    def setUp(self):
        self.j=JevProvider();self.j.key='test';self.j.name='openrouter'
        self.p=ChatProvider('http://localhost:1234/v1','mock','')
        self.s=Service(jev=self.j,provider=self.p)
    def jev(self,r,scores=None,action='clarify',ac=.4):
        scores={**{k:.2 for k in self.j.LABELS},**(scores or {})}
        with patch.object(self.j,'decide',return_value=(scores,action,ac)):
            return self.s.run(r)
    def test_weak_jev_keeps_payment(self):
        a,m=self.jev(Request(text='Платеж не зачислен'))
        self.assertEqual(a.intents,['billing']);self.assertEqual(a.facts[0].value,'не зачислен')
        self.assertEqual(m['decision_source'],'local_policy');self.assertEqual(m['cloud_decision']['action'],'clarify')
        self.assertEqual(m['confidence_kind'],'local_policy_heuristic')
    def test_priority_preserved(self):
        a,m=self.jev(Request(text='С моего',context={'state':'choose_priority','issues':{'technical':{},'connection':{}}}))
        self.assertEqual(a.selected_category,'technical');self.assertEqual(m['decision_source'],'local_policy')
    def test_confident_agreement_remains_jev(self):
        a,m=self.jev(Request(text='Платеж не зачислен'),{'billing':.97},'collect',.95)
        self.assertEqual(m['decision_source'],'jev');self.assertEqual(a.confidence,.97)
    def test_unknown_turn_can_use_jev(self):
        a,m=self.jev(Request(text='Хочу разобраться с начислениями'),{'billing':.96},'collect',.95)
        self.assertEqual(m['decision_source'],'jev');self.assertEqual(a.intents,['billing'])
    def test_unknown_can_use_llm(self):
        fake=Analysis(intents=['billing'],action='collect',confidence=.8,action_confidence=.8)
        with patch.object(self.p,'complete',return_value=fake):
            a,m=self.s.run(Request(text='Хочу разобраться с начислениями',mode='llm'))
        self.assertEqual(m['decision_source'],'llm');self.assertEqual(a.intents,['billing'])
    def test_llm_conflicting_payment(self):
        fake=Analysis(intents=['billing'],action='collect',confidence=.99,action_confidence=.99,facts=[{'category':'billing','key':'payment_status','value':'зачислен','evidence':'Нет'}])
        with patch.object(self.p,'complete',return_value=fake):
            a,m=self.s.run(Request(text='Нет',mode='llm',context={'state':'collect','active_category':'billing','pending_field':'payment_status'}))
        self.assertEqual(a.facts[0].value,'не зачислен');self.assertEqual(m['decision_source'],'local_policy')
    def test_llm_cannot_discard_commercial_goal(self):
        fake=Analysis(intents=[],action='clarify',confidence=.8,action_confidence=.8)
        with patch.object(self.p,'complete',return_value=fake):
            a,m=self.s.run(Request(text='Предлагаем совместный проект',mode='llm',context={'state':'collect','active_category':'commercial','pending_field':'goal'}))
        self.assertEqual(a.facts[0].value,'Предлагаем совместный проект');self.assertEqual(m['decision_source'],'local_policy')
    def test_no_forbidden_action(self):
        a,m=self.jev(Request(text='Платеж не зачислен',allowed_actions=['clarify']))
        self.assertNotEqual(a.action,'collect')
