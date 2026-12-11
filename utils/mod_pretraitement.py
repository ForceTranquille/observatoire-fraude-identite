"""Préparation des données pour un modèle prédictif : assemblage puis prétraitement.

C'est la suite du pipeline du cours :

    T1 collecte  ->  T2 EDA  ->  T3 prétraitement  ->  (T4 développement du modèle)

Les sources arrivent sous des formes différentes (fichier CSV, API, scraping, fichier JSON,
flux Kafka). Un modèle, lui, attend une seule table : une ligne par observation, des
variables explicatives X1 ... XN et une cible y.

    observation : un signalement reçu par le Centre antifraude
    cible y     : 1 si c'est une atteinte à l'identité, 0 sinon
    X1 ... XN   : ce qu'on sait du signalement, plus le contexte tiré des autres sources
                  au moment où il a été reçu (fuites des 4 semaines d'avant, alertes
                  publiées sur le site, taux de la police, population de la province)

La catégorie de fraude n'est PAS une variable : la cible en est tirée, la garder dans X
donnerait la réponse au modèle (fuite d'information).

    python -m utils.mod_pretraitement                  # à partir des tables de la collecte
    python -m utils.mod_pretraitement --source flux    # à partir des lots écrits par le consumer Kafka
"""

from __future__ import annotations

import argparse
import json
import logging
import re

import numpy as np
import pandas as pd

from io_d import mod_json
from utils import mod_config as config
from utils.mod_transformations import INCONNU

log = logging.getLogger(__name__)

# Variables brutes reprises du signalement (la catégorie est volontairement absente).
COLONNES_SIGNALEMENT = ["identifiant", "date_recue", "province", "tranche_age", "genre", "langue", "canal",
                        "methode", "type_plainte", "nb_victimes", "perte"]
JOURS_FUITES = 28
JOURS_NOUVELLES = 30


def _cumul_glissant(dates: pd.Series, valeurs: pd.Series, debut, fin, jours: int) -> pd.Series:
    """Somme des valeurs datées des `jours` jours qui précèdent chaque jour (le jour même exclu)."""
    jours_calendrier = pd.date_range(debut - pd.Timedelta(days=jours), fin, freq="D")
    par_jour = valeurs.groupby(dates.dt.normalize()).sum().reindex(jours_calendrier, fill_value=0)
    return par_jour.rolling(jours, min_periods=1).sum().shift(1, fill_value=0)


def assembler(signalements: pd.DataFrame, fuites: pd.DataFrame | None = None,
              police: pd.DataFrame | None = None, nouvelles: pd.DataFrame | None = None,
              population: pd.DataFrame | None = None) -> pd.DataFrame:
    """Joint les sources sur chaque signalement. Le résultat est brut : l'EDA le regarde tel quel.

    Une source absente donne quand même sa colonne (remplie au prétraitement) : le jeu garde
    toujours les mêmes variables X1 ... XN, dans le même ordre.
    """
    # Index 0..n-1 : toutes les colonnes ajoutées plus bas s'alignent sur la bonne ligne.
    signalements = signalements.reset_index(drop=True)
    table = signalements[COLONNES_SIGNALEMENT].copy()
    table["date_recue"] = pd.to_datetime(table["date_recue"]).dt.normalize()
    jour = table["date_recue"]
    debut, fin = jour.min(), jour.max()

    # Fichier JSON : la population de la province du signalement
    if population is not None:
        table = table.merge(population.rename(columns={"population": "population_province"}),
                            on="province", how="left")
        if len(table) != len(signalements):
            raise ValueError("Une province apparaît deux fois dans le fichier de population")
    else:
        table["population_province"] = np.nan

    # API Statistique Canada : le taux de fraude à l'identité déclaré par la police au Canada.
    # Le taux de l'année A n'est publié qu'en A+1 : un signalement de l'année A reçoit donc le
    # dernier taux publié à ce moment-là, celui de l'année A-1.
    table["taux_police_canada"] = np.nan
    if police is not None:
        taux = police[(police["geographie"] == "Canada") & (police["infraction"] == "Fraude à l'identité")
                      & (police["statistique"] == "taux_100k")].set_index("annee")["valeur"].sort_index()
        table["taux_police_canada"] = (table["date_recue"].dt.year - 1).map(taux).to_numpy()

    # API des fuites : les comptes exposés par des fuites d'identité rendues publiques dans les
    # 4 semaines avant le signalement (la date d'ajout au catalogue est celle où on l'apprend)
    if fuites is not None:
        identite = fuites[fuites["expose_identite"]]
        cumul = _cumul_glissant(pd.to_datetime(identite["date_ajout"]), identite["comptes_exposes"],
                                debut, fin, JOURS_FUITES)
        table["comptes_exposes_4_semaines"] = jour.map(cumul).to_numpy()
    else:
        table["comptes_exposes_4_semaines"] = np.nan

    # Scraping : le nombre d'alertes et de communiqués publiés par le Centre dans les 30 jours d'avant
    if nouvelles is not None:
        dates = pd.to_datetime(nouvelles["date_publication"], errors="coerce").dropna()
        cumul = _cumul_glissant(dates, pd.Series(1, index=dates.index), debut, fin, JOURS_NOUVELLES)
        table["nouvelles_cafc_30_jours"] = jour.map(cumul).to_numpy()
    else:
        table["nouvelles_cafc_30_jours"] = np.nan

    table["y"] = signalements["categorie"].isin(config.CATEGORIES_IDENTITE).astype(int).to_numpy()
    return table


def _debut_tranche(tranche: str) -> float:
    """« 30-39 » -> 30; « 100+ » -> 100; inconnu ou entreprise -> NaN."""
    chiffres = re.match(r"\d+", str(tranche))
    return float(chiffres.group()) if chiffres else np.nan


def pretraiter(brut: pd.DataFrame) -> pd.DataFrame:
    """T3 : nettoie la table assemblée pour qu'un modèle puisse la lire.

    - un signalement par identifiant, aucune valeur manquante;
    - les variables de date deviennent des nombres (mois, jour de la semaine, année);
    - la perte, très asymétrique (quelques pertes de plusieurs millions), passe au logarithme;
    - l'âge devient un nombre (début de la tranche), avec une variable qui dit s'il est connu;
    - les colonnes de contexte manquantes sont complétées (0 ou dernière valeur connue).
    Les variables catégorielles restent en texte lisible : l'encodage (one-hot ou autre)
    dépend du modèle choisi à la tâche suivante.
    """
    t = brut.drop_duplicates("identifiant").copy()
    date = pd.to_datetime(t.pop("date_recue"))
    t.insert(1, "annee", date.dt.year)
    t.insert(2, "mois", date.dt.month)
    t.insert(3, "jour_semaine", date.dt.day_of_week)

    age = t["tranche_age"].map(_debut_tranche)
    t["age_connu"] = age.notna().astype(int)
    t["age_debut_tranche"] = age.fillna(-1).astype(int)
    t["log_perte"] = np.log1p(t.pop("perte").clip(lower=0)).round(4)
    t["a_perte"] = (t["log_perte"] > 0).astype(int)

    for colonne in ("province", "tranche_age", "genre", "langue", "canal", "methode", "type_plainte"):
        t[colonne] = t[colonne].fillna(INCONNU).astype(str)
    if "population_province" in t:
        t["population_province"] = t["population_province"].fillna(0).astype(int)
    if "taux_police_canada" in t:
        # Une année sans taux publié reprend le dernier taux connu avant elle (jamais un taux futur).
        par_annee = t.groupby("annee")["taux_police_canada"].first().sort_index().ffill()
        t["taux_police_canada"] = t["annee"].map(par_annee).fillna(0).round(1)
    for colonne in ("comptes_exposes_4_semaines", "nouvelles_cafc_30_jours"):
        if colonne in t:
            t[colonne] = t[colonne].fillna(0).astype("int64")

    # Ordre final : l'identifiant, les X, puis la cible y en dernier.
    variables = [c for c in t.columns if c not in ("identifiant", "y")]
    return t[["identifiant", *variables, "y"]].reset_index(drop=True)


def lire_flux() -> pd.DataFrame:
    """Les signalements écrits par le consumer Kafka (donnees/flux/signalements/**/*.jsonl)."""
    fichiers = sorted((config.FLUX / "signalements").rglob("*.jsonl"))
    if not fichiers:
        raise FileNotFoundError("Aucun lot dans donnees/flux/signalements : lancer d'abord le consumer Kafka "
                                "(docker compose run --rm consumer)")
    lignes = [json.loads(ligne) for f in fichiers for ligne in f.read_text(encoding="utf-8").splitlines() if ligne]
    flux = pd.DataFrame(lignes)
    flux["date_recue"] = pd.to_datetime(flux["date_recue"])
    flux["perte"] = pd.to_numeric(flux["perte"], errors="coerce").fillna(0.0)
    return flux


def _table(nom: str) -> pd.DataFrame | None:
    chemin = config.TRAITE / f"{nom}.parquet"
    return pd.read_parquet(chemin) if chemin.exists() else None


def assembler_depuis_collecte(source: str = "fichier") -> pd.DataFrame:
    """Relit les tables de la collecte (ou le flux Kafka) et les assemble."""
    if source == "flux":
        signalements = lire_flux()
    else:
        signalements = _table("signalements")
        if signalements is None:
            raise FileNotFoundError("Pas de signalements dans donnees/processed : lancer d'abord la collecte")
    try:
        population, _source = mod_json.lire()
    except (OSError, ValueError) as erreur:
        log.warning("Population non jointe : %s", erreur)
        population = None
    return assembler(signalements, _table("fuites"), _table("police_identite"), _table("nouvelles_cafc"),
                     population)


ASSEMBLE = config.TRAITE / "jeu_assemble.parquet"


def etape_eda(source: str = "fichier") -> dict:
    """T2 (appelée par mod_main.py et le DAG) : assemble les sources, puis analyse la table brute.

    La table assemblée est gardée dans donnees/processed pour que T3 reparte de la même table.
    """
    from utils import mod_eda

    brut = assembler_depuis_collecte(source)
    brut.to_parquet(ASSEMBLE, index=False)
    return mod_eda.analyser(brut)["resume"]


def etape_pretraitement(source: str = "fichier") -> dict:
    """T3 : prétraite la table assemblée par T2 et la remet au fournisseur de données."""
    from io_d import mod_fournisseur

    return mod_fournisseur.exporter(pretraiter(pd.read_parquet(ASSEMBLE)), source=source)


def main() -> None:
    """T2 et T3 en ligne de commande : EDA, prétraitement, puis export du jeu tabulaire."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("--source", choices=["fichier", "flux"], default="fichier",
                         help="signalements de la collecte (fichier) ou du consumer Kafka (flux)")
    args = parseur.parse_args()
    try:
        eda = etape_eda(args.source)
    except FileNotFoundError as erreur:
        raise SystemExit(str(erreur)) from erreur
    bilan = etape_pretraitement(args.source)
    print(json.dumps({"eda": eda, "fournisseur": bilan}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
