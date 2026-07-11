"""
utils/exporter.py
-------------------
Exports lists of Business leads to CSV, Excel (.xlsx), JSON, or PDF.

All export functions take a list[Business] and a destination file path,
and return the final path written (so the caller/UI can show it or open
the containing folder).
"""

from __future__ import annotations

import json
import os
from typing import List

import pandas as pd

from models.business import Business

EXPORT_COLUMNS = [
    "name", "category", "address", "latitude", "longitude", "phone",
    "website", "email", "facebook", "instagram", "tiktok",
    "opening_hours", "rating", "rating_count", "rating_source", "google_maps_uri",
    "distance_km", "lead_score", "lead_label",
]


def _to_dataframe(businesses: List[Business]) -> pd.DataFrame:
    rows = [{col: getattr(b, col, "") for col in EXPORT_COLUMNS} for b in businesses]
    return pd.DataFrame(rows, columns=EXPORT_COLUMNS)


def export_csv(businesses: List[Business], path: str) -> str:
    df = _to_dataframe(businesses)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def export_excel(businesses: List[Business], path: str) -> str:
    df = _to_dataframe(businesses)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Leads")
        worksheet = writer.sheets["Leads"]
        for i, col in enumerate(df.columns, start=1):
            max_len = max([len(str(col))] + [len(str(v)) for v in df[col].tolist()])
            worksheet.column_dimensions[worksheet.cell(row=1, column=i).column_letter].width = min(max_len + 2, 45)
    return path


def export_json(businesses: List[Business], path: str) -> str:
    data = [b.to_dict() for b in businesses]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return path


def export_pdf(businesses: List[Business], path: str) -> str:
    """Generates a simple, clean PDF report using reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(path, pagesize=landscape(A4), topMargin=15 * mm, bottomMargin=15 * mm)

    elements = [Paragraph("Business Hunter Pro — Lead Export", styles["Title"]), Spacer(1, 8)]

    header = ["Name", "Category", "Address", "Phone", "Website", "Score", "Lead"]
    table_data = [header]
    for b in businesses:
        table_data.append([
            b.name[:30], b.category, b.address[:35], b.phone,
            b.website[:30], str(b.lead_score), f"{b.lead_emoji} {b.lead_label}",
        ])

    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B2D42")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F2F2")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elements.append(table)
    doc.build(elements)
    return path


EXPORTERS = {
    "csv": export_csv,
    "xlsx": export_excel,
    "json": export_json,
    "pdf": export_pdf,
}


def export_leads(businesses: List[Business], folder: str, filename_base: str, fmt: str) -> str:
    """
    Convenience wrapper: exports `businesses` into `folder` using the
    given format key ("csv" | "xlsx" | "json" | "pdf").
    """
    fmt = fmt.lower()
    if fmt not in EXPORTERS:
        raise ValueError(f"Unsupported export format: {fmt}")

    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{filename_base}.{fmt}")
    return EXPORTERS[fmt](businesses, path)
