import unittest
from unittest.mock import patch
import httpx
from models import Request
from provider import ChatProvider, JevProvider
from service import Service


class V06Tests(unittest.TestCase):
    def setUp(self):
        self.j = JevProvider()
        self.j.key = ''
        self.p = ChatProvider('', '', '')
        self.s = Service(jev=self.j, provider=self.p)
        self.context = {'state': 'collect', 'active_category': 'billing', 'pending_field': 'payment_status'}

    def test_short_confirmation_in_context(self):
        for text in ('Да, теперь вижу', 'Ага, вижу!', 'Уже вижу', 'Сейчас вижу.'):
            with self.subTest(text=text):
                a, _ = self.s.run(Request(text=text, context=self.context))
                self.assertEqual(a.intents, ['billing'])
                self.assertEqual(a.action, 'collect')
                self.assertEqual([(f.key, f.value, f.evidence) for f in a.facts], [('payment_status', 'зачислен', text)])

    def test_short_confirmation_is_not_a_verified_payment(self):
        for context in ({}, dict(self.context, active_category='technical'), dict(self.context, state='confirm')):
            a, _ = self.s.run(Request(text='Да, теперь вижу', context=context))
            self.assertFalse(any(f.key == 'payment_status' and f.value == 'зачислен' for f in a.facts))

    def test_negative_and_ambiguous_answers(self):
        for text, value in [('Нет, не вижу', 'не зачислен'), ('Не уверен', 'неизвестно'), ('Вижу ошибку', None)]:
            with self.subTest(text=text):
                a, _ = self.s.run(Request(text=text, context=self.context))
                self.assertEqual(next((f.value for f in a.facts if f.key == 'payment_status'), None), value)

    def test_llm_timeout_preserves_confirmation(self):
        p = ChatProvider('http://localhost:1234/v1', 'mock', '')
        s = Service(jev=self.j, provider=p)
        with patch.object(p, 'complete', side_effect=httpx.ReadTimeout('synthetic')):
            a, meta = s.run(Request(text='Да, теперь вижу', context=self.context, mode='llm'))
        self.assertEqual(meta['backend'], 'local_after_provider_error')
        self.assertEqual(a.intents, ['billing'])
        self.assertEqual(a.facts[0].value, 'зачислен')

    def test_transfer_with_account_cue(self):
        for text in ('Перевод сделал в пятницу, на счёте его нет', 'Сделал перевод, на лицевом счете суммы нет'):
            a, _ = self.s.run(Request(text=text))
            self.assertEqual(a.intents, ['billing'])
            self.assertEqual(a.facts[0].value, 'не зачислен')
        a, _ = self.s.run(Request(text='Перевод звонка в другой отдел'))
        self.assertFalse(any(f.key == 'payment_status' for f in a.facts))
