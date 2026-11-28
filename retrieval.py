import json
from sklearn.feature_extraction.text import TfidfVectorizer
from classifier import DATA

# Educational guides are synthetic, not SkyNet policy. Selection is
# deterministic for the three demo diagnostics; TF-IDF still indexes them.
SLOW_MARKERS = ('медлен', 'тормоз', 'скорост', 'долго груз', 'плохо груз',
                'буфериз', 'лагает', 'видео не')
ALL_MARKERS = ('все устройств', 'на всех устройств', 'везде', 'оба устройств',
               'два устройств', 'на всех')
DEVICE_WORDS = ('телефон', 'ноутбук', 'компьютер', 'планшет', 'телевизор')


class Knowledge:
    def __init__(self):
        self.docs = json.loads((DATA / 'knowledge.json').read_text())
        self.vectorizer = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(
            [d['title'] + ' ' + d['keywords'] + ' ' + d['text'] for d in self.docs]
        )

    def search(self, query, limit=4):
        scores = (self.matrix @ self.vectorizer.transform([query]).T).toarray().ravel()
        return [dict(self.docs[i], score=round(float(scores[i]), 4))
                for i in sorted(range(len(scores)), key=lambda i: -scores[i])[:limit]
                if scores[i] >= .08]

    def guide(self, query, context=None):
        """Return one allowlist-shaped synthetic guide, or None.

        Core owns the dialog and only speaks guide IDs from its own allowlist.
        This method never returns approved FAQ documents or cloud output.
        """
        q = (query + ' ' + json.dumps(context or {}, ensure_ascii=False)).casefold().replace('ё', 'е')
        device_hits = sum(1 for word in DEVICE_WORDS if word in q)
        if any(marker in q for marker in SLOW_MARKERS):
            guide_id = 'guide_slow_wifi'
        elif any(marker in q for marker in ALL_MARKERS) or device_hits >= 2:
            guide_id = 'guide_internet_all_devices'
        elif device_hits == 1:
            guide_id = 'guide_internet_one_device'
        elif 'роутер' in q or 'модем' in q:
            guide_id = 'guide_internet_all_devices'
        else:
            return None
        doc = next((d for d in self.docs if d['id'] == guide_id
                    and d.get('kind') == 'guide' and d.get('synthetic') and not d.get('approved')), None)
        if not doc or not doc.get('steps'):
            return None
        return {
            'guide_id': doc['id'],
            'title': doc['title'],
            'intro': doc.get('intro', ''),
            'steps': list(doc['steps'][:3]),
            'synthetic': True,
        }
