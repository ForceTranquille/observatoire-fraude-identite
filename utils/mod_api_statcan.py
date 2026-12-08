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

from modele.mod_classes import StatistiquePolice, en_dataframe
from utils import mod_utilitaire as http
from utils.mod_config import (
    REFERENCE,
    STATCAN_GEOS,
    STATCAN_INFRACTIONS,
    STATCAN_NOMS_ATTENDUS,
    STATCAN_STATISTIQUES,
    STATCAN_TABLE,
    STATCAN_WDS,
)

log = logging.getLogger(__name__)

INSTANTANE = REFERENCE / "statcan_identite.csv"


def _requetes(nb_periodes: int) -> list[dict]:
    return [
        {"productId": STATCAN_TABLE, "coordinate": f"{geo}.{inf}.{stat}.0.0.0.0.0.0.0",
         "latestN": nb_periodes}
        for geo in STATCAN_GEOS for inf in STATCAN_INFRACTIONS for stat in STATCAN_STATISTIQUES
    ]


def verifier_geographies() -> None:
    """Vérifie que les identifiants codés en dur désignent toujours les bons lieux."""
    reponse = http.post(f"{STATCAN_WDS}/getCubeMetadata",
                        data=json.dumps([{"productId": STATCAN_TABLE}]),
                        headers={"Content-Type": "application/json"})
    membres = {m["memberId"]: m["memberNameFr"]
               for m in reponse.json()[0]["object"]["dimension"][0]["member"]}
    for ident, debut in STATCAN_NOMS_ATTENDUS.items():
        if not membres.get(ident, "").startswith(debut):
            raise ValueError(f"StatCan : le membre {ident} est « {membres.get(ident)} », attendu « {debut}… »")


def collecter(nb_periodes: int = 15) -> tuple[pd.DataFrame, str]:
    """Appelle l'API et retourne (table longue, origine).

    L'origine vaut « api » ou « instantane ». Si l'API ne répond pas (le site
    est parfois derrière une protection anti-robots), on se rabat sur
    l'instantané versionné dans donnees/reference, et le bilan de collecte le dit.
    """
    try:
        verifier_geographies()
        reponse = http.post(
            f"{STATCAN_WDS}/getDataFromCubePidCoordAndLatestNPeriods",
            data=json.dumps(_requetes(nb_periodes)),
            headers={"Content-Type": "application/json"},
        )
        resultats = reponse.json()
    except Exception as erreur:  # noqa: BLE001 - on veut un repli dans tous les cas
        log.warning("API StatCan indisponible (%s) : lecture de l'instantané", erreur)
        return pd.read_csv(INSTANTANE), "instantane"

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
        return pd.read_csv(INSTANTANE), "instantane"
    table = en_dataframe(stats).sort_values(["geographie", "infraction", "statistique", "annee"])
    log.info("StatCan : %d valeurs, %d à %d", len(table), table.annee.min(), table.annee.max())
    return table, "api"
