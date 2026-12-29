import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from web_app import create_app
from generation.gemini import generate,GeminiError

class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.client=TestClient(create_app(Path(self.tmp.name)/"test.db"))
    def tearDown(self):
        self.client.close(); self.tmp.cleanup()
    def demo(self):
        self.assertEqual(self.client.post("/api/demo").status_code,200)
    def test_home_and_health(self):
        r=self.client.get("/"); self.assertEqual(r.status_code,200); self.assertIn("PlantLog-GPT",r.text)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)
        self.assertEqual(self.client.get("/api/health").json()["status"],"ok")
    def test_empty_and_upload(self):
        self.assertEqual(self.client.post("/api/ask",json={"question":"pressure drift"}).json()["mode"],"no_evidence")
        files={"file":("note.txt",b"Pressure drift is a deviation from historic sensor observations.")}
        r=self.client.post("/api/upload",data={"role":"knowledge"},files=files)
        self.assertEqual(r.status_code,200)
        again=self.client.post("/api/upload",data={"role":"knowledge"},files=files)
        self.assertTrue(again.json()["duplicate"])
        r=self.client.post("/api/ask",json={"question":"pressure drift"}).json()
        self.assertEqual(r["mode"],"local"); self.assertIn("[S1]",r["answer"])
    def test_gemini_consent_and_fallback(self):
        self.demo()
        with patch("web_app.generate") as g:
            r=self.client.post("/api/ask",json={"question":"pressure drift","use_gemini":True}).json()
            g.assert_not_called(); self.assertEqual(r["mode"],"local")
            g.side_effect=GeminiError("quota reached")
            r=self.client.post("/api/ask",json={"question":"pressure drift","use_gemini":True,"approved_data":True}).json()
            self.assertIn("quota",r["warning"])
            g.side_effect=None; g.return_value="Pressure drift is a historical deviation [S1]."
            r=self.client.post("/api/ask",json={"question":"pressure drift","use_gemini":True,"approved_data":True}).json()
            self.assertEqual(r["mode"],"gemini")
    def test_anomaly_and_label_exclusion(self):
        self.demo()
        ds=self.client.get("/api/datasets").json()
        train=next(x for x in ds if x["role"]=="train")
        test=next(x for x in ds if x["role"]=="test")
        args={"train_id":train["id"],"test_id":test["id"],"features":["temperature","pressure","flow"],"label":"label"}
        response=self.client.post("/api/analyze",json=args)
        self.assertEqual(response.status_code,200,response.text)
        result=response.json(); self.assertEqual(result["test_rows"],40); self.assertGreater(result["review_count"],0); self.assertEqual(result["metrics"]["evaluated_rows"],40)
        self.assertEqual(self.client.post("/api/analyze",json=args|{"features":["label"]}).status_code,400)
        self.assertEqual(self.client.post("/api/analyze",json=args|{"test_id":train["id"]}).status_code,400)
    def test_duplicate_split_blocked(self):
        f={"file":("s.csv",b"temperature,pressure\n1,2\n3,4\n")}
        self.assertEqual(self.client.post("/api/upload",files=f,data={"role":"train"}).status_code,200)
        self.assertEqual(self.client.post("/api/upload",files=f,data={"role":"test"}).status_code,400)
        self.assertEqual(self.client.post("/api/upload",files=f,data={"role":"knowledge"}).status_code,400)
    def test_log_feedback_export(self):
        log={"operator":"test","shift":"Morning","equipment":"simulator","observation":"=1+1","status":"Observed"}
        self.assertEqual(self.client.post("/api/logs",json=log).status_code,200)
        self.assertEqual(len(self.client.get("/api/logs").json()),1)
        self.assertIn("'=1+1",self.client.get("/api/logs.csv").text)
        self.assertEqual(self.client.post("/api/feedback",json={"question":"q","answer":"a","verdict":"Accepted"}).status_code,200)
        self.assertEqual(len(self.client.get("/api/feedback").json()),1)
    def test_demo_idempotent(self):
        self.demo(); self.demo()
        self.assertEqual(len(self.client.get("/api/documents").json()),1)
        self.assertEqual(len(self.client.get("/api/datasets").json()),2)
    def test_gemini_transport_and_validation(self):
        source=[{"ref":"S1","name":"note","location":"p1","text":"evidence"}]
        def mock_response(text):
            return io.BytesIO(json.dumps({"candidates":[{"content":{"parts":[{"text":text}]}}]}).encode())
        with patch.dict(os.environ,{"GEMINI_ENABLED":"1","GEMINI_API_KEY":"test-only","GEMINI_MODEL":"gemini-3.5-flash-lite"}):
            with patch("urllib.request.urlopen",return_value=mock_response("Evidence [S1]")) as u:
                self.assertEqual(generate("question",source),"Evidence [S1]")
                req=u.call_args.args[0]
                self.assertEqual(req.get_header("X-goog-api-key"),"test-only")
                self.assertIn(":generateContent",req.full_url)
            with patch("urllib.request.urlopen",return_value=mock_response("Unsupported [S9]")):
                with self.assertRaises(GeminiError): generate("question",source)

if __name__=="__main__": unittest.main()
