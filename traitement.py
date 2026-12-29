import csv
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle


CATEGORIES = [
    "ADHESION", "CINEMA", "LOISIRS CLUB", "LOISIRS PARCS",
    "VARIETES", "CHORALE", "EXPO", "AUTRE",
]
REQUIRED_COLUMNS = ["Date", "Description", "Prix (TTC)", "Réf. transaction"]
MONTHS = {
    "janv.": "01", "févr.": "02", "mars": "03", "avr.": "04",
    "mai": "05", "juin": "06", "juil.": "07", "août": "08",
    "sept.": "09", "oct.": "10", "nov.": "11", "déc.": "12",
}


def categorize(description):
    description = str(description).lower()
    if any(word in description for word in ("club", "cercle")):
        return "LOISIRS CLUB"
    if any(word in description for word in ("cin", "cinema")):
        return "CINEMA"
    if any(word in description for word in ("variet", "varietes")):
        return "VARIETES"
    if "loisir" in description:
        return "LOISIRS PARCS"
    if any(word in description for word in ("inscription", "adhesio", "adhésion", "adheaion")):
        return "ADHESION"
    if "chorale" in description:
        return "CHORALE"
    if "expo" in description:
        return "EXPO"
    return "AUTRE"


def read_report(content):
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252")

    header_line = text.splitlines()[0] if text.splitlines() else ""
    for separator in (",", ";"):
        header = next(csv.reader([header_line], delimiter=separator), [])
        if all(column in header for column in REQUIRED_COLUMNS):
            break
    else:
        raise ValueError(
            "Colonnes obligatoires introuvables : " + ", ".join(REQUIRED_COLUMNS)
        )

    df = pd.read_csv(StringIO(text), sep=separator, dtype=str, keep_default_na=False)
    if df.empty:
        raise ValueError("Le fichier ne contient aucune transaction.")

    df["Catégorie"] = df["Description"].map(categorize)
    # Remplacement littéral : les points des abréviations ne sont pas des motifs regex.
    dates = df["Date"].str.lower()
    for month, number in MONTHS.items():
        dates = dates.str.replace(month, number, regex=False)
    df["Date_traitee"] = pd.to_datetime(dates, format="%d %m %Y %H:%M", errors="coerce")
    invalid_dates = df["Date_traitee"].isna()
    if invalid_dates.any():
        rows = ", ".join(str(i + 2) for i in df.index[invalid_dates][:10])
        raise ValueError(f"Date invalide aux lignes CSV : {rows}. Format attendu : 01 déc. 2026 14:30.")

    amounts = df["Prix (TTC)"].str.strip().str.replace("\u00a0", "", regex=False)
    amounts = amounts.str.replace("\u202f", "", regex=False).str.replace(" ", "", regex=False)
    amounts = amounts.str.replace("€", "", regex=False)
    # Le dernier séparateur est le séparateur décimal quand les deux sont présents.
    def normalize_amount(value):
        if "," in value and "." in value:
            if value.rfind(",") > value.rfind("."):
                return value.replace(".", "").replace(",", ".")
            return value.replace(",", "")
        return value.replace(",", ".")

    numbers = pd.to_numeric(amounts.map(normalize_amount), errors="coerce")
    invalid_amounts = numbers.isna() | ~numbers.map(lambda value: pd.notna(value) and abs(value) != float("inf"))
    if invalid_amounts.any():
        rows = ", ".join(str(i + 2) for i in df.index[invalid_amounts][:10])
        raise ValueError(f"Montant invalide aux lignes CSV : {rows}.")
    df["Montant"] = df["Prix (TTC)"].str.replace(".", ",", regex=False)
    df["Prix (TTC)"] = numbers
    df["Mois-Année"] = df["Date_traitee"].dt.strftime("%Y-%m")
    df["Jour-Mois"] = df["Date_traitee"].dt.strftime("%d-%m")
    return df.sort_values("Date_traitee", kind="stable")


def summary_for_month(df):
    pivot = pd.pivot_table(
        df, values="Prix (TTC)", index="Jour-Mois", columns="Catégorie",
        aggfunc="sum", fill_value=0,
    )
    pivot = pivot.reindex(columns=[c for c in CATEGORIES if c in pivot.columns])
    pivot.loc["Total"] = pivot.sum()
    pivot.index.name = "Jour-Mois"
    return pivot


def csv_bytes(df, index=False):
    return df.to_csv(sep=";", index=index, decimal=",").encode("utf-8-sig")


def excel_bytes(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)
        for row in writer.sheets["Sheet1"].iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    cell.data_type = "s"
    return output.getvalue()


def pdf_bytes(pivot, month):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4))
    data = [["Jour-Mois"] + list(pivot.columns)]
    data.extend([[str(index)] + [f"{value:.2f}" for value in row] for index, row in pivot.iterrows()])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    doc.build([Paragraph(f"Synthèse SumUp - {month}", getSampleStyleSheet()["Heading1"]), table])
    return output.getvalue()


def export_zip(df, filename):
    output = BytesIO()
    stem = Path(filename).stem
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr(f"{stem}_traite.csv", csv_bytes(df))
        for month in df["Mois-Année"].unique():
            monthly = df[df["Mois-Année"] == month]
            pivot = summary_for_month(monthly)
            archive.writestr(f"{month}/synthese_sumup_{month}.csv", csv_bytes(pivot, index=True))
            archive.writestr(f"{month}/synthese_sumup_{month}.pdf", pdf_bytes(pivot, month))
            for category in pivot.columns:
                archive.writestr(
                    f"{month}/{month}-{category}.xlsx",
                    excel_bytes(monthly[monthly["Catégorie"] == category]),
                )
    return output.getvalue()
