import hashlib

import streamlit as st

from traitement import CATEGORIES, export_zip, read_report, summary_for_month


st.set_page_config(page_title="Traitement SumUp", layout="wide")
st.title("Traitement des ventes SumUp")
st.write("Importez un rapport de ventes, vérifiez les lignes à classer, puis téléchargez les résultats.")

st.sidebar.subheader("Avancement")
progress = st.sidebar.progress(0, text="0 étape validée sur 3")
upload_status = st.sidebar.empty()
upload_status.info("1. Chargement : en attente")
uploaded = st.sidebar.file_uploader("Rapport de ventes CSV", type="csv")
other_status = st.sidebar.empty()
other_status.info("2. Lignes AUTRE : en attente du fichier")
download_status = st.sidebar.empty()
download_status.info("3. Téléchargement : en attente du fichier")
if uploaded is None:
    st.stop()

content = uploaded.getvalue()
try:
    df = read_report(content)
except (ValueError, UnicodeDecodeError) as error:
    upload_status.error("1. Chargement : fichier invalide")
    st.error(f"Impossible de traiter le fichier : {error}")
    st.stop()

upload_status.success("1. Chargement : fichier chargé")
progress.progress(33, text="1 étape validée sur 3")
unknown = df[df["Catégorie"] == "AUTRE"]
st.subheader("Lignes à classer")
if unknown.empty:
    st.success("Toutes les lignes ont été classées automatiquement.")
else:
    st.info(
        f"{len(unknown)} ligne(s) classée(s) automatiquement en AUTRE. "
        "Choisissez une catégorie pour chaque ligne ou laissez AUTRE."
    )
    editor_key = "categories_" + hashlib.sha256(content).hexdigest()
    edited = st.data_editor(
        unknown[["Date", "Réf. transaction", "Description", "Prix (TTC)", "Catégorie"]],
        key=editor_key,
        hide_index=True,
        disabled=["Date", "Réf. transaction", "Description", "Prix (TTC)"],
        column_config={
            "Catégorie": st.column_config.SelectboxColumn(
                "Catégorie", options=CATEGORIES, required=True
            )
        },
        width="stretch",
    )
    df.loc[edited.index, "Catégorie"] = edited["Catégorie"]
    remaining = (df["Catégorie"] == "AUTRE").sum()
    st.caption(f"Lignes restant en AUTRE : {remaining}")

remaining = (df["Catégorie"] == "AUTRE").sum()
if remaining:
    other_status.warning(f"2. Lignes AUTRE : {remaining} à vérifier ou à conserver")
else:
    other_status.success("2. Lignes AUTRE : aucune ligne restante")
    progress.progress(66, text="2 étapes validées sur 3")

st.subheader("Synthèse mensuelle")
months = sorted(df["Mois-Année"].unique())
month = st.selectbox("Mois à afficher", months)
pivot = summary_for_month(df[df["Mois-Année"] == month])
st.dataframe(pivot, width="stretch")
st.write("Motifs : utilisez l'icône de copie pour copier le motif.")
for index, (category, total) in enumerate(pivot.loc["Total"].items()):
    if index % 3 == 0:
        columns = st.columns(3)
    with columns[index % 3]:
        st.write(f"**{category}** ")
        st.code(f"{total:.2f}", language=None, width="content")
        st.code(f"ventes cb {category} {month}", language=None, width="content")

period = months[0] if len(months) == 1 else f"{months[0]}_a_{months[-1]}"
archive = export_zip(df, uploaded.name)
download_status.success("3. Téléchargement : fichiers prêts")
completed = 2 if remaining else 3
progress.progress(66 if remaining else 100, text=f"{completed} étapes validées sur 3")
st.sidebar.download_button(
    "Télécharger tous les résultats (ZIP)",
    data=archive,
    file_name=f"resultats_sumup_{period}.zip",
    mime="application/zip",
)
