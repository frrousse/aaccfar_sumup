import unittest
import hashlib
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from traitement import categorize, export_zip, read_report, summary_for_month


class TraitementTests(unittest.TestCase):
    def test_priorite_categories_et_autre(self):
        self.assertEqual(categorize("Cinéma club"), "LOISIRS CLUB")
        self.assertEqual(categorize("Adhésion"), "ADHESION")
        self.assertEqual(categorize("Non identifié"), "AUTRE")

    def test_import_correction_et_exports_multimois(self):
        content = (
            'Date;Réf. transaction;Description;Prix (TTC);Compte\n'
            '01 déc. 2026 14:30;A;Inconnu;12,50;123\n'
            '02 déc. 2026 14:30;B;Cinéma;5,00;456\n'
            '01 janv. 2027 10:00;C;Inconnu;3,00;789\n'
        ).encode("utf-8")
        df = read_report(content)
        self.assertEqual(df["Catégorie"].tolist(), ["AUTRE", "CINEMA", "AUTRE"])
        df.loc[df["Réf. transaction"] == "A", "Catégorie"] = "CHORALE"
        december = df[df["Mois-Année"] == "2026-12"]
        pivot = summary_for_month(december)
        self.assertEqual(pivot.loc["Total", "CHORALE"], 12.5)
        self.assertEqual(pivot.loc["Total", "CINEMA"], 5)
        with ZipFile(BytesIO(export_zip(df, "rapport.csv"))) as archive:
            self.assertIn("2026-12/2026-12-CHORALE.xlsx", archive.namelist())
            self.assertIn("2027-01/2027-01-AUTRE.xlsx", archive.namelist())
            exported = pd.read_csv(BytesIO(archive.read("rapport_traite.csv")), sep=";")
            self.assertEqual(exported.loc[0, "Catégorie"], "CHORALE")
            synthese = pd.read_csv(
                BytesIO(archive.read("2026-12/synthese_sumup_2026-12.csv")), sep=";", decimal=","
            )
            self.assertEqual(synthese["Jour-Mois"].tolist(), ["01-12", "02-12", "Total"])
            self.assertEqual(synthese.loc[2, "CHORALE"], 12.5)

    def test_virgules_et_donnees_invalides(self):
        report = (
            'Date,Réf. transaction,Description,Prix (TTC)\n'
            '01 déc. 2026 14:30,A,Club,12.5\n'
        ).encode("utf-8")
        self.assertEqual(read_report(report).iloc[0]["Prix (TTC)"], 12.5)
        with self.assertRaisesRegex(ValueError, "Date invalide"):
            read_report(report.replace(b"01 d\xc3\xa9c.", b"date incorrecte"))
        with self.assertRaisesRegex(ValueError, "Montant invalide"):
            read_report(report.replace(b"12.5", b"invalide"))
        with self.assertRaisesRegex(ValueError, "Colonnes obligatoires"):
            read_report(b"Date;Description\n")

    def test_correction_autre_dans_interface(self):
        content = (
            "Date;Réf. transaction;Description;Prix (TTC)\n"
            "01 déc. 2026 14:30;A;Inconnu;12,50\n"
            "02 déc. 2026 14:30;B;Cinéma;5,00\n"
        ).encode("utf-8")
        upload = SimpleNamespace(name="rapport.csv", getvalue=lambda: content)
        with patch.object(st.sidebar, "file_uploader", return_value=upload):
            app = AppTest.from_file("app.py").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.caption[0].value, "Lignes restant en AUTRE : 1")
            self.assertEqual(app.sidebar.progress[0].value, 66)
            self.assertIn("1. Chargement : fichier chargé", [element.value for element in app.sidebar.success])
            self.assertIn(
                "2. Lignes AUTRE : 1 à vérifier ou à conserver",
                [element.value for element in app.sidebar.warning],
            )
            self.assertIn("3. Téléchargement : fichiers prêts", [element.value for element in app.sidebar.success])
            self.assertEqual(len(app.sidebar.get("download_button")), 1)
            key = "categories_" + hashlib.sha256(content).hexdigest()
            app.session_state[key] = {
                "edited_rows": {0: {"Catégorie": "CHORALE"}},
                "added_rows": [],
                "deleted_rows": [],
            }
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.caption[0].value, "Lignes restant en AUTRE : 0")
            self.assertEqual(app.sidebar.progress[0].value, 100)
            self.assertIn(
                "2. Lignes AUTRE : aucune ligne restante",
                [element.value for element in app.sidebar.success],
            )
            self.assertEqual(app.dataframe[-1].value.loc["Total", "CHORALE"], 12.5)
            self.assertEqual(
                [element.value for element in app.code],
                ["5.00", "ventes cb CINEMA 2026-12", "12.50", "ventes cb CHORALE 2026-12"],
            )

    def test_sidebar_sans_fichier_et_fichier_invalide(self):
        for upload, kind, expected in (
            (None, "info", "1. Chargement : en attente"),
            (SimpleNamespace(name="invalide.csv", getvalue=lambda: b"Date\n"),
             "error", "1. Chargement : fichier invalide"),
        ):
            with self.subTest(expected=expected), patch.object(st.sidebar, "file_uploader", return_value=upload):
                app = AppTest.from_file("app.py").run()
                self.assertFalse(app.exception)
                self.assertEqual(app.sidebar.progress[0].value, 0)
                self.assertIn(expected, [element.value for element in app.sidebar.get(kind)])
                self.assertEqual(len(app.sidebar.get("download_button")), 0)

    def test_nom_zip_selon_periode(self):
        header = "Date;Réf. transaction;Description;Prix (TTC)\n"
        december = "01 déc. 2026 14:30;A;Cinéma;12,50\n"
        january = "01 janv. 2027 10:00;B;Cinéma;3,00\n"
        for rows, expected in (
            (december, "resultats_sumup_2026-12.zip"),
            (december + january, "resultats_sumup_2026-12_a_2027-01.zip"),
        ):
            content = (header + rows).encode("utf-8")
            upload = SimpleNamespace(name="rapport.csv", getvalue=lambda: content)
            with self.subTest(expected=expected), \
                    patch.object(st.sidebar, "file_uploader", return_value=upload), \
                    patch.object(st.sidebar, "download_button") as download:
                app = AppTest.from_file("app.py").run()
                self.assertFalse(app.exception)
                self.assertEqual(download.call_args.kwargs["file_name"], expected)


if __name__ == "__main__":
    unittest.main()
