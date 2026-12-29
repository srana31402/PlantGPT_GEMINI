import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

STOP={"what","is","the","a","an","of","to","and","in","how","for","does","please","explain","describe","tell","about","give","me","it","this","that","more","details","detail","with","can","you","are","from","pdf","document","according","all"}
def words(s):
    return set(re.findall(r"[a-z0-9]+",s.casefold()))

def retrieve(chunks,question,k=8,history=None,document_id=None):
    """Rank full pages / intact paragraphs. Include limited adjacent pages on
    relevant PDF hits, keeping source IDs and physical page numbers intact."""
    chunks=[c for c in chunks if document_id is None or c.get("document_id")==document_id]
    if not chunks: return []
    q=words(question)-STOP
    # Only use the previous topic when the follow-up is short/referential.
    history=history or []
    context=question
    if history and (len(q)<=3 or words(question)&{"it","that","this","above","more","previous"}):
        context=question+" "+history[-1]
        q=words(context)-STOP
    if not q: return []
    texts=[c["text"] for c in chunks]
    def score(**kwargs):
        try:
            v=TfidfVectorizer(sublinear_tf=True,**kwargs)
            matrix=v.fit_transform(texts)
            return (matrix @ v.transform([context]).T).toarray().ravel()
        except ValueError: return np.zeros(len(texts))
    w=score(ngram_range=(1,2),token_pattern=r"(?u)\b\w+\b")
    c=score(analyzer="char_wb",ngram_range=(3,5))
    overlap=np.array([len(q&words(t))/len(q) for t in texts])
    scores=.55*w+.20*c+.25*overlap
    order=np.argsort(-scores,kind="stable")
    hits=[int(i) for i in order if scores[i]>=.055 and overlap[i]>0]
    if not hits: return []
    chosen=[]
    def add(i,kind):
        if i not in [x[0] for x in chosen] and len(chosen)<k:
            chosen.append((i,kind))
    # Reserve space for page context, prioritize strongest direct matches.
    for i in hits[:max(1,k-2)]: add(i,"match")
    page_map={}
    for i,ch in enumerate(chunks):
        match=re.fullmatch(r"page (\d+)",ch.get("location",""))
        if match and ch.get("index_version",1)>=2:
            page_map[(ch.get("document_id"),int(match.group(1)))]=i
    for i in hits[:2]:
        ch=chunks[i]; match=re.fullmatch(r"page (\d+)",ch.get("location",""))
        if match:
            page=int(match.group(1))
            for p in (page+1,page-1):
                neighbor=page_map.get((ch.get("document_id"),p))
                if neighbor is not None: add(neighbor,"adjacent page")
    for i in hits: add(i,"match")
    # No text is truncated. The source itself remains available even if too
    # large for the Gemini prompt; API layer uses an explicit context budget.
    results=[]
    for rank,(i,kind) in enumerate(chosen,1):
        ch=dict(chunks[i],score=round(float(scores[i]),4),ref=f"S{rank}",kind=kind)
        match=re.fullmatch(r"page (\d+)",ch.get("location",""))
        if match and ch.get("has_pdf"):
            ch["pdf_url"]=f"/api/documents/{ch['document_id']}/pdf#page={match.group(1)}"
        results.append(ch)
    return results
