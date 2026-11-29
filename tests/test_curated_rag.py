import unittest
from models import Analysis, Request
from retrieval import Knowledge
from service import Service


class FakeFAQProvider:
    configured = True
    name = 'openrouter'
    model = 'z-ai/glm-5.3-flash'

    def __init__(self, answer, source_id):
        self.answer = answer
        self.source_id = source_id

    def complete(self, payload):
        return Analysis(
            intents=['other'], confidence=.94, action_confidence=.94,
            action='answer_general', suggested_reply=self.answer,
            source_ids=[self.source_id],
        )


class CuratedRagRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.knowledge = Knowledge()

    def source_ids(self, query):
        return {doc['id'] for doc in self.knowledge.search(query, approved_only=True)}

    def test_login_has_official_source_and_no_crm_action(self):
        self.assertIn('skynet_lk', self.source_ids('Как войти в личный кабинет?'))
        service = Service(provider=FakeFAQProvider(
            'Откройте https://lk.skynet.ru и введите ID или номер договора и пароль.',
            'skynet_lk'))
        answer, _ = service.run(Request(text='Как войти в личный кабинет?', mode='llm'))
        self.assertEqual(answer.action, 'answer_general')
        self.assertIn('https://lk.skynet.ru', answer.suggested_reply)
        self.assertIn('skynet_lk', answer.source_ids)
        self.assertNotEqual(answer.action, 'handoff')

    def test_password_reset_has_official_source_without_requesting_secret(self):
        self.assertIn('skynet_password_reset', self.source_ids('Я забыл пароль'))
        service = Service(provider=FakeFAQProvider(
            'Откройте страницу входа и нажмите «Забыли пароль?».',
            'skynet_password_reset'))
        answer, _ = service.run(Request(text='Я забыл пароль', mode='llm'))
        self.assertIn('Забыли пароль', answer.suggested_reply)
        self.assertNotIn('введите пароль', answer.suggested_reply.casefold())
        self.assertIn('skynet_password_reset', answer.source_ids)

    def test_balance_and_tariff_are_official_faq_questions(self):
        self.assertIn('skynet_faq', self.source_ids('Где проверить баланс?'))
        self.assertIn('skynet_faq', self.source_ids('Как сменить тариф?'))

    def test_unknown_question_has_no_curated_match(self):
        self.assertEqual(self.knowledge.search('Как оформить спутниковую лицензию на Марсе?', approved_only=True), [])
        service = Service()
        answer, meta = service.run(Request(text='Как оформить спутниковую лицензию на Марсе?'))
        self.assertEqual(answer.action, 'clarify')
        self.assertEqual(answer.source_ids, [])
        self.assertNotEqual(meta['backend'], 'generative_llm')

    def test_every_curated_document_has_audit_metadata(self):
        curated = [d for d in self.knowledge.docs if d.get('kind') == 'official']
        self.assertEqual(len(curated), 10)
        for doc in curated:
            with self.subTest(source_id=doc['id']):
                self.assertEqual(doc['source_id'], doc['id'])
                self.assertTrue(doc['url'].startswith('https://'))
                self.assertRegex(doc['viewed_at'], r'^2026-11-29$')
                self.assertTrue(doc['fragments'])


if __name__ == '__main__':
    unittest.main()
