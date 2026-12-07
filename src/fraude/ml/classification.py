"""Deux modèles de classification sur les signalements.

1. Triage : à la réception, ce signalement est-il une atteinte à l'identité ?
   Utile pour diriger le dossier vers la bonne équipe dès l'appel.
2. Perte : chez les victimes, y a-t-il eu une perte d'argent ?

Règles suivies pour ne pas tricher (fuite de données) :
- on n'utilise que ce qui est connu au moment de la réception du signalement;
- le montant perdu et le nombre de victimes ne servent jamais de variables;
- la validation est temporelle : on apprend sur le passé, on teste sur le futur.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score,
    precision_score, recall_score, roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder

DATE_COUPURE = pd.Timestamp("2024-07-01")

VARIABLES_TRIAGE = ["canal", "province", "methode", "genre", "langue", "tranche_age",
                    "type_plainte", "mois", "jour_semaine"]
VARIABLES_PERTE = ["canal", "province", "methode", "genre", "langue", "tranche_age",
                   "categorie", "mois", "jour_semaine"]


@dataclass
class Resultat:
    nom: str
    cible: str
    metriques: dict
    importance: pd.DataFrame
    matrice: list
    pipeline: Pipeline


def _encodeur_onehot(variables: list[str]) -> ColumnTransformer:
    return ColumnTransformer([(
        "cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=30), variables,
    )])


def _modeles(variables: list[str]) -> dict[str, Pipeline]:
    ordinal = ColumnTransformer([(
        "cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1,
                              encoded_missing_value=-1), variables,
    )])
    return {
        "Référence naïve (classe la plus fréquente)": Pipeline(
            [("prep", _encodeur_onehot(variables)), ("modele", DummyClassifier(strategy="most_frequent"))]),
        "Régression logistique": Pipeline(
            [("prep", _encodeur_onehot(variables)),
             ("modele", LogisticRegression(max_iter=2000, class_weight="balanced"))]),
        "Gradient boosting (arbres)": Pipeline(
            [("prep", ordinal),
             ("modele", HistGradientBoostingClassifier(
                 categorical_features=list(range(len(variables))), max_iter=300, learning_rate=0.08,
                 class_weight="balanced", random_state=42))]),
    }


def _metriques(y_vrai, y_pred, proba) -> dict:
    m = {
        "exactitude": accuracy_score(y_vrai, y_pred),
        "exactitude_equilibree": balanced_accuracy_score(y_vrai, y_pred),
        "precision": precision_score(y_vrai, y_pred, zero_division=0),
        "rappel": recall_score(y_vrai, y_pred, zero_division=0),
        "f1": f1_score(y_vrai, y_pred, zero_division=0),
    }
    if proba is not None and len(np.unique(y_vrai)) > 1:
        m["auc_roc"] = roc_auc_score(y_vrai, proba)
    return {k: round(float(v), 4) for k, v in m.items()}


def _preparer(df: pd.DataFrame, variables: list[str]) -> pd.DataFrame:
    x = df[variables].copy()
    for col in variables:
        x[col] = x[col].astype(str)
    return x


def entrainer(df: pd.DataFrame, cible: str, variables: list[str], nom: str,
              coupure: pd.Timestamp = DATE_COUPURE) -> tuple[list[Resultat], dict]:
    apprentissage = df[df["date_recue"] < coupure]
    test = df[df["date_recue"] >= coupure]
    x_app, y_app = _preparer(apprentissage, variables), apprentissage[cible].astype(int)
    x_test, y_test = _preparer(test, variables), test[cible].astype(int)

    resultats = []
    for nom_modele, pipe in _modeles(variables).items():
        pipe.fit(x_app, y_app)
        pred = pipe.predict(x_test)
        proba = pipe.predict_proba(x_test)[:, 1] if hasattr(pipe, "predict_proba") else None
        importance = pd.DataFrame()
        if not nom_modele.startswith("Référence"):
            sous_ech = x_test.sample(min(8000, len(x_test)), random_state=1)
            imp = permutation_importance(pipe, sous_ech, y_test.loc[sous_ech.index],
                                         scoring="balanced_accuracy", n_repeats=3, random_state=1)
            importance = (pd.DataFrame({"variable": variables, "importance": imp.importances_mean})
                          .sort_values("importance", ascending=False))
        resultats.append(Resultat(
            nom=nom_modele, cible=cible, metriques=_metriques(y_test, pred, proba),
            importance=importance, matrice=confusion_matrix(y_test, pred).tolist(), pipeline=pipe,
        ))

    contexte = {
        "probleme": nom, "cible": cible, "variables": variables,
        "coupure_temporelle": coupure.date().isoformat(),
        "n_apprentissage": int(len(x_app)), "n_test": int(len(x_test)),
        "taux_positif_apprentissage": round(float(y_app.mean()), 4),
        "taux_positif_test": round(float(y_test.mean()), 4),
    }
    return resultats, contexte


def triage(df: pd.DataFrame):
    donnees = df[df["type_plainte"].isin(["Victim", "Attempt"])]
    return entrainer(donnees, "atteinte_identite", VARIABLES_TRIAGE,
                     "Triage : le signalement concerne-t-il une atteinte à l'identité ?")


def perte(df: pd.DataFrame):
    victimes = df[df["est_victime"]]
    return entrainer(victimes, "a_perte", VARIABLES_PERTE,
                     "Chez les victimes : y a-t-il eu une perte d'argent ?")
