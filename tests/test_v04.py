import json
import unittest
from unittest.mock import patch
from classifier import DATA
from models import Request
from provider import JevProvider
from service import Service, APPROVED

class V04Tests(unittest.TestCase):
    def test_case_guidance_not_approved(self):
        s = Service()
        self.assertEqual({d['id'] for d in s.knowledge.docs if d['approved']}, set(APPROVED))
        self.assertEqual(len([d for d in s.knowledge.docs if d['kind']=='case_guidance']), 4)
        s.jev.key='';s.provider.url=''
        a,m=s.run(Request(text='После оплаты телефон и ноутбук не работают'))
        self.assertFalse(any(x.startswith('case_') for x in a.source_ids))

    def test_jev_criteria_use_context_and_distinguish_actions(self):
        j=JevProvider();j.key='fake';j.name='openrouter'
        answers={k:{'noul':.95 if k=='billing' else .01} for k in j.LABELS}
        answers['action']={'choice':'collect','confidence':.95,'probabilities':{'collect':.95}}
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value={'answers':answers}
            j.decide(Request(text='Да',context={'state':'collect','active_category':'billing','pending_field':'payment_status'}))
            q=post.call_args.kwargs['json']['questions']
            self.assertIn('pending_field',q['billing']['instructions'])
            self.assertIn('Core',q['action']['criteria']['collect'])
            self.assertIn('несколько',q['action']['instructions'].lower())
            self.assertEqual(json.loads(post.call_args.kwargs['json']['state'])['context']['pending_field'],'payment_status')

    def test_benchmark_separate_from_training_and_fewshot(self):
        cases=json.loads((DATA/'cloud_holdout.json').read_text())
        seen=(DATA/'train.json').read_text()+(DATA/'fewshot.json').read_text()
        self.assertEqual(len(cases),12)
        self.assertEqual(len({c['id'] for c in cases}),12)
        for c in cases:
            self.assertNotIn(c['text'],seen)
