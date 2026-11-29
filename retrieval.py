import hashlib,json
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
        self.path = DATA / 'knowledge.json'
        self.raw = self.path.read_bytes()
        self.docs = json.loads(self.raw)
        self.sha256 = hashlib.sha256(self.raw).hexdigest()
        self.vectorizer = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(
            [d['title'] + ' ' + d['keywords'] + ' ' + d['text'] for d in self.docs]
        )

    def describe(self):
        """Read-only description of the local corpus and its TF-IDF index."""
        kinds,categories = {},{}
        for d in self.docs:
            kind,category = d.get('kind','unknown'),d.get('category','unknown')
            kinds[kind] = kinds.get(kind,0) + 1
            categories[category] = categories.get(category,0) + 1
        documents = [{
            'id': d['id'],
            'source_id': d.get('source_id', d['id']),
            'title': d.get('title',''),
            'category': d.get('category',''),
            'kind': d.get('kind',''),
            'approved': bool(d.get('approved')),
            'synthetic': bool(d.get('synthetic')),
            'url': d.get('url'),
            'viewed_at': d.get('viewed_at'),
            'fragments': list(d.get('fragments') or []),
            'keywords': d.get('keywords',''),
            'text': d.get('text',''),
            'intro': d.get('intro',''),
            'steps': list(d.get('steps') or []),
        } for d in self.docs]
        return {
            'documents': documents,
            'stats': {
                'documents': len(self.docs),
                'bytes': len(self.raw),
                'sha256': self.sha256,
                'approved': sum(1 for d in self.docs if d.get('approved')),
                'synthetic': sum(1 for d in self.docs if d.get('synthetic')),
                'synthetic_guides': sum(1 for d in self.docs
                                        if d.get('kind') == 'guide' and d.get('synthetic')),
                'by_kind': kinds,
                'by_category': categories,
                'features': len(self.vectorizer.get_feature_names_out()),
                'matrix': list(self.matrix.shape),
            },
            'index': {
                'type': 'TF-IDF',
                'library': 'scikit-learn',
                'analyzer': 'char_wb',
                'ngram_range': [2, 4],
                'sublinear_tf': True,
                'storage': 'in-memory (rebuilt at startup)',
            },
        }

    def search(self, query, limit=4, approved_only=False):
        scores = (self.matrix @ self.vectorizer.transform([query]).T).toarray().ravel()
        # Avoid turning a weak lexical overlap into an answer for an unknown
        # question. Curated FAQ queries score above this threshold; unrelated
        # text must fall through to clarification/operator routing.
        return [dict(self.docs[i], score=round(float(scores[i]), 4))
                for i in sorted(range(len(scores)), key=lambda i: -scores[i])[:limit]
                if scores[i] >= .18 and (not approved_only or self.docs[i].get('approved'))]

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
