PlantLog-GPT — PDF Chat Edition
Fresh, CPU-friendly research prototype for industrial documentation, digital logs, and sensor screening. It runs in GitHub Codespaces on port 5000. No GPU, paid vector database, model download, or API key is needed to use local retrieval.
Important: This is a new implementation based on the known PlantLog-GPT architecture, not a byte-for-byte copy of the inaccessible old Codespace. It is NOT a real operational safety system. Use synthetic or explicitly approved data and keep the port private.
1. Start with a new GitHub repository
Extract this ZIP on your computer. The extracted folder contains `app.py`, `web_app.py`, `.devcontainer` and other folders. This folder's contents must be at the repository root, not inside a second nested folder.
Create a new private repository at https://github.com/new . Do not initialize with README if pushing from an existing local folder.
Open a terminal in the extracted folder. If Git is installed and authenticated, run the following, replacing the URL with your repository:
```bash
   git init -b main
   git add .
   git commit -m "Initial PlantLog-GPT project"
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
   git push -u origin main
   ```
Alternatively, use GitHub Desktop to publish this local folder as a private GitHub repository. Ensure hidden files, including `.devcontainer/devcontainer.json` and `.gitignore`, are included. Do not upload your API key or actual plant data.
On GitHub open the repository → Code → Codespaces → Create codespace on main.
Wait until the automatic setup command completes. It creates a virtual environment, installs requirements and executes the test suite.
In the Codespaces terminal run:
```bash
   bash scripts/run.sh
   ```
Open the Ports tab, find port 5000, and click its globe/browser button. If it is not listed, click Forward a Port and enter 5000. Keep visibility Private.
Click Load synthetic demo on the overview page. The knowledge base, ask, screening, and logsheet workflows work without Gemini.
If setup is interrupted, run:
```bash
bash scripts/setup.sh
bash scripts/run.sh
```
Stop the running server using Ctrl+C in the terminal.
2. Gemini API free tier (optional)
Open https://aistudio.google.com/apikey and create/copy an API key in an eligible free-tier project. Do not paste it into the source code, repository, chat, screenshots, or logs. Google may limit free-tier access by account/project. There is no guarantee of availability or unlimited calls.
In GitHub, open your account Settings → Codespaces → Secrets → New secret (https://github.com/settings/codespaces). Name it `GEMINI_API_KEY`. Paste the value and authorize the intended repository. Restart the Codespace after editing secrets.
In the Codespaces terminal:
```bash
   export GEMINI_ENABLED=1
   export GEMINI_MODEL=gemini-3.5-flash-lite
   bash scripts/run.sh
   ```
The model is configurable because Google changes model access. If your account has a different free-tier text model available, set its exact model ID in `GEMINI_MODEL`. Check https://aistudio.google.com/ and https://ai.google.dev/gemini-api/docs/models.
In the UI, go to Ask PlantLog, enter a question, check Generate answer with Gemini and the separate data-sharing consent. The backend retrieves up to eight complete page/passages by default and sends the selected evidence (within an 80,000-character context budget), recent user questions where relevant, filenames and page locations to Gemini. Otherwise the app stays entirely local.
Test with the demo question: What does the demo note say about pressure drift?
If the request returns 401/403/404/429, the UI explains the issue and displays local evidence. It does not automatically upgrade billing, switch to another provider, retry aggressively or expose credentials. A model may be visible in AI Studio yet unavailable to your project.
Optional: copy `.env.example` to `.env` for local development, edit the settings privately; `.env` is ignored by Git. The environment takes precedence.
Google's free-tier data handling differs from paid-tier data handling. Review the current terms https://ai.google.dev/gemini-api/terms before sending anything outside your organization. Do not transmit proprietary industrial records unless your organization permits it. This app is not the Gemini consumer chat website.
3. Project workflow
Module	What it does
Knowledge base	Extracts text from PDF/DOCX/TXT/MD/JSON/YAML/XML/SQL/CSV/XLSX. Keeps each text PDF page intact, preserves paragraph layout, and locates other passages by source. SHA-256 prevents identical uploads.
Local retrieval	Hybrid word TF-IDF, character TF-IDF and query-term overlap with ranked excerpts. No cloud embedding cost. Not neural semantic retrieval.
Gemini generation	Calls the Gemini REST API only on request and explicit data consent. Builds evidence-only prompt, requests up to 8,192 output tokens, checks the API finish reason, attempts one bounded continuation on token-limit stops, validates cited source IDs, and falls back to full retrieved evidence. Citation validation checks IDs, not factual entailment.
Sensor data	Stores separate train and test CSVs in SQLite; records role, file digest, and column names.
Evaluation	Fits Isolation Forest on training rows only, imputes test missing values with training medians, flags test deviations, optionally computes label-based accuracy, macro F1, confusion matrix and class metrics.
Digital logsheet	Operator, shift, equipment, observation, review status; CSV export.
Reviews	Stores answer, question, human verdict and notes. Feedback does not train the LLM or automatically update knowledge.
NOBOOM or your plant dataset
Extract your authorized dataset first. Do not upload an entire arbitrary ZIP or restricted source data to GitHub. Select your experiment/process. Split by experiment, not randomly by sensor row. Upload development YAML fault descriptions under Knowledge; held-out ground-truth YAML must never go into retrieval. Upload separate sensor CSV files under training and test. The UI accepts up to 20,000 rows per CSV and 12 MB per file. Use appropriate separate experiments and, if needed, segment files before uploading. Only a single training CSV and a single test CSV are selected per analysis. Prepare compatible numeric features and compatible units yourself.
In Sensor analysis select train/test, type shared sensor column names separated by commas (e.g. `temperature,pressure,flow` for the demo) and optionally specify a binary test-label column (demo: `label`). ID/time/class/fault-like columns are rejected as features; manually exclude other diagnosis/target-derived columns. Train on representative reference data (preferably verified normal operation). Contamination is an experimental assumption and not a plant threshold. Test metrics accept labels 0/1, normal/fault and related explicit binary values; unrecognized labels are excluded and counted. For the demo training/test come from separate synthetic samples. Real experiment leakage prevention remains the researcher's responsibility: the app blocks exact duplicate files, not near duplicates.
Anomaly flags are statistical, not fault diagnoses or safety alarms; the largest deviations are descriptive standardized differences, not causal or SHAP explanations. This baseline does not do regime-specific clustering, rolling windows, automatic experiment discovery, or calibrated uncertainty. Use it for academic demonstration, not plant control.
4. Files & runtime
```
.devcontainer/devcontainer.json   Codespaces Python image + port 5000 + setup
scripts/setup.sh                 virtual environment, dependencies, tests
scripts/run.sh                   starts the web server
web_app.py / app.py               FastAPI routes and compatibility entry point
database/store.py                 SQLite structured storage
retrieval/ingest.py               document parsing and chunking
retrieval/search.py               local ranking
generation/gemini.py              Gemini API + error handling
evaluation/anomaly.py             train/test Isolation Forest + metrics
static/                          complete responsive web interface
data/demo/                       explicitly synthetic examples
tests/test_project.py             automated checks
```
Database is created automatically at `runtime/plantlog.db`; it persists in the current Codespace and is excluded from Git. It will not automatically move to another Codespace, and can be lost when the Codespace is deleted. Export log CSV or securely back up the database if needed. No real datasets or secrets are bundled.
The app is designed for a single user in a private Codespace; it does not implement a multi-user permission system. Keep port visibility private. Uploaded files are parsed locally; the PDF original and extracted pages are stored locally for clickable page citations; other document types store extracted text rather than the original binary. Scanned PDFs and images require prior OCR; SQL is just text, not executed. Large or hostile uploads are not supported. Use trusted inputs only. The normal app does not require a dedicated Qdrant server, BGE, GPU or the Google SDK; they have been intentionally replaced by local hybrid lexical retrieval and Gemini REST.
5. Verify and troubleshoot
```bash
.venv/bin/python -m unittest discover -s tests -v
curl http://localhost:5000/api/health
```
Interactive API docs: add `/docs` to your forwarded application URL.
Missing Python packages: rerun setup.
Port already in use: stop the earlier server (Ctrl+C); otherwise forward another port and set `PORT`.
404 on an old Codespace URL: open the current Codespace's Ports tab; forwarded URLs change between Codespaces.
Gemini disabled: set the API key secret, export GEMINI_ENABLED=1, restart server.
No matching evidence: upload relevant knowledge documents; test sensor CSVs aren't searched by the chat.
Don't use real plant documents without permission. Gemini and local retrieval can both produce incomplete or irrelevant results; verify independently.
6. Test scope
Automated tests use isolated temporary databases and exercise web routes, actual multi-page synthetic PDF ingestion and original PDF retrieval, page citations, legacy re-indexing, follow-up queries, missing evidence, duplicate prevention, local retrieval, Gemini consent/fallback, mocked HTTP response validation and bounded continuation, train/test screening and label exclusion, log export and review storage. Real Gemini service calls depend on your own project credentials, free quota and model availability. The live Codespaces container and actual plant dataset were not available during this rebuild.

7. Upgrade an existing Codespace to PDF Chat Edition
Stop the old server with Ctrl+C. Back up your existing repository and the local runtime database first, then replace the project source files with the contents of this ZIP. Do NOT delete `runtime/plantlog.db`, your `.env`, or Codespaces secrets. The database automatically migrates on launch. Run `bash scripts/setup.sh`, then `bash scripts/run.sh`. Re-upload each previously indexed PDF from your original files: older entries are replaced with full-page extraction and the original PDF without duplicating the document. The original PDF was not stored by v2, so it cannot be recovered from its index alone.
Use Knowledge base → Upload → Knowledge / reference. Test with the synthetic PDF in `tests/fixtures/synthetic_manual.pdf` and ask "What is pressure drift?" Open the [S1] citation or expand its source card and click the original PDF page link. You may restrict retrieval to a specific file. Follow-up questions reuse up to four recent questions in the browser session. New conversation clears those questions and the visible chat; review history remains in SQLite. Chat history is not persistent through refresh.
The UI shows full retrieved pages and does not limit answer text or paragraph height. PDF extraction retains layout where pypdf can read it, but text order, charts, tables, scanned documents and multi-column layouts may require OCR or manual verification. Page references are physical PDF pages, not printed page numbers. Retrieval is lexical ranking with neighboring pages, not exhaustive document QA or semantic embeddings; it may miss relevant evidence. No claim of perfect factual accuracy is made. Gemini can still make mistakes; check source references. When no matching evidence is found, the app refuses to invent a response. A Gemini API error, output limit after a single continuation, or invalid citation IDs triggers full local evidence instead of showing an unfinished generated answer. `GEMINI_MAX_OUTPUT_TOKENS` defaults to 8192 (configurable from 2048 to 16384). A continuation consumes a second request, so actual free-tier quotas still apply.
