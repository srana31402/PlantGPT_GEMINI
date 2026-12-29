import csv
import io
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from config import ROOT,DB_PATH,MAX_BYTES
from database.store import Store
from retrieval.ingest import extract,parse_csv,digest
from retrieval.search import retrieve
from generation.gemini import generate,enabled,GeminiError,DEFAULT_MODEL
from evaluation.anomaly import analyze

class Question(BaseModel):
    question: str = Field(min_length=3,max_length=1500)
    use_gemini: bool=False
    approved_data: bool=False
    k: int=Field(default=8,ge=1,le=12)
    history:list[str]=Field(default_factory=list,max_length=4)
    document_id:int|None=None

class Analysis(BaseModel):
    train_id:int
    test_id:int
    features:list[str]
    label:str|None=None
    contamination:float=Field(default=.05,gt=0,le=.5)

class Log(BaseModel):
    operator:str=Field(min_length=1,max_length=100)
    shift:Literal["Morning","Evening","Night","Other"]
    equipment:str=Field(min_length=1,max_length=100)
    observation:str=Field(min_length=1,max_length=2000)
    status:Literal["Observed","Needs review","Reviewed"]

class Feedback(BaseModel):
    question:str=Field(min_length=1,max_length=1500)
    answer:str=Field(min_length=1,max_length=160000)
    verdict:Literal["Accepted","Needs correction"]
    note:str=Field(default="",max_length=2000)

def create_app(path=DB_PATH):
    app=FastAPI(title="PlantLog-GPT",version="3.0")
    store=Store(path)
    app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
    @app.get("/")
    def index(): return FileResponse(ROOT/"static"/"index.html")
    @app.get("/api/health")
    def health():
        return {"status":"ok","gemini_enabled":enabled(),"model":os.getenv("GEMINI_MODEL",DEFAULT_MODEL)}
    @app.get("/api/documents")
    def documents(): return store.documents()
    @app.get("/api/documents/{docid}/pdf")
    def original_pdf(docid:int):
        data=store.pdf(docid)
        if data is None: raise HTTPException(404,"Original PDF unavailable. Re-upload it to enable page links.")
        return Response(data,media_type="application/pdf",headers={"Content-Disposition":"inline","X-Content-Type-Options":"nosniff","Cache-Control":"private, no-store"})
    @app.get("/api/datasets")
    def datasets(): return store.datasets()
    @app.post("/api/upload")
    def upload(file:UploadFile=File(...),role:Literal["knowledge","train","test"]=Form(...)):
        name=Path(file.filename or "file").name
        data=file.file.read(MAX_BYTES+1)
        if not data or len(data)>MAX_BYTES: raise HTTPException(400,"File must be nonempty and no larger than 12 MB.")
        try:
            if role=="knowledge":
                # Test data already registered must never enter retrieval.
                with store.connect() as db:
                    if db.execute("SELECT 1 FROM datasets WHERE digest=?",(digest(data),)).fetchone():
                        raise ValueError("Sensor dataset cannot also be indexed as knowledge.")
                return store.add_document(name,digest(data),extract(name,data),pdf_content=data if name.lower().endswith(".pdf") else None)
            if not name.lower().endswith(".csv"): raise ValueError("Sensor datasets must be CSV.")
            with store.connect() as db:
                if role=="test" and db.execute("SELECT 1 FROM documents WHERE digest=?",(digest(data),)).fetchone():
                    raise ValueError("This file is already indexed as knowledge and cannot be held-out test data.")
            return store.add_dataset(name,role,digest(data),parse_csv(data))
        except ValueError as exc: raise HTTPException(400,str(exc)) from None
        except Exception: raise HTTPException(400,"Could not parse file. Check its format and contents.") from None
    @app.post("/api/ask")
    def ask(query:Question):
        if any(len(q)>1500 for q in query.history): raise HTTPException(400,"History question is too long.")
        sources=retrieve(store.chunks(),query.question,query.k,history=query.history,document_id=query.document_id)
        if not sources: return {"answer":"No sufficiently matching indexed evidence. Upload a relevant document or revise the question.","sources":[],"mode":"no_evidence"}
        local="Full retrieved evidence (not a generated answer):\n\n"+"\n\n".join(f'[{s["ref"]}] {s["name"]} — {s["location"]}\n{s["text"]}' for s in sources)
        response={"answer":local,"sources":sources,"mode":"local"}
        if query.use_gemini:
            if not query.approved_data:
                response["warning"]="Confirm that selected evidence and question can be sent to Gemini."
            else:
                # Explicit bounded context for free-tier use; leave every displayed page whole.
                selected=[]
                budget=80000
                for src in sources:
                    if len(src["text"])<=budget:
                        selected.append(src);budget-=len(src["text"])
                if not selected:
                    response["warning"]="Full selected pages exceed the Gemini context budget. Showing local pages."
                else:
                    try:
                        prompt=query.question
                        if query.history:
                            prompt+="\nPrevious user questions (context only): "+" | ".join(query.history[-2:])
                        response.update(answer=generate(prompt,selected),mode="gemini")
                        if len(selected)<len(sources):
                            response["warning"]="Some complete pages were not sent due to the context budget; all retrieved pages remain visible."
                    except GeminiError as exc:
                        response["warning"]=str(exc)+" Showing full local evidence instead."
        return response
    @app.post("/api/analyze")
    def analysis(request:Analysis):
        try:
            train=store.dataset(request.train_id); test=store.dataset(request.test_id)
            if train["role"]!="train" or test["role"]!="test" or train["digest"]==test["digest"]:
                raise ValueError("Select separate training and test datasets.")
            return analyze(train["rows"],test["rows"],request.features,request.label,request.contamination)
        except ValueError as exc: raise HTTPException(400,str(exc)) from None
    @app.get("/api/logs")
    def logs(): return store.logs()
    @app.post("/api/logs")
    def save_log(log:Log): return {"id":store.add_log(**log.model_dump())}
    @app.get("/api/logs.csv")
    def logs_csv():
        out=io.StringIO()
        fields=["id","created","operator","shift","equipment","observation","status"]
        writer=csv.DictWriter(out,fieldnames=fields); writer.writeheader()
        def safe(v):
            return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r")) else v
        writer.writerows({k:safe(v) for k,v in row.items()} for row in store.logs())
        return StreamingResponse(iter([out.getvalue()]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=plantlog.csv"})
    @app.post("/api/feedback")
    def feedback(item:Feedback): return {"id":store.add_feedback(**item.model_dump())}
    @app.get("/api/feedback")
    def feedback_list(): return store.feedback()
    @app.post("/api/demo")
    def demo():
        for file in sorted((ROOT/"data"/"demo").iterdir()):
            if not file.is_file(): continue
            data=file.read_bytes()
            if file.suffix==".txt": store.add_document(file.name,digest(data),extract(file.name,data))
            elif file.suffix==".csv": store.add_dataset(file.name,"train" if file.name.startswith("train") else "test",digest(data),parse_csv(data))
        return {"status":"ok"}
    return app

if __name__=="__main__":
    import uvicorn
    uvicorn.run(create_app(),host="0.0.0.0",port=int(os.getenv("PORT","5000")))
