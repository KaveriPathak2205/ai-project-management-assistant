# AI Project Management Assistant

Upload a project schedule (Excel) and a status report (PDF). The assistant shows milestones, deadlines,
risks and KPIs, answers questions with references, and drafts weekly reports. It runs fully on your own
computer with free software. No data leaves the machine.

**Use fictional data only** until your company has approved the tools and licences (see "Licences").

## How it works

```
Excel / PDF -> read + clean -> validate (Pydantic) -> SQLite
                                    |                     |
                                    |            rules: risk + KPIs  (plain Python, repeatable)
                                    v                     |
                  chunks -> embeddings -> ChromaDB        |
                                    |                     |
                 question -> search + rule results -> local model -> answer + references
                                                          |
                              reports (drafts, approval) <-+--- API (FastAPI) <-- n8n schedules
                                                          +--- dashboard (Streamlit)
```

Three rules the design follows:
1. **Rules decide risk, the model never does.** Every flag has a written reason.
2. **The app builds the references**, from stored file, sheet, row and page. The model cannot invent a source.
3. **Check the model's output.** Extracted facts need a matching quote on the page. Report summaries are
   dropped if they contain a number that is not in the facts.

## Setup (Windows)

1. Install Python 3.11+, and [Ollama](https://ollama.com). Both are free.
2. In the project folder:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements-local.txt
   ollama pull qwen3:4b
   ollama pull nomic-embed-text
   ```
3. Check everything: `python -m pytest -q` (all tests should pass, no Ollama needed).

## Hosted demo

A free hosted version shows the dashboard on sample data: risks, KPIs, milestones and report previews.
Questions to the documents and AI-written summaries need a local AI model, so they are switched off there.
See `DEPLOY.md`. Live demo: *[(add your link here after deploying)](https://ai-project-management-assistant2212.streamlit.app/)*

## Run

| What | Command |
|---|---|
| Dashboard | `python -m streamlit run dashboard\streamlit_app.py` |
| API (needed for n8n) | `python -m uvicorn app.api:app --port 8000`, docs at http://127.0.0.1:8000/docs |
| Automation | `npm install -g n8n@2`, then import the files in `n8n\` (see "n8n") |
| Score the Q&A | `python try_eval.py` (Ollama running, sample data loaded) |

## n8n

Needs Node.js 20.19 to 24.x. n8n only reads files from one allowed folder. Start it like this (cmd):
```
set N8N_RESTRICT_FILE_ACCESS_TO=C:\path\to\your\inbox
set N8N_DIAGNOSTICS_ENABLED=false
n8n start
```
Import the four files in `n8n\`. In each, the **Settings** node holds the API address and the project number.

## Folders

| Folder | Contents |
|---|---|
| `app\ingest` | Reading Excel and PDF, cleaning, validation |
| `app\rules` | Risk rules and KPIs |
| `app\ai` | Extraction from PDF, search index, question answering |
| `app\reports.py` | Report building and the summary check |
| `app\api.py`, `dashboard\` | The two ways to use it |
| `data\sample`, `data\eval` | Fictional sample files, scripted question set |
| `n8n\` | Workflow files |
| `tests\` | Automated tests (no Ollama needed) |

## Known limits

- Text in a PDF is searchable, but activities extracted from a PDF (`try_step8.py`) are not merged into the
  dashboard tables yet. The schedule in Excel is the source of truth for risks and KPIs.
- Scanned PDFs are rejected. OCR is not included.
- A 4B model on a CPU takes about a minute per answer, and can still misread a question. `try_eval.py`
  shows how often. Questions that name an activity exactly work best.
- Text dates like 01/02/2026 are ambiguous and are ignored with a warning. Use real Excel dates or YYYY-MM-DD.
- The API has no login. Keep it on 127.0.0.1.
- Changing `EMBED_MODEL` needs `data\chroma` deleted and the index rebuilt.

## Licences (check with your company before real use)

PyMuPDF is AGPL (commercial licence available). Ollama is MIT. qwen3:4b and nomic-embed-text are Apache 2.0.
n8n self-hosted Community edition is free under the Sustainable Use License (internal use).
