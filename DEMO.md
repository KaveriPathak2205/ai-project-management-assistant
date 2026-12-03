# Demo script (about 6 minutes)

Story: *"A project manager gets a schedule and a weekly report. Instead of reading both, they upload them
and ask the assistant what needs attention."*

## Before the demo (10 minutes earlier)
- [ ] `ollama list` shows `qwen3:4b` and `nomic-embed-text`.
- [ ] **Warm up the model**, because the first answer after a cold start can take minutes:
      `ollama run qwen3:4b "hello"`, then type `/bye`.
- [ ] Start the dashboard and the API (two terminals). Start n8n if you will show automation.
- [ ] In the dashboard: set status date to **30 Nov 2026**. Click **Load sample data**,
      **Load sample PDF report**, then ask one question so everything is loaded in memory.
- [ ] Delete old reports if the list looks cluttered. Close other heavy programs.

## The flow

| # | Do | Say | Expect |
|---|---|---|---|
| 1 | Show `data\sample` files, then upload the schedule and PDF in the sidebar | "Two real-world inputs: an Excel schedule and a PDF status report." | Green message: saved activities, indexed chunks |
| 2 | Point at **Upcoming milestones** | "Milestones and days left, straight from the schedule." | Site access (11 days), equipment procurement (18), commissioning plan |
| 3 | Show the **Risks** table | "Risk comes from fixed rules, not from the AI. Each flag has a reason and a source row." | Foundation design: High, overdue 10 days. Equipment procurement: High, 21 days later than plan |
| 4 | Show the KPI row | "High risk, overdue, milestones done, data completeness." | 6 activities, 2 high risk, 1 overdue |
| 5 | Ask: **Which activities are at risk of delay?** | "Now in plain language." | Answer plus a references table. Open a row to show the source |
| 6 | Ask: **Why is the equipment procurement delayed?** | "This one is only in the PDF, so it shows the document search." | Supplier delay, reference `sample_report.pdf, page 1` |
| 7 | Ask: **What is the project budget?** | "When it is not in the documents, it says so instead of guessing." | "I could not find this in the uploaded documents." |
| 8 | Click **Generate draft report**, open it, click **Approve** | "Reports are drafts until a person approves them." | Markdown report with risks, deadlines and sources |
| 9 | (Optional) In n8n, click **Run now** on *Weekly summary* and *Deadline reminder* | "The same thing runs on a schedule, with no code." | Draft report appears in the dashboard. Reminder lists 2 deadlines |

## Questions people ask, and honest answers
- **"Can the AI get a risk wrong?"** The AI does not decide risk. Rules do. The AI explains and answers questions, and every answer shows its sources so it can be checked.
- **"What if the model makes something up?"** References are built by the app, extracted facts need a matching quote on the page, and report summaries are rejected if they contain an unsupported number.
- **"Is the data sent anywhere?"** No. The model, search index and database all run on this computer.
- **"What does it cost?"** Nothing for the software. Check licences before real use (PyMuPDF is AGPL).
- **"What would you improve next?"** OCR for scanned reports, merging PDF-extracted activities into the dashboard, email notifications, and a bigger model on a stronger machine.

## If something goes wrong
| Problem | Fix |
|---|---|
| Answer takes minutes | Model was cold. Wait, and warm up next time |
| "Is Ollama running?" message | Start Ollama (tray icon or `ollama serve`) |
| "I could not find this" for something that is in the files | Click **Rebuild search index**. Use the activity's exact name in the question |
| Empty risk table | Check the sidebar status date. Rules use it, not today's date |
| n8n cannot read the file | Set `N8N_RESTRICT_FILE_ACCESS_TO` to the inbox folder, restart n8n |
| Port already in use | Close the old terminal, or use `--port 8001` and change the Settings node |
