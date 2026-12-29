import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

def words(s):
    return set(re.findall(r"[a-z0-9]+", s.casefold()))

def retrieve(chunks, question, k=5):
    """Hybrid local lexical retrieval: word TF-IDF, char TF-IDF and term overlap.
    Scores are rankings, not calibrated relevance probabilities."""
    if not chunks or not words(question): return []
    texts=[c["text"] for c in chunks]
    def score(**kwargs):
        try:
            v=TfidfVectorizer(sublinear_tf=True,**kwargs)
            matrix=v.fit_transform(texts)
            return (matrix @ v.transform([question]).T).toarray().ravel()
        except ValueError: return np.zeros(len(texts))
    w=score(ngram_range=(1,2),token_pattern=r"(?u)\b\w+\b")
    c=score(analyzer="char_wb",ngram_range=(3,5))
    q=words(question)-{"what","is","the","a","an","of","to","and","in","how","for","does","please"}
    if not q: q=words(question)
    overlap=np.array([len(q & words(x))/len(q) for x in texts])
    scores=.55*w+.25*c+.20*overlap
    order=np.argsort(-scores,kind="stable")
    return [dict(chunks[i],score=round(float(scores[i]),4),ref=f"S{rank+1}") for rank,i in enumerate([i for i in order if scores[i]>=.09][:k])]
