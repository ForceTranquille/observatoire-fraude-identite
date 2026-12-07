"""Source 2 : les infractions liées à l'identité déclarées par la police.

On interroge l'API Web Data Service de Statistique Canada (tableau 35-10-0177)
pour le vol d'identité et la fraude à l'identité, par géographie, depuis 2011.
Les coordonnées suivent l'ordre des dimensions du tableau :
géographie.infraction.statistique.0.0.0.0.0.0.0
"""

from __future__ import annotations

import json
import logging

import pandas as pd

from fraude.collecte import http
from fraude.config import (
    REFERENCE, STATCAN_GEOS, STATCAN_INFRACTIONS, STATCAN_STATISTIQUES, STATCAN_TABLE, STATCAN_WDS,
)
from fraude.modeles import StatistiquePolice, en_dataframe

log = logging.getLogger(__name__)

INSTANTANE = REFERENCE / "statcan_identite.csv"


def _requetes(nb_periodes: int) -> list[dict]:
    return [
        {"productId": STATCAN_TABLE, "coordinate": f"{geo}.{inf}.{stat}.0.0.0.0.0.0.0",
         "latestN": nb_periodes}
        for geo in STATCAN_GEOS for inf in STATCAN_INFRACTIONS for stat in STATCAN_STATISTIQUES
    ]


def collecter(nb_periodes: int = 15) -> pd.DataFrame:
    """Appelle l'API et retourne une table longue (une ligne par valeur annuelle).

    Si l'API ne répond pas (le site est parfois derrière une protection
    anti-robots), on se rabat sur l'instantané versionné dans data/reference
    pour que le reste du pipeline puisse continuer.
    """
    try:
        reponse = http.post(
            f"{STATCAN_WDS}/getDataFromCubePidCoordAndLatestNPeriods",
            data=json.dumps(_requetes(nb_periodes)),
            headers={"Content-Type": "application/json"},
        )
        resultats = reponse.json()
    except Exception as erreur:  # noqa: BLE001 - on veut un repli dans tous les cas
        log.warning("API StatCan indisponible (%s) : lecture de l'instantané", erreur)
        return pd.read_csv(INSTANTANE)

    stats = []
    for item in resultats:
        if item.get("status") != "SUCCESS":
            continue
        objet = item["object"]
        geo, inf, stat = (int(x) for x in objet["coordinate"].split(".")[:3])
        for point in objet["vectorDataPoint"]:
            if point.get("value") is None:
                continue
            stats.append(StatistiquePolice(
                annee=int(point["refPer"][:4]),
                geographie=STATCAN_GEOS[geo],
                infraction=STATCAN_INFRACTIONS[inf],
                statistique=STATCAN_STATISTIQUES[stat],
                valeur=float(point["value"]),
            ))
    if not stats:
        log.warning("Réponse vide de StatCan : lecture de l'instantané")
        return pd.read_csv(INSTANTANE)
    table = en_dataframe(stats).sort_values(["geographie", "infraction", "statistique", "annee"])
    log.info("StatCan : %d valeurs, %d à %d", len(table), table.annee.min(), table.annee.max())
    return table


def en_tableau_large(table: pd.DataFrame) -> pd.DataFrame:
    """Une colonne par (infraction, statistique), une ligne par géographie et année."""
    large = table.pivot_table(index=["geographie", "annee"],
                              columns=["infraction", "statistique"], values="valeur")
    large.columns = [f"{inf} - {stat}" for inf, stat in large.columns]
    return large.reset_index()
