"""Prévision du nombre hebdomadaire de signalements d'atteinte à l'identité.

On prédit la semaine suivante à partir des semaines passées. On compare :
- deux références simples (la semaine dernière; la moyenne des 4 dernières);
- une régression Ridge sur des variables de retard;
- la même régression avec, en plus, les comptes exposés dans des fuites de
  données récentes. C'est la question qu'on veut trancher : les grosses
  fuites aident-elles à prévoir les signalements d'identité ?
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DATE_COUPURE = pd.Timestamp("2024-07-01")


def serie_hebdomadaire(signalements: pd.DataFrame, exposition: pd.Series | None) -> pd.DataFrame:
    identite = signalements[signalements["atteinte_identite"]]
    semaines = identite.groupby("semaine").size().rename("signalements").to_frame()
    # On enlève la première et la dernière semaine, souvent incomplètes.
    semaines = semaines.iloc[1:-1]
    index = pd.date_range(semaines.index.min(), semaines.index.max(), freq="W-MON")
    semaines = semaines.reindex(index, fill_value=0)
    semaines.index.name = "semaine"
    if exposition is not None:
        exposition = exposition.copy()
        exposition.index = pd.to_datetime(exposition.index)
        semaines["comptes_exposes"] = exposition.reindex(index, fill_value=0).values
    else:
        semaines["comptes_exposes"] = 0
    return semaines


def variables(serie: pd.DataFrame) -> pd.DataFrame:
    x = pd.DataFrame(index=serie.index)
    y = serie["signalements"]
    for k in (1, 2, 3, 4, 8):
        x[f"retard_{k}"] = y.shift(k)
    x["moyenne_4"] = y.shift(1).rolling(4).mean()
    x["moyenne_12"] = y.shift(1).rolling(12).mean()
    semaine_annee = serie.index.isocalendar().week.astype(int)
    x["saison_sin"] = np.sin(2 * np.pi * semaine_annee / 52)
    x["saison_cos"] = np.cos(2 * np.pi * semaine_annee / 52)
    expo = np.log1p(serie["comptes_exposes"])
    x["fuites_1_4"] = expo.shift(1).rolling(4).sum()
    x["fuites_5_8"] = expo.shift(5).rolling(4).sum()
    return x


def _mesures(y_vrai, y_pred) -> dict:
    return {
        "mae": round(float(mean_absolute_error(y_vrai, y_pred)), 2),
        "rmse": round(float(np.sqrt(mean_squared_error(y_vrai, y_pred))), 2),
        "mape_pct": round(float(np.mean(np.abs((y_vrai - y_pred) / np.maximum(y_vrai, 1))) * 100), 2),
    }


def evaluer(serie: pd.DataFrame, coupure: pd.Timestamp = DATE_COUPURE) -> tuple[dict, pd.DataFrame]:
    x = variables(serie).dropna()
    y = serie.loc[x.index, "signalements"]
    app, test = x.index < coupure, x.index >= coupure
    sans_fuites = [c for c in x.columns if not c.startswith("fuites")]

    predictions = pd.DataFrame({"reel": y[test]})
    predictions["semaine_precedente"] = x.loc[test, "retard_1"]
    predictions["moyenne_4_semaines"] = x.loc[test, "moyenne_4"]

    modeles = {
        "ridge_sans_fuites": sans_fuites,
        "ridge_avec_fuites": list(x.columns),
    }
    for nom, cols in modeles.items():
        modele = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
        modele.fit(x.loc[app, cols], y[app])
        predictions[nom] = np.clip(modele.predict(x.loc[test, cols]), 0, None)

    resultats = {
        "n_semaines_apprentissage": int(app.sum()),
        "n_semaines_test": int(test.sum()),
        "coupure_temporelle": coupure.date().isoformat(),
        "modeles": {nom: _mesures(predictions["reel"], predictions[nom])
                    for nom in predictions.columns if nom != "reel"},
    }
    return resultats, predictions
