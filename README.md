# HDB AI Minutes of Meeting Web App

This is a browser-based Streamlit web app that helps HDB Project Managers generate formal Minutes of Meeting using the official bank MoM template.

## What the app does

- Collects meeting basic details, attendance, notes, agenda items, decisions, actions, previous follow-up, and special instructions.
- Uses the HDB MoM assistant prompt provided by Omar.
- Checks missing information before generating the final MoM.
- Converts rough PM notes into formal banking language.
- Exports the generated MoM as a Word file using `HDB_MoM_Template.docx`.
- Does not invent attendees, owners, dates, decisions, or action items.

## Files

- `app.py` — the Streamlit web app.
- `prompts.py` — the exact assistant prompt and generation prompts.
- `mom_generator.py` — fills the official Word template.
- `HDB_MoM_Template.docx` — the official bank MoM template.
- `.streamlit/config.toml` — HDB green theme configuration.
- `requirements.txt` — Python dependencies.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then open the local URL shown in the terminal.

## Deploy as an easy-access web app

### Option 1: Streamlit Community Cloud

1. Upload this folder to a private GitHub repository.
2. Open Streamlit Community Cloud.
3. Create a new app and select `app.py`.
4. Add your API key in **Secrets**:

```toml
OPENAI_API_KEY="sk-..."
```

5. Share the generated app URL with PMs.

### Option 2: Internal server

Run:

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8501 --server.address 0.0.0.0
```

Then ask IT to expose the server internally.

## User flow

1. PM fills the form.
2. PM clicks **Check Missing Information**.
3. PM answers missing questions.
4. PM clicks **Generate MoM Word File**.
5. PM downloads the final Word MoM.
