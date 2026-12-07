"""Entraîne et évalue tous les modèles, puis écrit les résultats.

    python -m fraude.ml.entrainer

Sorties :
- rapports/metriques.json : toutes les mesures, réutilisées par le rapport;
- rapports/*.csv : tableaux de résultats;
- docs/figures/*.png : graphiques;
- modeles/triage.joblib : le modèle de triage, utilisé par le consommateur Kafka.
"""

from __future__ import annotations

import json
import logging

import joblib
import pandas as pd

from fraude import config
from fraude.collecte.api_fuites import exposition_hebdomadaire
from fraude.ml import classification, figures, regroupement, serie_temporelle

log = logging.getLogger("fraude.ml")

CATEGORIES_FR = {
    "Identity Fraud": "Fraude à l'identité", "Extortion": "Extorsion", "Phishing": "Hameçonnage",
    "Personal Info": "Renseignements personnels", "Service": "Service", "Investments": "Placements",
    "Merchandise": "Marchandise", "Bank Investigator": "Faux enquêteur bancaire", "Job": "Emploi",
    "Counterfeit Merchandise": "Contrefaçon", "Other": "Autre", "Vendor Fraud": "Fraude au vendeur",
    "Emergency (Jail, Accident, Hospital, Help)": "Urgence (grands-parents)", "Romance": "Sentimentale",
    "Spear Phishing": "Harponnage", "Prize": "Prix", "False Billing": "Fausse facturation",
    "Recovery Pitch": "Récupération d'argent", "Loan": "Prêt", "GRANT": "Subvention",
    "Foreign Money Offer": "Offre d'argent étranger", "Collection Agency": "Agence de recouvrement",
}

MODELES = config.RACINE / "modeles"


def _lignes(resultats) -> pd.DataFrame:
    return pd.DataFrame([{"modele": r.nom, **r.metriques} for r in resultats])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    config.preparer_dossiers()
    MODELES.mkdir(exist_ok=True)

    df = pd.read_parquet(config.TRAITE / "signalements.parquet")
    fuites = pd.read_parquet(config.TRAITE / "fuites.parquet")
    police_chemin = config.TRAITE / "police_identite.parquet"
    police = pd.read_parquet(police_chemin) if police_chemin.exists() else pd.read_csv(
        config.REFERENCE / "statcan_identite.csv")
    sortie: dict = {}

    log.info("Figures descriptives")
    figures.signalements_mensuels(df, config.FIGURES / "01_signalements_mensuels.png")
    figures.police_quebec(police, config.FIGURES / "02_police_fraude_identite.png")
    figures.fuites_par_annee(fuites, config.FIGURES / "03_fuites_par_annee.png")

    for cle, fonction, titre, fichier in (
        ("triage", classification.triage, "Triage identité : comparaison des modèles", "04"),
        ("perte", classification.perte, "Perte d'argent chez les victimes : comparaison des modèles", "06"),
    ):
        log.info("Classification : %s", cle)
        resultats, contexte = fonction(df)
        tableau = _lignes(resultats)
        tableau.to_csv(config.RAPPORTS / f"classification_{cle}.csv", index=False)
        meilleur = max(resultats[1:], key=lambda r: r.metriques.get("auc_roc", 0))
        meilleur.importance.to_csv(config.RAPPORTS / f"importance_{cle}.csv", index=False)
        sortie[cle] = {**contexte, "resultats": tableau.to_dict(orient="records"),
                       "meilleur_modele": meilleur.nom, "matrice_confusion": meilleur.matrice,
                       "importance": meilleur.importance.round(4).to_dict(orient="records")}
        figures.comparaison_modeles(tableau, config.FIGURES / f"{fichier}_{cle}_modeles.png", titre)
        figures.importance(meilleur.importance, config.FIGURES / f"{int(fichier) + 1:02d}_{cle}_importance.png",
                           f"Variables les plus utiles : {meilleur.nom.split(' (')[0].lower()}")
        if cle == "triage":
            joblib.dump({"pipeline": meilleur.pipeline, "variables": classification.VARIABLES_TRIAGE},
                        MODELES / "triage.joblib")

    log.info("Série temporelle hebdomadaire")
    serie = serie_temporelle.serie_hebdomadaire(df, exposition_hebdomadaire(fuites))
    resultats, predictions = serie_temporelle.evaluer(serie)
    predictions.to_csv(config.RAPPORTS / "previsions_hebdomadaires.csv")
    sortie["serie_temporelle"] = resultats
    figures.prevision(predictions, config.FIGURES / "08_prevision_hebdomadaire.png")

    log.info("Regroupement des catégories")
    table = regroupement.profils(df)
    groupes, infos = regroupement.regrouper(table)
    groupes.insert(0, "categorie_fr", [CATEGORIES_FR.get(c, c) for c in groupes.index])
    groupes.to_csv(config.RAPPORTS / "groupes_categories.csv")
    sortie["regroupement"] = {**infos, "groupes": {
        int(g): list(grp["categorie_fr"]) for g, grp in groupes.groupby("groupe")}}
    figures.groupes(groupes, config.FIGURES / "09_groupes_fraudes.png", CATEGORIES_FR)

    (config.RAPPORTS / "metriques.json").write_text(
        json.dumps(sortie, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    log.info("Résultats écrits dans %s", config.RAPPORTS.relative_to(config.RACINE))


if __name__ == "__main__":
    main()
