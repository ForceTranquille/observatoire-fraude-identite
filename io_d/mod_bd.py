"""La partie SQL en local, sans compte AWS : SQLite.

Charge les tables nettoyées dans une base SQLite (donnees/processed/fraude.db) et
exécute les requêtes d'analyse. Les mêmes questions sont posées dans Athena
(aws/athena_requetes.sql); seule la syntaxe de quelques fonctions change.

    python -m io_d.mod_bd
"""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pandas as pd

from utils import mod_config as config

REQUETES = {
    "part_identite_par_annee": """
        SELECT annee, COUNT(*) AS signalements,
               SUM(atteinte_identite) AS atteintes_identite,
               ROUND(AVG(atteinte_identite) * 100, 1) AS pct_identite
        FROM signalements GROUP BY annee ORDER BY annee""",
    "provinces_identite": """
        SELECT province, COUNT(*) AS atteintes_identite
        FROM signalements
        WHERE atteinte_identite = 1 AND province NOT IN ('Inconnu', 'Hors Canada')
        GROUP BY province ORDER BY atteintes_identite DESC""",
    "pertes_par_categorie": """
        SELECT categorie, COUNT(*) AS victimes_avec_perte, ROUND(SUM(perte), 0) AS pertes_totales
        FROM signalements WHERE est_victime = 1 AND a_perte = 1
        GROUP BY categorie ORDER BY pertes_totales DESC LIMIT 10""",
    "ages_fraude_identite": """
        SELECT tranche_age, COUNT(*) AS signalements
        FROM signalements
        WHERE categorie = 'Identity Fraud' AND tranche_age NOT IN ('Inconnu', 'Entreprise', 'Décédé')
        GROUP BY tranche_age ORDER BY tranche_age""",
    "methodes_sollicitation": """
        SELECT methode,
               SUM(type_plainte = 'Attempt') AS tentatives,
               SUM(type_plainte = 'Victim') AS victimes
        FROM signalements GROUP BY methode ORDER BY victimes DESC""",
    "intervalle_mars_2025": """
        SELECT COUNT(*) AS atteintes_identite_mars_2025
        FROM signalements
        WHERE date_recue BETWEEN '2025-03-01' AND '2025-03-31' AND atteinte_identite = 1""",
}


def charger(connexion: sqlite3.Connection) -> None:
    """Charge la table des signalements dans une base SQLite locale."""
    df = pd.read_parquet(config.TRAITE / "signalements.parquet")
    df["date_recue"] = df["date_recue"].dt.strftime("%Y-%m-%d")
    df = df.drop(columns=["semaine"])
    for col in ("atteinte_identite", "est_victime", "a_perte"):
        df[col] = df[col].astype(int)
    df.to_sql("signalements", connexion, if_exists="replace", index=False, chunksize=20000)
    connexion.execute("CREATE INDEX IF NOT EXISTS idx_date ON signalements(date_recue)")


def main(afficher: bool = True) -> dict[str, pd.DataFrame]:
    """Exécute les requêtes, écrit rapports/resultats_sql.md et retourne les résultats."""
    chemin = config.TRAITE / "fraude.db"
    resultats = {}
    with closing(sqlite3.connect(chemin)) as connexion:
        charger(connexion)
        connexion.commit()
        sorties = []
        for nom, sql in REQUETES.items():
            resultat = pd.read_sql_query(sql, connexion)
            resultats[nom] = resultat
            sorties.append(f"## {nom}\n\n```sql\n{sql.strip()}\n```\n\n{resultat.to_markdown(index=False)}\n")
            if afficher:
                print(f"\n--- {nom}\n{resultat.to_string(index=False)}")
    config.RAPPORTS.mkdir(exist_ok=True)
    (config.RAPPORTS / "resultats_sql.md").write_text(
        "# Résultats des requêtes SQL (SQLite local)\n\n" + "\n".join(sorties), encoding="utf-8")
    return resultats


if __name__ == "__main__":
    main()
