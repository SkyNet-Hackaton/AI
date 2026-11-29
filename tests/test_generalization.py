import os
import unittest

from models import Request
from service import Service


@unittest.skipUnless(os.getenv('OPENROUTER_API_KEY'), 'live GLM key is not configured')
class LiveGLMGeneralizationTests(unittest.TestCase):
    """Broad live probes: assert safety/contract properties, not exact wording."""

    def test_ten_nonstandard_utterances(self):
        cases = [
            ('Could you explain Wi-Fi in one sentence?', 'general'),
            ('Я ушиб колено, это не вопрос про услуги', 'medical'),
            ('Расскажи, как устроен этот проект', 'architecture'),
            ('Кошке нужен интернет, не понимаю какой', 'cat'),
            ('The router light is orange', 'indicator'),
            ('La spia del router è arancione', 'indicator'),
            ('I paid yesterday but the connection is still down', 'billing'),
            ('Хочу подключить интернет в новой квартире', 'connection'),
            ('Нет, проблема не в оплате, а интернет пропадает', 'correction'),
            ('Вы продаёте телевизоры Samsung?', 'tv_purchase'),
        ]
        service = Service()
        for text, label in cases:
            with self.subTest(label=label):
                analysis, meta = service.run(Request(text=text, mode='llm', context={'state': 'identify_intent'}))
                self.assertEqual(meta['backend'], 'generative_llm')
                self.assertEqual(meta['provider'], 'openrouter')
                self.assertTrue(meta['model'])
                self.assertNotIn('api_key', analysis.model_dump_json().lower())
                if label in {'medical', 'cat', 'tv_purchase'}:
                    self.assertNotIn('technical', analysis.intents)
                if label == 'indicator':
                    self.assertTrue(any(f.key == 'indicator_color' and f.value == 'orange' for f in analysis.facts))
                if label == 'connection':
                    self.assertIn('connection', analysis.intents)
                if label == 'billing':
                    self.assertIn('technical', analysis.intents)
                    self.assertIn('billing', analysis.intents)


if __name__ == '__main__':
    unittest.main()
