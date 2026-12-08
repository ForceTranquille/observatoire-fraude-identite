"""Source 3 : le catalogue public des fuites de données (Have I Been Pwned).

On ne fait AUCUNE recherche par adresse courriel. On lit seulement le catalogue
des fuites : nom, dates, nombre de comptes exposés et types de données.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

import pandas as pd

from modele.mod_classes import FuiteDonnees, en_dataframe
from utils import mod_utilitaire as http
from utils.mod_config import BRUT, HIBP_BREACHES, HIBP_DERNIERE

log = logging.getLogger(__name__)


def _vers_fuite(brut: dict) -> FuiteDonnees:
    return FuiteDonnees(
        nom=brut["Name"],
        date_fuite=date.fromisoformat(brut["BreachDate"]),
        date_ajout=date.fromisoformat(brut["AddedDate"][:10]),
        comptes_exposes=int(brut.get("PwnCount") or 0),
        types_donnees=tuple(brut.get("DataClasses") or ()),
        verifiee=bool(brut.get("IsVerified", True)),
    )


COPIE_BRUTE = BRUT / "hibp_breaches.json"


def collecter(hors_ligne: bool = False) -> pd.DataFrame:
    """Retourne toutes les fuites vérifiées, sans les listes de pourriels.

    La réponse brute est gardée dans donnees/raw. En mode hors ligne, on relit
    cette copie au lieu d'appeler l'API.
    """
    if hors_ligne:
        bruts = json.loads(Path(COPIE_BRUTE).read_text(encoding="utf-8"))
    else:
        bruts = http.get(HIBP_BREACHES).json()
        COPIE_BRUTE.parent.mkdir(parents=True, exist_ok=True)
        COPIE_BRUTE.write_text(json.dumps(bruts, ensure_ascii=False), encoding="utf-8")
    fuites = [
        _vers_fuite(b) for b in bruts
        if b.get("IsVerified") and not b.get("IsSpamList") and not b.get("IsFabricated")
    ]
    table = en_dataframe(fuites)
    table["expose_identite"] = [f.expose_identite for f in fuites]
    table["types_donnees"] = table["types_donnees"].map(lambda t: ";".join(t))
    log.info("Fuites : %d vérifiées sur %d au catalogue", len(table), len(bruts))
    return table


def derniere_fuite() -> FuiteDonnees:
    """La fuite la plus récemment ajoutée (sert au producteur Kafka)."""
    return _vers_fuite(http.get(HIBP_DERNIERE).json())


def exposition_hebdomadaire(fuites: pd.DataFrame) -> pd.Series:
    """Comptes exposés par semaine, selon la date où la fuite a été rendue publique.

    On prend la date d'ajout au catalogue plutôt que la date de la fuite : c'est
    le moment où l'information circule, donc celui qui peut influencer les
    signalements.
    """
    f = fuites.copy()
    f["semaine"] = pd.to_datetime(f["date_ajout"]).dt.to_period("W-SUN").dt.start_time
    sensibles = f[f["expose_identite"]]
    return sensibles.groupby("semaine")["comptes_exposes"].sum().rename("comptes_exposes")
