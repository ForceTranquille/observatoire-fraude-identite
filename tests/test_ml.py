import pandas as pd

from fraude import nettoyage
from fraude.collecte import fichier_cafc
from fraude.config import ECHANTILLON
from fraude.ml import classification, regroupement, serie_temporelle


def _echantillon():
    return nettoyage.nettoyer(fichier_cafc.lire(ECHANTILLON / "cafc_echantillon.csv"))


def test_aucune_fuite_de_cible_dans_les_variables():
    interdites = {"perte", "nb_victimes", "a_perte", "atteinte_identite", "est_victime"}
    assert not interdites & set(classification.VARIABLES_TRIAGE)
    assert not interdites & set(classification.VARIABLES_PERTE)
    # Le triage ne doit pas voir la catégorie, c'est justement ce qu'il prédit
    assert "categorie" not in classification.VARIABLES_TRIAGE


def test_triage_sur_echantillon_bat_la_reference():
    resultats, contexte = classification.triage(_echantillon())
    assert contexte["n_apprentissage"] > 0 and contexte["n_test"] > 0
    reference, *modeles = resultats
    assert max(m.metriques["exactitude_equilibree"] for m in modeles) > reference.metriques["exactitude_equilibree"]


def test_validation_temporelle():
    df = _echantillon()
    coupure = classification.DATE_COUPURE
    assert df[df["date_recue"] < coupure]["date_recue"].max() < df[df["date_recue"] >= coupure]["date_recue"].min()


def test_variables_serie_sans_regarder_le_futur():
    index = pd.date_range("2023-01-02", periods=30, freq="W-MON")
    serie = pd.DataFrame({"signalements": range(30), "comptes_exposes": 0}, index=index)
    x = serie_temporelle.variables(serie)
    # La variable de retard 1 de la semaine t est la valeur de t-1
    assert x["retard_1"].iloc[10] == serie["signalements"].iloc[9]


def test_regroupement(monkeypatch):
    monkeypatch.setattr(regroupement, "MIN_SIGNALEMENTS", 30)
    table = regroupement.profils(_echantillon())
    assert len(table) >= 5
    groupes, infos = regroupement.regrouper(table, k_min=2, k_max=3)
    assert infos["k_retenu"] in (2, 3)
    assert len(groupes) == len(table)
