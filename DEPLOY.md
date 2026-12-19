# Deploying the hosted demo (free)

The hosted demo is the dashboard with sample data and **no local AI**: no uploads, no Q&A, no AI summaries.
The AI parts need Ollama, which free hosting cannot run. The full version runs on your own computer
(see README.md).

## 1. Push the latest code to GitHub
```
git add .
git commit -m "Add hosted demo mode"
git push
```

## 2. Deploy on Streamlit Community Cloud
1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app**, then choose your repository (`ai-project-management-assistant`), branch `main`.
3. Main file path: `dashboard/streamlit_app.py`
4. Click **Advanced settings**:
   - Python version: 3.12
   - Secrets: paste exactly this line
     ```
     PM_DEMO_MODE = "1"
     ```
5. Click **Deploy**. The first start takes a few minutes. You get a link ending in `.streamlit.app`.

The app installs from `requirements.txt` in the repo root, which holds only the light packages the demo needs.

## 3. Check it
- Sidebar shows the project name (locked) and status date only. No upload box.
- Metrics: 6 activities, 2 high risk.
- "Preview report (not saved)" shows a report.

## 4. After deploying
Add the link to README.md ("Hosted demo"), to your LinkedIn project (Project URL) and to your CV.

## If it fails
| Problem | Fix |
|---|---|
| "No module named ..." in the logs | Add that package to `requirements.txt`, commit, push |
| App shows an upload box and an Ask button | The secret is missing. Add `PM_DEMO_MODE = "1"` in the app's settings |
| Error about Python version | Delete the app and redeploy with Python 3.12 |
