"""Nettoyage et enrichissement des signalements du CAFC.

Ce qu'on corrige dans le fichier brut :
- les montants arrivent comme du texte (« $1,234.56 »);
- les tranches d'âge commencent par une apostrophe (« '30 - 39 ») pour
  empêcher Excel de les transformer en dates;
- plusieurs façons de dire « inconnu » (Not Available, Unknown, Not Specified);
- des signalements hors Canada mêlés aux provinces.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from utils.mod_config import CATEGORIES_IDENTITE, PROVINCES_CANADA

INCONNU = "Inconnu"
_VALEURS_INCONNUES = {"", "Not Available", "Unknown", "Not Specified", "Other/unknown",
                      "Not Available / non disponible", "Prefer not to say", "Incomplete"}

PROVINCES_FR = {
    "Ontario": "Ontario", "Quebec": "Québec", "British Columbia": "Colombie-Britannique",
    "Alberta": "Alberta", "Manitoba": "Manitoba", "Saskatchewan": "Saskatchewan",
    "Nova Scotia": "Nouvelle-Écosse", "New Brunswick": "Nouveau-Brunswick",
    "Newfoundland And Labrador": "Terre-Neuve-et-Labrador",
    "Prince Edward Island": "Île-du-Prince-Édouard", "Yukon": "Yukon",
    "North West Territories": "Territoires du Nord-Ouest", "Nunavut": "Nunavut",
}


def montant(texte: pd.Series) -> pd.Series:
    """« $1,234.56 » -> 1234.56 ; tout ce qui n'est pas lisible devient 0."""
    propre = texte.astype(str).str.replace(r"[$,\s]", "", regex=True)
    return pd.to_numeric(propre, errors="coerce").fillna(0.0)


def tranche_age(texte: pd.Series) -> pd.Series:
    """Uniformise les tranches d'âge (« '30 - 39 » -> « 30-39 »)."""
    t = texte.astype(str).str.lstrip("'").str.strip()
    t = t.replace({"Not Available / non disponible": INCONNU, "Deceased / Décédé": "Décédé",
                   "Business / Entreprise": "Entreprise", "100 +": "100+"})
    return t.str.replace(" - ", "-", regex=False)


def _uniformiser_inconnus(serie: pd.Series) -> pd.Series:
    s = serie.astype(str).str.strip()
    return s.where(~s.isin(_VALEURS_INCONNUES), INCONNU)


def nettoyer(brut: pd.DataFrame) -> pd.DataFrame:
    """Convertit les types, uniformise les valeurs inconnues et ajoute les indicateurs d'identité."""
    df = brut.copy()
    avant = len(df)
    df = df.drop_duplicates(subset="identifiant")

    df["date_recue"] = pd.to_datetime(df["date_recue"], errors="coerce")
    df = df.dropna(subset=["date_recue"])

    df["perte"] = montant(df["perte"])
    df["nb_victimes"] = pd.to_numeric(df["nb_victimes"], errors="coerce").fillna(0).astype(int)
    df["tranche_age"] = tranche_age(df["tranche_age"])

    for col in ("canal", "methode", "genre", "langue", "categorie", "type_plainte"):
        df[col] = _uniformiser_inconnus(df[col])

    province = df["province"].astype(str).str.strip()
    df["province"] = np.select(
        [province.isin(PROVINCES_CANADA), province.isin(_VALEURS_INCONNUES)],
        [province.map(PROVINCES_FR), INCONNU],
        default="Hors Canada",
    )

    # Variables dérivées
    df["atteinte_identite"] = df["categorie"].isin(CATEGORIES_IDENTITE)
    df["est_victime"] = df["type_plainte"].eq("Victim")
    df["a_perte"] = df["perte"] > 0
    df["annee"] = df["date_recue"].dt.year
    df["mois"] = df["date_recue"].dt.month
    df["jour_semaine"] = df["date_recue"].dt.day_of_week
    df["semaine"] = df["date_recue"].dt.to_period("W-SUN").dt.start_time

    df.attrs["lignes_retirees"] = avant - len(df)
    return df.sort_values("date_recue").reset_index(drop=True)


def resume(df: pd.DataFrame) -> dict:
    """Quelques chiffres clés, réutilisés dans le rapport et la présentation."""
    victimes = df[df["est_victime"]]
    return {
        "signalements": int(len(df)),
        "periode": [df["date_recue"].min().date().isoformat(), df["date_recue"].max().date().isoformat()],
        "atteintes_identite": int(df["atteinte_identite"].sum()),
        "part_identite": round(float(df["atteinte_identite"].mean()), 4),
        "victimes": int(len(victimes)),
        "tentatives": int(df["type_plainte"].eq("Attempt").sum()),
        "pertes_totales": round(float(df["perte"].sum()), 2),
        "part_victimes_avec_perte": round(float(victimes["a_perte"].mean()), 4),
        "signalements_quebec": int(df["province"].eq("Québec").sum()),
        "lignes_retirees": int(df.attrs.get("lignes_retirees", 0)),
    }
