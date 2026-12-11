"""T2 à T4 : assemblage des sources, EDA, prétraitement, fournisseur de données et modèle."""

import pandas as pd
import pytest

from io_d import mod_fichiers, mod_fournisseur, mod_json
from utils import mod_config as config
from utils import mod_eda, mod_pretraitement, mod_transformations


@pytest.fixture(scope="module")
def signalements():
    chemin = config.ECHANTILLON / "cafc_echantillon.csv"
    return mod_transformations.nettoyer(mod_fichiers.lire(chemin))


@pytest.fixture(scope="module")
def brut(signalements):
    population, _source = mod_json.lire()
    fuites = pd.read_csv(config.ECHANTILLON / "fuites_echantillon.csv")
    police = pd.read_csv(config.REFERENCE / "statcan_identite.csv")
    return mod_pretraitement.assembler(signalements, fuites, police, None, population)


def test_la_categorie_ne_fait_pas_partie_des_variables(brut):
    # La cible est tirée de la catégorie : la garder dans X donnerait la réponse au modèle.
    assert "categorie" not in brut.columns
    assert set(brut["y"].unique()) <= {0, 1}


def test_le_cumul_des_fuites_ne_compte_que_les_jours_d_avant():
    jours = pd.to_datetime(["2024-01-01", "2024-01-10"])
    cumul = mod_pretraitement._cumul_glissant(pd.Series(jours), pd.Series([100, 5]),
                                              pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-31"), 28)
    assert cumul[pd.Timestamp("2024-01-01")] == 0          # le jour même n'est pas compté
    assert cumul[pd.Timestamp("2024-01-02")] == 100
    assert cumul[pd.Timestamp("2024-01-11")] == 105
    assert cumul[pd.Timestamp("2024-01-30")] == 5          # la fuite du 1er janvier a plus de 28 jours


def test_l_eda_repere_la_part_de_la_cible(brut):
    resultat = mod_eda.analyser(brut, ecrire=False)
    assert resultat["resume"]["lignes"] == len(brut)
    assert resultat["resume"]["cible_1_pct"] == round(100 * brut["y"].mean(), 1)
    assert any(m["colonne"] == "tranche_age" and m["manquantes_pct"] > 0 for m in resultat["manquantes"])


def test_le_pretraitement_ne_laisse_aucun_trou_et_finit_par_y(brut):
    table = mod_pretraitement.pretraiter(brut)
    assert table.isna().sum().sum() == 0
    assert table.columns[0] == "identifiant" and table.columns[-1] == "y"
    assert "perte" not in table.columns and "log_perte" in table.columns
    assert table["identifiant"].is_unique


def test_le_decoupage_80_20_est_stratifie_et_reproductible(brut):
    table = mod_pretraitement.pretraiter(brut)
    entrainement, test = mod_fournisseur.decouper(table)
    assert len(entrainement) + len(test) == len(table)
    assert set(entrainement["identifiant"]).isdisjoint(test["identifiant"])
    assert abs(len(entrainement) / len(table) - 0.8) < 0.01
    assert abs(entrainement["y"].mean() - test["y"].mean()) < 0.01
    encore, _ = mod_fournisseur.decouper(table)
    assert list(encore["identifiant"]) == list(entrainement["identifiant"])


def test_le_dictionnaire_numerote_x1_a_xn(brut):
    table = mod_pretraitement.pretraiter(brut)
    roles = [v["role"] for v in mod_fournisseur.dictionnaire(table)]
    assert roles[0] == "identifiant" and roles[-1] == "y"
    assert roles[1:-1] == [f"X{i}" for i in range(1, len(roles) - 1)]


def test_le_modele_fait_mieux_que_la_reference(brut):
    pytest.importorskip("sklearn")
    from utils import mod_modele

    table = mod_pretraitement.pretraiter(brut)
    entrainement, test = mod_fournisseur.decouper(table)
    bilan = mod_modele.developper(entrainement, test, enregistrer=False)
    assert bilan["resultats"]["reference_classe_majoritaire"]["auc_roc"] == 0.5
    assert bilan["resultats"][bilan["meilleur"]]["auc_roc"] > 0.7


def test_un_index_non_contigu_ne_decale_pas_les_colonnes(signalements):
    # Les signalements sont mélangés et coupés : chaque ligne doit garder SES valeurs de contexte.
    population, _source = mod_json.lire()
    fuites = pd.read_csv(config.ECHANTILLON / "fuites_echantillon.csv")
    melanges = signalements.sample(frac=1, random_state=3).iloc[100:]
    table = mod_pretraitement.assembler(melanges, fuites, None, None, population)
    attendu = mod_pretraitement.assembler(melanges.reset_index(drop=True), fuites, None, None, population)
    pd.testing.assert_frame_equal(table, attendu)
    assert (table["y"].to_numpy() == melanges["categorie"].isin(config.CATEGORIES_IDENTITE).to_numpy()).all()
    assert table["comptes_exposes_4_semaines"].notna().all()


def test_le_taux_de_la_police_est_celui_deja_publie():
    police = pd.DataFrame({"annee": [2021, 2022], "geographie": "Canada", "infraction": "Fraude à l'identité",
                           "statistique": "taux_100k", "valeur": [60.0, 55.0]})
    signalements = pd.DataFrame({"identifiant": ["1", "2", "3"], "categorie": ["Other"] * 3,
                                 "date_recue": pd.to_datetime(["2022-03-01", "2023-03-01", "2024-03-01"]),
                                 **{c: "x" for c in ("province", "tranche_age", "genre", "langue", "canal",
                                                     "methode", "type_plainte")},
                                 "nb_victimes": 0, "perte": 0.0})
    table = mod_pretraitement.pretraiter(mod_pretraitement.assembler(signalements, police=police))
    assert list(table["taux_police_canada"]) == [60.0, 55.0, 55.0]   # 2022 -> taux 2021; 2024 -> dernier connu
    assert {"population_province", "comptes_exposes_4_semaines", "nouvelles_cafc_30_jours"} <= set(table.columns)
