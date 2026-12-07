"""Apprentissage non supervisé : regrouper les types de fraude par profil.

Chaque catégorie de fraude est décrite par la façon dont elle arrive (canal,
méthode de sollicitation), par qui elle touche (âge) et par ses conséquences
(part de victimes, part avec perte, perte médiane). K-means regroupe ensuite
les catégories qui se ressemblent, sans qu'on lui dise quoi chercher.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

MIN_SIGNALEMENTS = 500


def profils(df: pd.DataFrame) -> pd.DataFrame:
    base = df[df["categorie"] != "Inconnu"]
    gardees = base["categorie"].value_counts()
    base = base[base["categorie"].isin(gardees[gardees >= MIN_SIGNALEMENTS].index)]

    def parts(colonne: str, top: int) -> pd.DataFrame:
        valeurs = base[colonne].value_counts().head(top).index
        t = pd.crosstab(base["categorie"], base[colonne], normalize="index")
        return t[[v for v in valeurs if v in t.columns]].add_prefix(f"{colonne}=")

    victimes = base[base["est_victime"]]
    resume = pd.DataFrame({
        "signalements": base.groupby("categorie").size(),
        "part_victimes": base.groupby("categorie")["est_victime"].mean(),
        "part_avec_perte": victimes.groupby("categorie")["a_perte"].mean(),
        "log_perte_mediane": np.log1p(victimes[victimes["a_perte"]].groupby("categorie")["perte"].median()),
    }).fillna(0)
    return pd.concat([resume, parts("methode", 7), parts("canal", 4), parts("tranche_age", 9)], axis=1).fillna(0)


def regrouper(table: pd.DataFrame, k_min: int = 3, k_max: int = 7) -> tuple[pd.DataFrame, dict]:
    x = StandardScaler().fit_transform(table.drop(columns=["signalements"]))
    scores = {}
    for k in range(k_min, min(k_max, len(table) - 1) + 1):
        etiquettes = KMeans(n_clusters=k, n_init=20, random_state=42).fit_predict(x)
        scores[k] = round(float(silhouette_score(x, etiquettes)), 4)
    meilleur_k = max(scores, key=scores.get)
    modele = KMeans(n_clusters=meilleur_k, n_init=20, random_state=42).fit(x)
    coords = PCA(n_components=2, random_state=42).fit_transform(x)

    resultat = table[["signalements", "part_victimes", "part_avec_perte"]].copy()
    resultat["groupe"] = modele.labels_
    resultat["pc1"], resultat["pc2"] = coords[:, 0], coords[:, 1]
    resultat["perte_mediane"] = np.expm1(table["log_perte_mediane"]).round(0)
    return resultat.sort_values(["groupe", "signalements"], ascending=[True, False]), {
        "k_retenu": int(meilleur_k), "silhouette_par_k": scores, "n_categories": int(len(table)),
    }
