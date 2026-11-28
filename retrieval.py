import json
from sklearn.feature_extraction.text import TfidfVectorizer
from classifier import DATA
class Knowledge:
    def __init__(self):
        self.docs=json.loads((DATA/'knowledge.json').read_text())
        self.vectorizer=TfidfVectorizer(analyzer='char_wb',ngram_range=(2,4),sublinear_tf=True)
        self.matrix=self.vectorizer.fit_transform([d['title']+' '+d['keywords']+' '+d['text'] for d in self.docs])
    def search(self,query,limit=4):
        scores=(self.matrix @ self.vectorizer.transform([query]).T).toarray().ravel()
        return [dict(self.docs[i],score=round(float(scores[i]),4)) for i in sorted(range(len(scores)),key=lambda i:-scores[i])[:limit] if scores[i]>=.08]
