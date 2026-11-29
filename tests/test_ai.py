import unittest,os,json
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import create_app
from models import Analysis,Request
from service import Service
from provider import ChatProvider,JevProvider

class TestAI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service=Service();cls.client=TestClient(create_app(cls.service))
    def ask(self,text,**kw):
        r=self.client.post('/v1/analyze',json={'text':text,**kw});self.assertEqual(r.status_code,200,r.text);return Analysis.model_validate(r.json())
    def test_multi(self):self.assertEqual(set(self.ask('После оплаты опять нет интернета').intents),{'billing','technical'})
    def test_two_needs(self):self.assertEqual(set(self.ask('Маме хочу провести интернет, а у меня пропадает связь').intents),{'connection','technical'})
    def test_priority(self):self.assertEqual(self.ask('С моего, у меня через час встреча',context={'state':'choose_priority','issues':{'technical':{},'connection':{}}}).selected_category,'technical')
    def test_no_priority_guess(self):self.assertIsNone(self.ask('С моего').selected_category)
    def test_payment(self):self.assertEqual(self.ask('Нет',context={'active_category':'billing','pending_field':'payment_status'}).facts[0].value,'не зачислен')
    def test_address_correction(self):self.assertEqual(self.ask('Нет, дом 12А',context={'state':'confirm','active_category':'connection','issues':{'connection':{'facts':{'address':{'value':'улица Тестовая, дом 12'}}}}}).facts[0].value,'улица Тестовая, дом 12А')
    def test_equipment_goal_hears_expanded_answer(self):
        ctx={'state':'collect','active_category':'equipment','pending_field':'goal','issues':{'equipment':{'facts':{}}}}
        text='Ну, я хочу, чтобы он был мощнее, потому что мне кажется, что интернет какой-то медленный на моём устройстве'
        a=self.ask(text,context=ctx)
        self.assertEqual(a.intents,['equipment'])
        self.assertEqual([(f.category,f.key,f.value) for f in a.facts],[('equipment','goal',text)])
    def test_equipment_goal_hears_short_router_answer(self):
        ctx={'state':'collect','active_category':'equipment','pending_field':'goal','issues':{'equipment':{'facts':{}}}}
        a=self.ask('Мне нужен роутер помощнее',context=ctx)
        self.assertEqual(a.intents,['equipment'])
        self.assertEqual(a.facts[0].key,'goal')
    def test_equipment_goal_with_router_and_slow_reason_stays_one_issue(self):
        ctx={'state':'collect','active_category':'equipment','pending_field':'goal','issues':{'equipment':{'facts':{}}}}
        a=self.ask('Мне нужен роутер помощнее, потому что интернет медленный',context=ctx)
        self.assertEqual(a.intents,['equipment'])
        self.assertTrue(any(f.key=='goal' and 'роутер помощнее' in f.value for f in a.facts))

    def test_router_indicator_is_fact_not_goal(self):
        a=self.ask('Роутер горит оранжевым')
        self.assertIn('equipment',a.intents)
        self.assertEqual({(f.key,f.value) for f in a.facts},{('indicator_color','orange'),('indicator_state','on')})
    def test_tv_purchase_is_not_technical_outage(self):
        a=self.ask('Вы телевизор Samsung продаёте?')
        self.assertNotIn('technical',a.intents)
    def test_speed_up_request_is_technical_and_keeps_its_goal(self):
        for text in ('Здравствуйте, я вот хочу интернет сделать более мощным',
                     'Мне нужно увеличить скорость интернета',
                     'Хочу, чтобы интернет был побыстрее'):
            with self.subTest(text=text):
                a=self.ask(text)
                self.assertEqual(a.intents,['technical'])
                facts={f.key:f.value for f in a.facts}
                self.assertEqual(facts.get('symptom'),'низкая скорость')
                self.assertEqual(facts.get('goal'),'сделать интернет быстрее')
    def test_upgrade_request_is_not_a_commercial_proposal(self):
        a=self.ask('Хочу сделать интернет мощнее')
        self.assertNotIn('commercial',a.intents)
        self.assertNotIn('equipment',a.intents)
    def test_power_word_without_request_is_not_a_speed_goal(self):
        a=self.ask('У меня мощный интернет, но он не работает')
        self.assertIn('technical',a.intents)
        self.assertEqual({f.key for f in a.facts},{'symptom'})
        self.assertEqual(a.facts[0].value,'нет доступа в интернет')
    def test_mne_nado_router_is_not_a_refusal(self):
        a=self.ask('Мне надо понять, какой роутер купить, чтобы интернет был мощнее')
        self.assertIn('equipment',a.intents)
    def test_hard_fault_while_answering_equipment_goal_still_opens_technical(self):
        ctx={'state':'collect','active_category':'equipment','pending_field':'goal','issues':{'equipment':{'facts':{}}}}
        a=self.ask('Нужен роутер помощнее, потому что интернет постоянно пропадает',context=ctx)
        self.assertTrue({'technical','equipment'}.issubset(set(a.intents)))
        self.assertTrue(any(f.category=='equipment' and f.key=='goal' for f in a.facts))
    def test_faq(self):self.assertEqual(self.ask('Как оплатить интернет?').source_ids,['payment_methods'])
    def test_non_approved(self):self.assertIsNone(self.ask('Сколько стоит аренда роутера?').answer_id)
    def test_guides_select_three_diagnostics(self):
        cases={
            'Не работает интернет на ноутбуке, роутер горит':'guide_internet_one_device',
            'Нет интернета на всех устройствах, роутер не работает':'guide_internet_all_devices',
            'Медленно грузит видео, вай-фай совсем слабый':'guide_slow_wifi',
        }
        for text,guide_id in cases.items():
            with self.subTest(text=text):
                guide=self.service.guide(text)
                self.assertEqual(guide['guide_id'],guide_id)
                self.assertTrue(guide['synthetic'])
                self.assertTrue(1<=len(guide['steps'])<=3)
    def test_guide_uses_collected_devices_and_stays_bounded(self):
        self.assertEqual(self.service.guide('нет доступа в интернет',{'devices':'телефон'})['guide_id'],'guide_internet_one_device')
        self.assertEqual(self.service.guide('нет доступа в интернет',{'devices':'телефон, ноутбук'})['guide_id'],'guide_internet_all_devices')
        self.assertIsNone(self.service.guide('Как оплатить интернет?'))
    def test_guide_endpoint_is_read_only(self):
        r=self.client.post('/v1/guide',json={'text':'Медленно грузит видео, вай-фай'});self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['guide']['guide_id'],'guide_slow_wifi')
        r=self.client.post('/v1/guide',json={'text':'Как оплатить интернет?'});self.assertEqual(r.status_code,200,r.text);self.assertIsNone(r.json()['guide'])

    def test_knowledge_endpoint_describes_local_corpus(self):
        r=self.client.get('/v1/knowledge');self.assertEqual(r.status_code,200,r.text)
        d=r.json();s=d['stats']
        self.assertEqual(s['documents'],len(self.service.knowledge.docs))
        self.assertEqual(len(d['documents']),s['documents'])
        self.assertEqual(s['sha256'],self.service.knowledge.sha256)
        self.assertEqual(len(s['sha256']),64)
        self.assertEqual(s['synthetic_guides'],3)
        self.assertEqual(s['matrix'][0],s['documents'])
        self.assertGreater(s['features'],0)
        self.assertEqual(d['index']['analyzer'],'char_wb')
        self.assertEqual(self.client.post('/v1/knowledge').status_code,405)
    def test_search_endpoint_is_local_and_read_only(self):
        r=self.client.post('/v1/search',json={'text':'нет интернета на телефоне'});self.assertEqual(r.status_code,200,r.text)
        d=r.json()
        self.assertEqual(d['retrieved'][0]['id'],'guide_internet_one_device')
        self.assertEqual(d['guide']['guide_id'],'guide_internet_one_device')
        self.assertTrue(d['retrieved'][0]['score']>0)
        self.assertNotIn('backend',d)
        self.assertEqual(self.client.post('/v1/search',json={'text':'какие способы оплаты'}).json()['guide'],None)
    def test_rag(self):self.assertEqual(self.service.knowledge.search('аренда роутера')[0]['id'],'demo_equipment')
    def test_unknown(self):self.assertEqual(self.ask('Эээ').action,'clarify')
    def test_allowed(self):self.assertNotEqual(self.ask('Как оплатить?',allowed_actions=['clarify','collect']).action,'answer')
    def test_verified(self):
        x=self.client.post('/v1/inspect',json={'text':'Вопрос по оплате','context':{'identity_status':'unverified','verified_context':{'secret':'x'}}}).json();self.assertIsNone(x['verified_context'])
    def test_llm_validation_and_fewshot(self):
        p=ChatProvider('http://localhost:1234/v1','model','');s=Service(provider=p)
        fake=Analysis(confidence=.8,action_confidence=.8,action='answer',intents=['billing'],answer_id='fake',facts=[{'category':'billing','key':'goal','value':'fake','evidence':'not said'}],source_ids=['fake'])
        with patch.object(p,'complete',return_value=fake) as call:
            a,m=s.run(Request(text='Вопрос по оплате',mode='llm',context={'rules':[{'category':'billing','required_fact':'goal'}]}));self.assertEqual(m['backend'],'generative_llm');self.assertEqual(a.facts,[]);self.assertIsNone(a.answer_id);self.assertEqual(a.source_ids,[]);self.assertTrue(call.call_args.args[0]['examples']);self.assertTrue(call.call_args.args[0]['context']['rules'])
    def test_provider_failure(self):
        p=ChatProvider('http://localhost:1234/v1','model','');s=Service(provider=p)
        with patch.object(p,'complete',side_effect=TimeoutError):self.assertEqual(s.run(Request(text='Не прошел платеж',mode='llm'))[1]['backend'],'local_after_provider_error')
    def test_actual_http_payload(self):
        p=ChatProvider('http://localhost:1234/v1','model','key'); response={'choices':[{'message':{'content':json.dumps({'confidence':.8,'action':'clarify'})}}]}
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value=response;self.assertEqual(p.complete({'text':'hello'}).action,'clarify');self.assertEqual(post.call_args.args[0],'http://localhost:1234/v1/chat/completions');self.assertEqual(post.call_args.kwargs['json']['model'],'model')
    def test_jev_native_adapter(self):
        with patch.dict(os.environ,{'JEV_PROVIDER':'typesafe'}): j=JevProvider()
        j.key='fake';answers={k:{'noul':.95 if k=='billing' else .01} for k in j.LABELS};answers['action']={'choice':'collect','confidence':.94}
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value={'answers':answers};s=Service(jev=j);a,m=s.run(Request(text='Не прошел платеж'));self.assertEqual(m['backend'],'native_jev');self.assertEqual(a.intents,['billing']);self.assertEqual(a.confidence,.95);self.assertEqual(len(post.call_args.kwargs['json']['questions']),8)
    def test_dynamic_address(self):
        from internal import InternalReader
        i=InternalReader();i.base='http://core:8000';i.token='abc'
        with patch('internal.httpx.get') as get:
            get.return_value.json.return_value={'address':'улица Тестовая, дом 12','availability':'available','max_speed_mbps':1000,'source':'demo_internal_api','synthetic':True}
            self.assertEqual(i.lookup('улица Тестовая, дом 12')['max_speed_mbps'],1000)
            self.assertEqual(get.call_args.kwargs['headers'],{'Authorization':'Bearer abc'})
            get.return_value.json.return_value={'availability':'available','synthetic':False};self.assertIsNone(i.lookup('abc'))
    def test_jev_unverified_context(self):
        with patch.dict(os.environ,{'JEV_PROVIDER':'typesafe'}): j=JevProvider()
        j.key='fake';answers={k:{'noul':.95 if k=='billing' else .01} for k in j.LABELS};answers['action']={'choice':'collect','confidence':.94}
        with patch('provider.httpx.post') as post:
            post.return_value.json.return_value={'answers':answers};j.decide(Request(text='Оплата',context={'identity_status':'unverified','verified_context':{'secret':'x'}}));self.assertNotIn('verified_context',json.loads(post.call_args.kwargs['json']['state'])['context'])
    def test_context_regressions(self):
        from classifier import DATA
        for c in json.loads((DATA/'context_holdout.json').read_text()):
            with self.subTest(case=c['id']):
                a=self.ask(c['text'],context=c['context']);self.assertEqual(set(a.intents),set(c['expected_intents']));facts={f'{f.category}.{f.key}':f.value for f in a.facts}
                for k,v in c.get('facts',{}).items():self.assertEqual(facts.get(k),v)
                if 'selected_category' in c:self.assertEqual(a.selected_category,c['selected_category'])
    def test_auth(self):
        with patch.dict(os.environ,{'AI_TOKEN':'testtoken'}):
            self.assertEqual(self.client.post('/v1/analyze',json={'text':'алло'}).status_code,401);self.assertEqual(self.client.post('/v1/analyze',json={'text':'алло'},headers={'Authorization':'Bearer testtoken'}).status_code,200)
            self.assertEqual(self.client.post('/v1/guide',json={'text':'нет интернета на телефоне'}).status_code,401);self.assertEqual(self.client.post('/v1/guide',json={'text':'нет интернета на телефоне'},headers={'Authorization':'Bearer testtoken'}).status_code,200)
            self.assertEqual(self.client.get('/v1/knowledge').status_code,401);self.assertEqual(self.client.get('/v1/knowledge',headers={'Authorization':'Bearer testtoken'}).status_code,200)
            self.assertEqual(self.client.post('/v1/search',json={'text':'алло'}).status_code,401);self.assertEqual(self.client.post('/v1/search',json={'text':'алло'},headers={'Authorization':'Bearer testtoken'}).status_code,200)
    def test_bad_request(self):self.assertEqual(self.client.post('/v1/analyze',json={'text':'x','mode':'bad'}).status_code,422)
if __name__=='__main__':unittest.main()
