"""Reads a project schedule from Excel and cleans it."""
import re
from datetime import date, datetime

import pandas as pd

# Our standard names, and the header variants we accept for each.
COLUMN_MAP = {
    "id": ["id", "activity id"],
    "activity": ["activity", "task", "activity name"],
    "owner": ["owner", "responsible"],
    "milestone": ["milestone", "is milestone"],
    "planned_finish": ["planned finish", "planned end", "baseline finish"],
    "forecast_finish": ["forecast finish", "forecast", "forecast end"],
    "actual_finish": ["actual finish", "actual end"],
    "percent_complete": ["% complete", "percent complete", "progress"],
    "blocker": ["blocker", "issue", "blocked by"],
}
DATE_COLUMNS = ["planned_finish", "forecast_finish", "actual_finish"]
MAX_NOTES = 8


def _standardise_headers(df: pd.DataFrame) -> pd.DataFrame:
    lookup = {v: std for std, variants in COLUMN_MAP.items() for v in variants}
    renamed = {}
    for col in df.columns:
        key = str(col).strip().lower()
        if key in lookup:
            renamed[col] = lookup[key]
    return df.rename(columns=renamed)


def _to_date(value, notes: list, row: int, column: str):
    """Real Excel dates pass through. Text dates must be unambiguous, otherwise they are ignored
    with a note, because guessing day/month order would silently give wrong deadlines."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        value = pd.to_datetime(value, errors="coerce")
        return None if pd.isna(value) else value.date()
    text = value.strip()
    if not text:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}([ T].*)?", text):
            return pd.Timestamp(text).date()
        m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", text)
        if m:
            a, b, year = int(m[1]), int(m[2]), int(m[3])
            if a > 12 or a == b:
                return date(year, b, a)                 # day first
            if b > 12:
                return date(year, a, b)                 # month first
            notes.append(f"row {row}: the date '{text}' in {column.replace('_', ' ')} is ambiguous "
                         f"(day/month or month/day) and was ignored. Use YYYY-MM-DD or real Excel dates.")
            return None
    except ValueError:
        pass
    notes.append(f"row {row}: could not read the date '{text[:30]}' in {column.replace('_', ' ')}.")
    return None


def _clean_percent(series: pd.Series, source_rows: pd.Series, notes: list) -> pd.Series:
    """Accepts 85, 85.0, "85%" and Excel percent cells (stored as 0.85)."""
    values, explicit = [], []
    for v in series:
        if isinstance(v, str):
            t = v.strip()
            has_sign = t.endswith("%")
            num = pd.to_numeric(t.rstrip("%").strip().replace(",", "."), errors="coerce")
            values.append(num)
            explicit.append(has_sign)
        else:
            values.append(pd.to_numeric(v, errors="coerce"))
            explicit.append(False)
    out = pd.Series(values, index=series.index, dtype="float64")
    plain = out[[not e for e in explicit]].dropna()
    # Excel stores a cell formatted as 85% as the number 0.85.
    if len(plain) and plain.max() <= 1 and ((plain > 0) & (plain < 1)).any():
        mask = pd.Series([not e for e in explicit], index=series.index) & out.notna()
        out[mask] = out[mask] * 100
        notes.append("The progress column looked like fractions (0.85 = 85%), so values were multiplied by 100.")
    return out


def load_schedule(path: str, sheet: str = "Schedule") -> pd.DataFrame:
    book = pd.ExcelFile(path)
    names = book.sheet_names
    if sheet in names:
        use = sheet
    elif len(names) == 1:
        use = names[0]                                   # a single sheet: no need to insist on its name
    else:
        raise ValueError(f"Sheet '{sheet}' not found. Sheets in this file: {', '.join(names)}")
    df = _standardise_headers(book.parse(use))

    missing = [c for c in ("activity", "planned_finish") if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    # Keep the Excel row number so every record can point to its source.
    # Row 1 is the header, so the first data row is row 2.
    df["source_row"] = df.index + 2
    df = df.dropna(how="all", subset=[c for c in df.columns if c != "source_row"])   # skip blank rows

    notes: list[str] = []
    for col in DATE_COLUMNS:
        if col in df.columns:
            df[col] = [_to_date(v, notes, r, col) for v, r in zip(df[col], df["source_row"])]

    if "percent_complete" in df.columns:
        df["percent_complete"] = _clean_percent(df["percent_complete"], df["source_row"], notes)

    if "milestone" in df.columns:
        df["milestone"] = df["milestone"].astype(str).str.strip().str.lower().isin(["yes", "y", "true", "1"])

    if "id" in df.columns:
        ids = df["id"].dropna().astype(str).str.strip()
        dupes = ids[ids.duplicated(keep=False)]
        for code in dict.fromkeys(dupes):
            rows = df.loc[dupes[dupes == code].index, "source_row"].tolist()
            notes.append(f"duplicate ID '{code}' in rows {', '.join(map(str, rows))}.")

    # Replace pandas' NaN/NaT with None so empty means "unknown", never a fake value.
    df = df.astype(object).where(df.notna(), None)
    if len(notes) > MAX_NOTES:
        notes = notes[:MAX_NOTES] + [f"...and {len(notes) - MAX_NOTES} more."]
    df.attrs["notes"] = notes
    df.attrs["sheet"] = use
    return df
