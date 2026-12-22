"""Read the workbook. Reject files we cannot trust; keep gaps in good files as gaps."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

SHEETS = {
    "Demand_Inventory": {
        "key": ["Date", "Product_ID", "Warehouse_ID"],
        "dates": ["Date"],
        "numbers": ["Units_Sold", "Opening_Stock", "Closing_Stock", "Unit_Price_INR", "Promotion_Flag"],
        "optional_numbers": ["Customer_Orders", "Units_Received"],
        "text": ["Product_ID", "Warehouse_ID"],
        "optional": ["Notes"],
    },
    "Supplier_Deliveries": {
        "key": ["PO_ID"],
        "dates": ["Order_Date", "Promised_Date"],
        "optional_dates": ["Actual_Delivery_Date"],
        "numbers": ["Ordered_Units", "Unit_Cost_INR"],
        "optional_numbers": ["Delivered_Units"],
        "text": ["PO_ID", "Supplier_ID", "Product_ID", "Warehouse_ID", "Delivery_Status"],
        "optional": ["Supplier_Notice_Ref"],
    },
    "Operational_Documents": {
        "key": ["Document_ID"],
        "dates": ["Effective_Date"],
        "text": ["Document_ID", "Document_Type", "Title", "Product_or_Supplier", "Status", "Document_Text"],
    },
}


class IngestError(ValueError):
    """The workbook cannot be loaded. The message says what to fix."""


@dataclass
class Dataset:
    demand: pd.DataFrame
    orders: pd.DataFrame
    documents: pd.DataFrame


def read_workbook(path: Path) -> Dataset:
    if not path.is_file():
        raise IngestError(f"Dataset not found at {path}. Copy the supplied workbook there.")
    try:
        book = pd.read_excel(path, sheet_name=None)
    except Exception as error:  # openpyxl raises many types for a damaged file
        raise IngestError(f"{path.name} could not be opened as an Excel workbook.") from error

    missing = [name for name in SHEETS if name not in book]
    if missing:
        raise IngestError(f"Missing sheet: {', '.join(missing)}.")
    demand, orders, documents = (_clean(name, book[name], rules) for name, rules in SHEETS.items())
    return Dataset(demand, orders, documents)


def _clean(sheet: str, frame: pd.DataFrame, rules: dict) -> pd.DataFrame:
    columns = [c for group, names in rules.items() if group != "key" for c in names]
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise IngestError(f"{sheet}: missing column {', '.join(missing)}.")
    if frame.empty:
        raise IngestError(f"{sheet}: no rows.")
    out = frame[columns].copy()

    for column in rules["text"]:
        out[column] = out[column].astype("string").str.strip()
        _reject(sheet, column, out[column].isna() | (out[column] == ""), "is blank")

    for column in rules["dates"] + rules.get("optional_dates", []):
        parsed = pd.to_datetime(out[column], errors="coerce", format="%Y-%m-%d")
        required = column in rules["dates"]
        bad = parsed.isna() & (required | out[column].notna())
        _reject(sheet, column, bad, "is not a valid YYYY-MM-DD date")
        out[column] = parsed

    for column in rules.get("numbers", []) + rules.get("optional_numbers", []):
        parsed = pd.to_numeric(out[column], errors="coerce")
        required = column in rules["numbers"]
        _reject(sheet, column, parsed.isna() & (required | out[column].notna()), "is not a number")
        _reject(sheet, column, parsed < 0, "is negative")
        out[column] = parsed

    repeated = out.duplicated(rules["key"], keep=False)
    _reject(sheet, " + ".join(rules["key"]), repeated, "appears more than once")
    return out


def _reject(sheet: str, column: str, bad: pd.Series, problem: str) -> None:
    if bad.any():
        rows = [str(i + 2) for i in bad[bad].index[:5]]  # +2: header row, and Excel counts from 1
        more = f" and {bad.sum() - 5} more" if bad.sum() > 5 else ""
        raise IngestError(f"{sheet}: {column} {problem} in row {', '.join(rows)}{more}.")
