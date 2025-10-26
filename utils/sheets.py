# utils/sheets.py
# Minimal helpers for the Member Form (reads Members/Tasks, writes Requests)

import json
import pandas as pd
import gspread
from gspread_dataframe import get_as_dataframe, set_with_dataframe
from google.oauth2.service_account import Credentials
from datetime import datetime
from dateutil import parser
import streamlit as st

# ---- Google Auth ----
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

def _client():
    """
    Auth from secrets:
      [gcp_service_account] = full JSON (as TOML table)  ✅
    """
    sa_info = st.secrets["gcp_service_account"]  # dict-like, not a string
    # (Optional) normalize private key if it came with literal \n
    if "private_key" in sa_info and "\\n" in sa_info["private_key"]:
        sa_info = dict(sa_info)
        sa_info["private_key"] = sa_info["private_key"].replace("\\n", "\n")

    creds = Credentials.from_service_account_info(sa_info, scopes=SCOPES)
    return gspread.authorize(creds)

def _open_spreadsheet():
    """
    Spreadsheet source from:
      [sheets].spreadsheet_key   (preferred if present)
      [sheets].spreadsheet_name  (fallback)
    """
    gc = _client()
    cfg = st.secrets["sheets"]
    key  = str(cfg.get("spreadsheet_key", "")).strip()
    name = str(cfg.get("spreadsheet_name", "")).strip()
    if key:
        return gc.open_by_key(key)
    if name:
        return gc.open(name)
    st.error("Configure [sheets].spreadsheet_key or spreadsheet_name in secrets.toml")
    st.stop()

def _ws(sh, title):         return sh.worksheet(title)
def _read_df(ws) -> pd.DataFrame:
    # Read like your original project: robust headers + drop empty rows
    df = get_as_dataframe(ws, evaluate_formulas=True, header=0).dropna(how="all")
    def _clean(c): return str(c).replace("\u00a0", " ").strip()
    df.columns = [_clean(c) for c in df.columns]
    return df

def _write_df(ws, df: pd.DataFrame):
    ws.clear()
    set_with_dataframe(ws, df, include_index=False, include_column_header=True)

def _ensure_cols(df: pd.DataFrame, cols):
    for c in cols:
        if c not in df.columns:
            df[c] = None
    return df

def _new_id(df: pd.DataFrame) -> int:
    if df.empty or "id" not in df.columns:
        return 1
    ids = pd.to_numeric(df["id"], errors="coerce")
    return int(pd.Series(ids).fillna(0).max()) + 1

# ---- Sheet/Column Names (exactly as in your big project) ----
SHEET_MEMBERS  = "Member_Data"
SHEET_TASKS    = "Tasks_Data"
SHEET_REQUESTS = "Requests"

# Members sheet columns
COL_AR_NAME = "الاسم باللغة العربي"
COL_STUD_ID = "الرقم الجامعي"
# ⚠️ In your big file, the members' department column is **English**:
COL_DEPT_MEMBERS = "Department"     # for Member_Data

# Tasks sheet columns (Arabic)
COL_TASK_NAME    = "المهمة"
COL_TASK_MINUTES = "المدة المقترحة ( بالدقائق)"
COL_TASK_DEPT    = "القسم"          # for Tasks_Data

# ---------------- Cached readers ----------------
@st.cache_data(ttl=60)
def _get_members_df() -> pd.DataFrame:
    sh = _open_spreadsheet()
    df = _read_df(_ws(sh, SHEET_MEMBERS))
    need = [COL_AR_NAME, COL_STUD_ID, COL_DEPT_MEMBERS]
    df = _ensure_cols(df, need)
    # Clean
    df[COL_AR_NAME]      = df[COL_AR_NAME].astype(str).str.replace("\u00a0"," ").str.strip()
    df[COL_DEPT_MEMBERS] = df[COL_DEPT_MEMBERS].astype(str).str.replace("\u00a0"," ").str.strip()
    # Normalize student id to a clean string
    def _norm_id(v):
        s = str(v).replace("\u00a0"," ").strip()
        if not s or s.lower() in {"nan","none"}: return ""
        num = pd.to_numeric(s, errors="coerce")
        if pd.isna(num): return s
        return str(int(num)) if float(num).is_integer() else str(num)
    df[COL_STUD_ID] = df[COL_STUD_ID].apply(_norm_id)
    return df.dropna(subset=[COL_AR_NAME, COL_DEPT_MEMBERS], how="any")

@st.cache_data(ttl=60)
def _get_tasks_df() -> pd.DataFrame:
    sh = _open_spreadsheet()
    df = _read_df(_ws(sh, SHEET_TASKS))
    need = [COL_TASK_NAME, COL_TASK_MINUTES, COL_TASK_DEPT]
    df = _ensure_cols(df, need)
    df[COL_TASK_DEPT]    = df[COL_TASK_DEPT].astype(str).str.strip()
    df[COL_TASK_NAME]    = df[COL_TASK_NAME].astype(str).str.strip()
    df[COL_TASK_MINUTES] = pd.to_numeric(df[COL_TASK_MINUTES], errors="coerce")
    return df.dropna(subset=need, how="any")

# ---------------- What the form needs ----------------
def list_departments():
    """
    Return departments list for the form.
    NOTE: Departments are taken from Member_Data **Department (English)** column.
    """
    mem = _get_members_df()
    return sorted(mem[COL_DEPT_MEMBERS].dropna().unique().tolist())

def list_members_by_dept(dept: str) -> pd.DataFrame:
    """Members filtered by Department (English) to match Member_Data."""
    mem = _get_members_df()
    return mem[mem[COL_DEPT_MEMBERS] == str(dept).strip()].copy()

def list_tasks_by_dept(dept: str) -> pd.DataFrame:
    """Tasks filtered by Arabic 'القسم' to match Tasks_Data."""
    tasks = _get_tasks_df()
    return tasks[tasks[COL_TASK_DEPT] == str(dept).strip()].copy()

def append_request_from_selection(dept: str, member_row: dict, task_row: dict, date_str: str):
    """
    Write a new pending request to Requests sheet using your original structure:
      id, name, member_id, date, hours, notes, status, hr_name, hr_notes, created_at, approved_at
    """
    sh = _open_spreadsheet()
    try:
        ws = _ws(sh, SHEET_REQUESTS)
    except Exception:
        ws = sh.add_worksheet(title=SHEET_REQUESTS, rows=1000, cols=11)
        ws.update('A1:K1', [[
            "id","name","member_id","date","hours","notes","status",
            "hr_name","hr_notes","created_at","approved_at"
        ]])

    df = _read_df(ws)
    df = _ensure_cols(df, [
        "id","name","member_id","date","hours","notes",
        "status","hr_name","hr_notes","created_at","approved_at"
    ])

    name_ar    = str(member_row.get(COL_AR_NAME) or "").strip()
    student_id = str(member_row.get(COL_STUD_ID) or "").strip()
    task_name  = str(task_row.get(COL_TASK_NAME) or "").strip()
    minutes    = float(task_row.get(COL_TASK_MINUTES) or 0.0)
    hours      = round(minutes / 60.0, 2)

    # Make ISO date
    date_iso = None
    if date_str:
        try:
            date_iso = parser.parse(date_str).date().isoformat()
        except Exception:
            date_iso = str(date_str)

    new_row = {
        "id":         _new_id(df),
        "name":       name_ar,
        "member_id":  student_id,
        "date":       date_iso,
        "hours":      hours,
        "notes":      f"{dept} - {task_name} - {int(minutes)} دقيقة",
        "status":     "pending",
        "hr_name":    None,
        "hr_notes":   None,
        "created_at": datetime.utcnow().isoformat(timespec="seconds"),
        "approved_at": None,
    }

    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    _write_df(ws, df)

    # Bust caches so dropdowns refresh if sheets changed
    st.cache_data.clear()
    return new_row["id"]
