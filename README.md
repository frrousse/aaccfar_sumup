# Traitement des ventes SumUp

## Installation et lancement

Dans un terminal ouvert dans ce dossier :

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run app.py
```

Importer le rapport de ventes CSV avec les colonnes `Date`, `Description`,
`Prix (TTC)` et `Réf. transaction`. Les fichiers séparés par des virgules ou
des points-virgules sont acceptés. Les dates doivent suivre le format du
rapport SumUp, par exemple `01 déc. 2026 14:30`.

Les catégories sont d'abord attribuées selon les règles du notebook. Dans le
tableau « Lignes à classer », modifier individuellement la catégorie des
lignes proposées en `AUTRE`, ou les y laisser. Les modifications sont
appliquées à la synthèse et aux exports ; elles restent actives pendant la
session et ne modifient pas le fichier d'origine.

La barre latérale indique l'état du chargement, le nombre de lignes restant en
`AUTRE` et la disponibilité du téléchargement. L'export reste possible si des
lignes sont volontairement conservées en `AUTRE` ; dans ce cas, l'étape de
classement reste signalée et la progression n'atteint pas 100 %.

Sous la synthèse, utiliser l'icône de copie à droite de chaque motif pour
copier son texte dans le presse-papiers.

Le ZIP contient le CSV complet traité et, pour chaque mois présent, la
synthèse CSV et PDF et un fichier Excel par catégorie. La synthèse CSV inclut
les jours et les totaux. Le nom du ZIP indique le mois traité ou, si le rapport
contient plusieurs mois, les premier et dernier mois. Les données restent dans
l'application et ne sont pas écrites dans le dossier du projet.
