"""T4 : développement du modèle f, à partir des 80 % d'entraînement du fournisseur de données.

    {X1 ... XN}  ->  f(X)  ->  ŷ : prédiction (1 = atteinte à l'identité)

Le modèle apprend sur entrainement.csv (80 %), puis on mesure ce qu'il vaut sur test.csv
(20 %), des signalements qu'il n'a jamais vus. Trois modèles sont comparés :

    - la référence : toujours prédire la classe la plus fréquente (un modèle doit faire mieux);
    - une régression logistique (variables catégorielles en one-hot, numériques standardisées);
    - un gradient boosting sur arbres (HistGradientBoosting de scikit-learn).

Le meilleur, selon l'aire sous la courbe ROC sur le test, est enregistré dans
modeles/modele_identite.joblib. Les résultats vont dans rapports/modele.json et modele.md.

    python -m utils.mod_modele
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from io_d import mod_fournisseur
from utils import mod_config as config

log = logging.getLogger(__name__)

# Variables livrées par le fournisseur mais écartées du modèle. Le Centre antifraude n'inscrit
# presque jamais de montant pour une fraude d'identité (perte déclarée dans 1,9 % de ces
# signalements, contre 41 % pour les autres) : la perte trahit la catégorie à cause de la façon
# dont les signalements sont saisis, pas à cause de la fraude elle-même. La garder gonflerait
# les résultats (fuite d'information).
VARIABLES_EXCLUES = ["log_perte", "a_perte"]

DOSSIER_MODELES = config.RACINE / "modeles"
FICHIER_MODELE = DOSSIER_MODELES / "modele_identite.joblib"


def _separer(table: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    exclues = [c for c in ("identifiant", "y", *VARIABLES_EXCLUES) if c in table]
    return table.drop(columns=exclues), table["y"]


def candidats(categorielles: list[str], numeriques: list[str], graine: int = mod_fournisseur.GRAINE) -> dict:
    """Les trois modèles comparés, chacun avec son prétraitement propre (encodage)."""
    from sklearn.compose import ColumnTransformer
    from sklearn.dummy import DummyClassifier
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

    one_hot = ColumnTransformer([
        ("categorielles", OneHotEncoder(handle_unknown="ignore", min_frequency=50), categorielles),
        ("numeriques", StandardScaler(), numeriques),
    ])
    ordinal = ColumnTransformer([
        ("categorielles", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), categorielles),
        ("numeriques", "passthrough", numeriques),
    ])
    rangs = list(range(len(categorielles)))
    return {
        "reference_classe_majoritaire": DummyClassifier(strategy="most_frequent"),
        "regression_logistique": Pipeline([("encodage", one_hot),
                                           ("modele", LogisticRegression(max_iter=1000))]),
        "gradient_boosting": Pipeline([("encodage", ordinal),
                                       ("modele", HistGradientBoostingClassifier(categorical_features=rangs,
                                                                                 random_state=graine))]),
    }


def evaluer(modele, X: pd.DataFrame, y: pd.Series) -> dict:
    """Métriques sur le test : exactitude, précision, rappel, F1, aire sous la courbe ROC."""
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

    prediction = modele.predict(X)
    probabilite = modele.predict_proba(X)[:, 1]
    return {
        "exactitude": round(float(accuracy_score(y, prediction)), 4),
        "precision": round(float(precision_score(y, prediction, zero_division=0)), 4),
        "rappel": round(float(recall_score(y, prediction, zero_division=0)), 4),
        "f1": round(float(f1_score(y, prediction, zero_division=0)), 4),
        "auc_roc": round(float(roc_auc_score(y, probabilite)), 4),
    }


def developper(entrainement: pd.DataFrame, test: pd.DataFrame, enregistrer: bool = True) -> dict:
    """Entraîne les candidats sur les 80 %, les évalue sur les 20 %, garde le meilleur."""
    X_entr, y_entr = _separer(entrainement)
    X_test, y_test = _separer(test)
    categorielles = [c for c in X_entr.columns if not pd.api.types.is_numeric_dtype(X_entr[c])]
    numeriques = [c for c in X_entr.columns if c not in categorielles]

    resultats, modeles = {}, {}
    for nom, modele in candidats(categorielles, numeriques).items():
        modele.fit(X_entr, y_entr)
        resultats[nom] = evaluer(modele, X_test, y_test)
        modeles[nom] = modele
        log.info("%s : %s", nom, resultats[nom])

    meilleur = max((n for n in resultats if n != "reference_classe_majoritaire"),
                   key=lambda n: resultats[n]["auc_roc"])
    bilan = {"entrainement": int(len(entrainement)), "test": int(len(test)), "variables": len(X_entr.columns),
             "variables_exclues": [c for c in VARIABLES_EXCLUES if c in entrainement], "meilleur": meilleur,
             "resultats": resultats}
    if enregistrer:
        import joblib

        DOSSIER_MODELES.mkdir(exist_ok=True)
        joblib.dump(modeles[meilleur], FICHIER_MODELE)
        config.RAPPORTS.mkdir(exist_ok=True)
        (config.RAPPORTS / "modele.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
        (config.RAPPORTS / "modele.md").write_text(_markdown(bilan), encoding="utf-8")
    return bilan


NOMS = {"reference_classe_majoritaire": "Référence (classe majoritaire)",
        "regression_logistique": "Régression logistique", "gradient_boosting": "Gradient boosting"}


def _entier(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _virgule(x: float) -> str:
    return f"{x:.4f}".replace(".", ",")


def _markdown(bilan: dict) -> str:
    lignes = ["# Développement du modèle (T4)", "",
              f"Entraînement sur **{_entier(bilan['entrainement'])}** signalements (80 %), évaluation sur "
              f"**{_entier(bilan['test'])}** (20 %) jamais vus, avec {bilan['variables']} variables X.",
              "", "| Modèle | Exactitude | Précision | Rappel | F1 | AUC ROC |", "|---|---:|---:|---:|---:|---:|"]
    for nom, m in bilan["resultats"].items():
        gras = "**" if nom == bilan["meilleur"] else ""
        lignes.append(f"| {gras}{NOMS.get(nom, nom)}{gras} | {_virgule(m['exactitude'])} | "
                      f"{_virgule(m['precision'])} | {_virgule(m['rappel'])} | {_virgule(m['f1'])} | "
                      f"{gras}{_virgule(m['auc_roc'])}{gras} |")
    lignes += ["", f"Modèle retenu : **{NOMS.get(bilan['meilleur'])}**, enregistré dans "
               "`modeles/modele_identite.joblib`.", "",
               "La référence prédit toujours la classe la plus fréquente : son AUC de 0,5 est le niveau du hasard. "
               "Un modèle utile doit faire nettement mieux.", "",
               f"Variables écartées du modèle : {', '.join(bilan['variables_exclues']) or 'aucune'}. Le Centre "
               "antifraude n'inscrit presque jamais de perte pour une fraude d'identité : la perte révèle la "
               "catégorie par la façon dont les signalements sont saisis (fuite d'information).", "",
               "Le moyen utilisé par le fraudeur (`methode`) reste la variable la plus forte : l'hameçonnage se "
               "définit en partie par son moyen (courriel, texto), et la méthode est souvent inconnue pour une "
               "fraude d'identité. Le score dit donc surtout qu'on reconnaît bien ces profils de signalements."]
    return "\n".join(lignes) + "\n"


def etape_modele() -> dict:
    """T4 (appelée par mod_main.py et le DAG) : relit les fichiers 80/20 du fournisseur et développe f."""
    dossier: Path = mod_fournisseur.DOSSIER
    if not (dossier / "entrainement.csv").exists():
        raise FileNotFoundError("Pas de jeu d'entraînement : lancer d'abord le prétraitement (T3)")
    lire = {"dtype": {"identifiant": str}}
    return developper(pd.read_csv(dossier / "entrainement.csv", **lire), pd.read_csv(dossier / "test.csv", **lire))


def main() -> None:
    """Point d'entrée en ligne de commande."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    try:
        bilan = etape_modele()
    except FileNotFoundError as erreur:
        raise SystemExit(f"{erreur} (python -m utils.mod_pretraitement)") from erreur
    print(json.dumps(bilan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
