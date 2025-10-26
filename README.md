# Member Form (Streamlit + Google Sheets)

A minimal one-page form for submitting member hours. Data is stored in Google Sheets.

## Folders
- `app.py`: Single-page Streamlit UI (Arabic labels, English comments).
- `utils/sheets.py`: Google Sheets helpers (read/write).
- `.streamlit/secrets.toml`: Service Account JSON + sheet names (fill with your values).

## Quick Start
```bash
uv venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
. .venv/bin/activate
uv pip install -r requirements.txt
streamlit run app.py
```

## Google Sheets
Create a spreadsheet with these worksheets:
- `Member_Data` headers: `القسم | الاسم باللغة العربي | البريد | الرقم الوظيفي`
- `Tasks_Data` headers: `القسم | المهمة | المدة المقترحة ( بالدقائق)`
- `Requests` will be created automatically on first submit (or create with header row).

## Secrets
Fill `.streamlit/secrets.toml` with your Service Account JSON and sheet names.
Do **not** commit secrets.
