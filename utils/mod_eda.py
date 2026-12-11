"""T2 : analyse exploratoire (EDA) de la table assemblée, avant le prétraitement.

Avant de préparer les données pour un modèle, on les regarde : combien de lignes, quelles
colonnes ont des trous, si la cible est équilibrée, quelles variables semblent liées à la cible.
Les réponses orientent le prétraitement (T3) et le choix du modèle (T4).

Sorties : rapports/eda.md (lisible) et rapports/eda.json (pour les autres tâches).
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from utils import mod_config as config
from utils.mod_transformations import INCONNU

CATEGORIELLES = ["province", "tranche_age", "genre", "langue", "canal", "methode", "type_plainte"]


def _manquantes(table: pd.DataFrame) -> pd.DataFrame:
    """Part des valeurs manquantes ou « Inconnu » par colonne."""
    lignes = []
    for colonne in table.columns:
        serie = table[colonne]
        vides = serie.isna() | serie.astype(str).eq(INCONNU)
        lignes.append({"colonne": colonne, "manquantes_pct": round(100 * float(vides.mean()), 1)})
    return pd.DataFrame(lignes).sort_values("manquantes_pct", ascending=False).reset_index(drop=True)


def _taux_cible(table: pd.DataFrame, colonne: str, minimum: int = 500) -> pd.DataFrame:
    """Part de y = 1 selon chaque valeur d'une variable catégorielle (valeurs assez fréquentes)."""
    groupes = table.groupby(colonne)["y"].agg(["size", "mean"]).rename(columns={"size": "signalements",
                                                                             "mean": "taux_y"})
    groupes = groupes[groupes["signalements"] >= minimum].sort_values("taux_y", ascending=False)
    groupes["taux_y"] = (100 * groupes["taux_y"]).round(1)
    return groupes.reset_index()


def analyser(table: pd.DataFrame, ecrire: bool = True) -> dict:
    """Calcule l'EDA. Retourne un dictionnaire, et écrit rapports/eda.md et eda.json au besoin."""
    numeriques = [c for c in table.select_dtypes("number").columns if c != "y"]
    y = table["y"]
    correlations = {c: round(float(np.corrcoef(table[c].fillna(0), y)[0, 1]), 3)
                    for c in numeriques if table[c].nunique() > 1}
    taux = {c: _taux_cible(table, c) for c in CATEGORIELLES if c in table}
    manquantes = _manquantes(table)
    resume = {
        "lignes": int(len(table)),
        "colonnes": int(table.shape[1]),
        "doublons_identifiant": int(table["identifiant"].duplicated().sum()) if "identifiant" in table else 0,
        "cible_1_pct": round(100 * float(y.mean()), 1),
        "periode": [str(pd.to_datetime(table["date_recue"]).min().date()),
                    str(pd.to_datetime(table["date_recue"]).max().date())] if "date_recue" in table else None,
    }
    resultat = {
        "resume": resume,
        "manquantes": manquantes.to_dict("records"),
        "numeriques": table[numeriques].describe().round(2).to_dict(),
        "correlation_avec_y": correlations,
        "taux_cible": {c: t.to_dict("records") for c, t in taux.items()},
    }
    if ecrire:
        config.RAPPORTS.mkdir(exist_ok=True)
        (config.RAPPORTS / "eda.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=2, default=str),
                                                  encoding="utf-8")
        (config.RAPPORTS / "eda.md").write_text(_markdown(resume, manquantes, correlations, taux),
                                                encoding="utf-8")
    return resultat


def _entier(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _markdown(resume: dict, manquantes: pd.DataFrame, correlations: dict, taux: dict) -> str:
    lignes = [
        "# Analyse exploratoire (EDA) du jeu tabulaire",
        "",
        f"- **{_entier(resume['lignes'])} signalements**, {resume['colonnes']} colonnes",
        f"- Période : {resume['periode'][0]} au {resume['periode'][1]}" if resume["periode"] else "",
        f"- Doublons d'identifiant : {resume['doublons_identifiant']}",
        f"- **Cible y = 1 (atteinte à l'identité) : {resume['cible_1_pct']} %** des signalements. "
        + ("Les deux classes sont assez équilibrées." if 30 <= resume["cible_1_pct"] <= 70
           else "La cible est déséquilibrée : il faudra en tenir compte (pondération, métriques)."),
        "",
        "## Valeurs manquantes ou « Inconnu »",
        "",
        "| Colonne | Manquantes |",
        "|---|---:|",
        *[f"| {r.colonne} | {r.manquantes_pct} % |" for r in manquantes.itertuples() if r.manquantes_pct > 0],
        "",
        "## Lien entre les variables numériques et la cible",
        "",
        "Corrélation de Pearson avec y (proche de 0 : peu de lien linéaire).",
        "",
        "| Variable | Corrélation |",
        "|---|---:|",
        *[f"| {c} | {v} |" for c, v in sorted(correlations.items(), key=lambda kv: -abs(kv[1]))],
    ]
    for colonne, table in taux.items():
        if table.empty:
            continue
        lignes += ["", f"## Part de y = 1 selon {colonne}", "", f"| {colonne} | Signalements | y = 1 |",
                   "|---|---:|---:|"]
        lignes += [f"| {r[colonne]} | {_entier(r['signalements'])} | {r['taux_y']} % |"
                   for r in table.head(8).to_dict("records")]
    return "\n".join(ligne for ligne in lignes if ligne is not None) + "\n"
