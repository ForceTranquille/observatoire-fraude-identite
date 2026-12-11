"""Fournisseur de données : le jeu tabulaire X1 ... XN, y, prêt pour un modèle.

Il reçoit la table prétraitée (T3) et la livre sous les formes qu'un projet de modélisation
attend, dans donnees/fournisseur/ :

    jeu_tabulaire.csv      toute la table : identifiant, X1 ... XN, y
    jeu_tabulaire.jsonl.gz la même table en JSON, un objet par ligne, compressée (gzip)
    entrainement.csv       80 % des lignes, pour construire le modèle f
    test.csv               les 20 % restants, mis de côté pour l'évaluer
    dictionnaire.json      le rôle (X1 ... XN ou y), le type, la source et le sens de chaque colonne

Le découpage 80/20 est stratifié : la part de y = 1 est la même dans les deux parties, et il
est reproductible (graine fixe), pour que deux exécutions donnent les mêmes ensembles.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd

from utils import mod_config as config

DOSSIER = config.DONNEES / "fournisseur"
PART_ENTRAINEMENT = 0.8
GRAINE = 42

# Sens et provenance de chaque colonne du jeu tabulaire.
DESCRIPTIONS = {
    "identifiant": ("Numéro du signalement au Centre antifraude (n'est pas une variable)", "Fichier CSV du CAFC"),
    "annee": ("Année de réception du signalement", "Fichier CSV du CAFC"),
    "mois": ("Mois de réception (1 à 12)", "Fichier CSV du CAFC"),
    "jour_semaine": ("Jour de la semaine (0 = lundi)", "Fichier CSV du CAFC"),
    "province": ("Province ou territoire de la personne", "Fichier CSV du CAFC"),
    "tranche_age": ("Tranche d'âge de la personne", "Fichier CSV du CAFC"),
    "genre": ("Genre déclaré", "Fichier CSV du CAFC"),
    "langue": ("Langue de la personne", "Fichier CSV du CAFC"),
    "canal": ("Comment le signalement est arrivé (site, téléphone...)", "Fichier CSV du CAFC"),
    "methode": ("Moyen utilisé par le fraudeur pour joindre la personne", "Fichier CSV du CAFC"),
    "type_plainte": ("Victime, tentative ou autre", "Fichier CSV du CAFC"),
    "nb_victimes": ("Nombre de victimes dans le signalement (dans ce fichier, 1 exactement quand "
                    "type_plainte = Victim)", "Fichier CSV du CAFC"),
    "population_province": ("Population de la province (0 si inconnue)", "Fichier JSON, Statistique Canada"),
    "taux_police_canada": ("Fraude à l'identité déclarée par la police au Canada, pour 100 000 habitants : "
                           "le dernier taux publié au moment du signalement (année précédente)",
                           "API Statistique Canada"),
    "comptes_exposes_4_semaines": ("Comptes exposés par des fuites d'identité rendues publiques dans les "
                                   "28 jours avant le signalement", "API des fuites de données"),
    "nouvelles_cafc_30_jours": ("Alertes et communiqués publiés par le Centre dans les 30 jours avant "
                                "(le site ne garde ses communiqués que depuis octobre 2021)",
                                "Scraping du site du CAFC"),
    "age_connu": ("1 si la tranche d'âge est connue", "Prétraitement"),
    "age_debut_tranche": ("Début de la tranche d'âge (-1 si inconnue)", "Prétraitement"),
    "log_perte": ("Logarithme de 1 + la perte déclarée, en dollars", "Fichier CSV du CAFC, prétraitement"),
    "a_perte": ("1 si une perte d'argent est déclarée", "Prétraitement"),
    "y": ("Cible : 1 si le signalement est une atteinte à l'identité (fraude à l'identité, "
          "renseignements personnels, hameçonnage), 0 sinon", "Catégorie du CAFC"),
}


# Mises en garde pour qui utilisera le jeu dans un modèle.
_PERTE = ("Fuite d'information possible : le Centre n'inscrit presque jamais de perte pour une fraude "
          "d'identité (1,9 % contre 41 % pour les autres signalements). À écarter du modèle.")
ATTENTION = {
    "log_perte": _PERTE, "a_perte": _PERTE,
    "methode": "Biais de saisie : le moyen est souvent « Inconnu » pour une fraude d'identité (76,9 % de y = 1 "
               "dans ce cas). Le modèle en dépend beaucoup : à évaluer avec et sans cette variable.",
}


def decouper(table: pd.DataFrame, part: float = PART_ENTRAINEMENT, graine: int = GRAINE
             ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Découpage stratifié sur y : (entraînement, test)."""
    entrainement = table.groupby("y", group_keys=False).sample(frac=part, random_state=graine)
    test = table.drop(entrainement.index)
    return entrainement.sort_index(), test


def dictionnaire(table: pd.DataFrame) -> list[dict]:
    """Une entrée par colonne : rôle X1 ... XN ou y, type, source et description."""
    entrees, rang = [], 0
    for colonne in table.columns:
        if colonne == "identifiant":
            role = "identifiant"
        elif colonne == "y":
            role = "y"
        else:
            rang += 1
            role = f"X{rang}"
        sens, source = DESCRIPTIONS.get(colonne, ("", ""))
        type_ = "numérique" if pd.api.types.is_numeric_dtype(table[colonne]) else "catégorielle"
        entree = {"role": role, "colonne": colonne, "type": type_, "source": source, "description": sens}
        if colonne in ATTENTION:
            entree["attention"] = ATTENTION[colonne]
        entrees.append(entree)
    return entrees


def exporter(table: pd.DataFrame, source: str = "fichier") -> dict:
    """Écrit le jeu tabulaire, les parties 80/20 et le dictionnaire. Retourne le bilan."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    entrainement, test = decouper(table)
    table.to_csv(DOSSIER / "jeu_tabulaire.csv", index=False)
    # JSON Lines compressé : 147 Mo en clair pour les données complètes, une quinzaine une fois compressé.
    table.to_json(DOSSIER / "jeu_tabulaire.jsonl.gz", orient="records", lines=True, force_ascii=False,
                  compression="gzip")
    entrainement.to_csv(DOSSIER / "entrainement.csv", index=False)
    test.to_csv(DOSSIER / "test.csv", index=False)
    # En Parquet aussi, pour S3, le crawler Glue et Athena (curated/jeu_tabulaire/).
    table.to_parquet(config.TRAITE / "jeu_tabulaire.parquet", index=False)

    variables = dictionnaire(table)
    bilan = {
        "lignes": int(len(table)),
        "variables_x": sum(v["role"].startswith("X") for v in variables),
        "cible_1_pct": round(100 * float(table["y"].mean()), 1),
        "entrainement": int(len(entrainement)),
        "test": int(len(test)),
        "source": source,
        "produit_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (DOSSIER / "dictionnaire.json").write_text(
        json.dumps({"jeu": bilan, "decoupage": {"entrainement": PART_ENTRAINEMENT, "graine": GRAINE,
                                                "stratifie_sur": "y"}, "colonnes": variables},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return bilan
