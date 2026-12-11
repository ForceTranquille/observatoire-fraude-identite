"""Étape des bases de données : collecte dans PostgreSQL (relationnelle) et MongoDB (NoSQL).

mod_main.py et le DAG Airflow appellent tous deux executer(). Comme Kafka, les deux bases
tournent dans Docker et ne sont pas toujours démarrées : une base absente est sautée avec
un avertissement, l'autre continue.
"""

from __future__ import annotations

import logging

import pandas as pd

from io_d import mod_mongo, mod_postgres
from utils import mod_config as config

log = logging.getLogger(__name__)


def _enregistrer(tables: dict[str, pd.DataFrame], prefixe: str) -> None:
    for nom, table in tables.items():
        table.to_parquet(config.TRAITE / f"{prefixe}_{nom}.parquet", index=False)


def executer(echantillon: bool = False, sans_postgres: bool = False, sans_mongo: bool = False,
             fuites_collectees: bool = True) -> dict:
    """Collecte les deux bases. Retourne {"postgres", "mongo", "avertissements", "erreurs"}.

    postgres et mongo valent le bilan de la base, ou None si elle a été sautée ou a échoué.
    avertissements et erreurs sont des listes de (base, message) à afficher.
    fuites_collectees : faux si l'API des fuites a échoué pendant cette collecte; on n'enregistre
    alors pas dans MongoDB un fichier qui daterait d'une exécution précédente.
    """
    config.preparer_dossiers()
    resultat: dict = {"postgres": None, "mongo": None, "avertissements": [], "erreurs": []}

    # PostgreSQL : les transactions par carte de crédit
    if sans_postgres:
        resultat["avertissements"].append(("PostgreSQL", "étape sautée (--sans-bases)"))
    elif not mod_postgres.disponible():
        resultat["avertissements"].append(("PostgreSQL", "PostgreSQL ne répond pas : lancer "
                                                         "« docker compose up -d postgres »"))
    else:
        try:
            chemin = mod_postgres.ECHANTILLON if echantillon else None
            tables, bilan = mod_postgres.collecter(chemin)
            _enregistrer(tables, "transactions")
            resultat["postgres"] = bilan
        except Exception as erreur:  # noqa: BLE001 : on signale et on passe à MongoDB
            log.error("PostgreSQL : %s", erreur)
            resultat["erreurs"].append(("PostgreSQL", str(erreur)[:120]))

    # MongoDB : le catalogue des fuites collecté par l'API
    fuites = config.TRAITE / "fuites.parquet"
    if sans_mongo:
        resultat["avertissements"].append(("MongoDB", "étape sautée (--sans-bases)"))
    elif not fuites_collectees or not fuites.exists():
        resultat["avertissements"].append(("MongoDB", "pas de fuites collectées à enregistrer"))
    elif not mod_mongo.disponible():
        resultat["avertissements"].append(("MongoDB", "MongoDB ne répond pas : lancer « docker compose up -d mongo »"))
    else:
        try:
            tables, bilan = mod_mongo.collecter(pd.read_parquet(fuites))
            _enregistrer(tables, "mongo")
            resultat["mongo"] = bilan
        except Exception as erreur:  # noqa: BLE001
            log.error("MongoDB : %s", erreur)
            resultat["erreurs"].append(("MongoDB", str(erreur)[:120]))
    return resultat
