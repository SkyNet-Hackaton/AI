import json
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import MultiLabelBinarizer
DATA=Path(__file__).parent/'data'
class LocalDecisionModel:
    """Trainable one-vs-rest intent classifier. Probabilities are not calibrated."""
    def __init__(self):
        data=json.loads((DATA/'train.json').read_text()); x=[]; y=[]
        for label, samples in data.items():
            for s in samples: x.append(s); y.append([label])
        self.labels=MultiLabelBinarizer(); targets=self.labels.fit_transform(y)
        self.vectorizer=TfidfVectorizer(analyzer='char_wb',ngram_range=(2,5),sublinear_tf=True)
        self.model=OneVsRestClassifier(LogisticRegression(C=15,class_weight='balanced',max_iter=500,random_state=42))
        self.model.fit(self.vectorizer.fit_transform(x),targets)
    def probabilities(self,text):
        scores=self.model.predict_proba(self.vectorizer.transform([text]))[0]
        return {str(k):float(v) for k,v in zip(self.labels.classes_,scores)}
