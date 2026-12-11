"""Sources 5 à 7 : le fichier JSON de la population, PostgreSQL et MongoDB.

MongoDB est testé avec mongomock (une base MongoDB en mémoire). PostgreSQL est testé contre
un vrai serveur seulement si POSTGRES_DSN_TESTS est défini : la CI le fait avec le conteneur
de docker-compose. On ne touche jamais à la base de travail (POSTGRES_DSN) depuis les tests.
"""

import json
import os

import pandas as pd
import pytest

from io_d import mod_json, mod_mongo, mod_postgres
from utils import mod_bases
from utils import mod_config as config

FUITES = config.ECHANTILLON / "fuites_echantillon.csv"


# --- Fichier JSON ---------------------------------------------------------------------------

def test_le_fichier_json_du_depot_est_valide():
    population, source = mod_json.lire()
    assert len(population) == 13
    assert population["population"].sum() == 41_608_982
    assert population.iloc[0]["province"] == "Ontario"
    assert source["tableau"] == "17-10-0009-01"


def test_un_json_dont_la_somme_ne_tombe_pas_juste_est_refuse(tmp_path):
    document = json.loads(config.POPULATION_JSON.read_text(encoding="utf-8"))
    document["provinces"][0]["population"] += 1
    chemin = tmp_path / "population.json"
    chemin.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="somme"):
        mod_json.lire(chemin)


def test_un_json_sans_les_provinces_est_refuse(tmp_path):
    chemin = tmp_path / "population.json"
    chemin.write_text(json.dumps({"source": {}, "canada": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="provinces"):
        mod_json.lire(chemin)


def test_taux_pour_100000_habitants():
    population = pd.DataFrame({"province": ["Québec", "Yukon"], "population": [200_000, 50_000]})
    # Deux années pile (731 jours) : 2 atteintes en 2 ans = 1 par an, sur 200 000 habitants.
    signalements = pd.DataFrame({"province": ["Québec", "Québec", "Québec", "Inconnu"],
                                 "atteinte_identite": [True, True, False, True],
                                 "date_recue": pd.to_datetime(["2021-01-01", "2022-06-01", "2022-06-01",
                                                               "2022-12-31"])})
    taux = mod_json.taux_par_province(signalements, population).set_index("province")
    assert taux.loc["Québec", "atteintes_identite"] == 2
    assert taux.loc["Québec", "taux_annuel_100k"] == 0.5
    assert taux.loc["Yukon", "atteintes_identite"] == 0


# --- MongoDB (mongomock) --------------------------------------------------------------------

@pytest.fixture()
def collection():
    mongomock = pytest.importorskip("mongomock")
    return mongomock.MongoClient()["observatoire"]["fuites"]


def test_une_fuite_devient_un_document_avec_un_tableau():
    fuites = pd.read_csv(FUITES).head(1)
    document = mod_mongo.en_documents(fuites)[0]
    assert document["_id"] == fuites.iloc[0]["nom"]
    assert isinstance(document["types_donnees"], list)
    assert "Email addresses" in document["types_donnees"]


def test_mongo_charge_puis_agrege(collection):
    fuites = pd.read_csv(FUITES)
    resultats, bilan = mod_mongo.collecter(fuites, collection=collection)
    assert bilan["documents"] == len(fuites)
    types = resultats["types_exposes"]
    assert len(types) == 10
    assert types.iloc[0]["type_donnees"] == "Email addresses"
    par_annee = resultats["par_annee"]
    assert par_annee["fuites"].sum() == len(fuites)
    assert par_annee["fuites_identite"].sum() == fuites["expose_identite"].sum()
    grosses = resultats["plus_grosses_identite"]
    assert len(grosses) == 5 and grosses["comptes_exposes"].is_monotonic_decreasing


def test_mongo_recharger_ne_duplique_pas(collection):
    fuites = pd.read_csv(FUITES)
    mod_mongo.collecter(fuites, collection=collection)
    _resultats, bilan = mod_mongo.collecter(fuites.head(10), collection=collection)
    assert bilan["documents"] == 10


# --- Étape des bases : rien ne plante si elles sont éteintes -------------------------------

def test_bases_eteintes_donnent_des_avertissements(monkeypatch):
    monkeypatch.setattr(mod_postgres, "disponible", lambda *a, **k: False)
    monkeypatch.setattr(mod_mongo, "disponible", lambda *a, **k: False)
    resultat = mod_bases.executer(echantillon=True)
    assert resultat["postgres"] is None and resultat["mongo"] is None
    assert [base for base, _ in resultat["avertissements"]] == ["PostgreSQL", "MongoDB"]
    assert resultat["erreurs"] == []


def test_pas_de_mongo_si_les_fuites_ont_echoue(monkeypatch):
    monkeypatch.setattr(mod_mongo, "disponible", lambda *a, **k: True)
    resultat = mod_bases.executer(sans_postgres=True, fuites_collectees=False)
    assert ("MongoDB", "pas de fuites collectées à enregistrer") in resultat["avertissements"]


# --- PostgreSQL (vrai serveur) --------------------------------------------------------------

DSN_TESTS = os.environ.get("POSTGRES_DSN_TESTS")


@pytest.fixture()
def dsn():
    if not DSN_TESTS or not mod_postgres.disponible(DSN_TESTS):
        pytest.skip("POSTGRES_DSN_TESTS non défini ou PostgreSQL éteint")
    if DSN_TESTS == config.POSTGRES_DSN:
        pytest.fail("POSTGRES_DSN_TESTS doit viser une autre base que POSTGRES_DSN : les tests la vident")
    return DSN_TESTS


def test_postgres_charge_et_interroge_l_echantillon(dsn):
    resultats, bilan = mod_postgres.collecter(mod_postgres.ECHANTILLON, dsn=dsn)
    assert bilan["origine"] == "echantillon"
    assert bilan["transactions"] == 3000
    assert bilan["fraudes"] == 492
    assert len(resultats["par_heure"]) == 24
    assert resultats["par_heure"]["transactions"].sum() == 3000
    montants = resultats["par_montant"]
    assert list(montants["tranche"]) == ["moins de 10", "10 à 50", "50 à 100", "100 à 500", "500 et plus"]
    assert montants["fraudes"].sum() == 492


def test_postgres_ne_recharge_pas_un_fichier_deja_charge(dsn):
    with mod_postgres.connecter(dsn) as connexion:
        mod_postgres.charger(connexion, mod_postgres.ECHANTILLON)
        with connexion.cursor() as curseur:
            curseur.execute("SELECT charge_le FROM chargement")
            avant = curseur.fetchone()[0]
        assert mod_postgres.charger(connexion, mod_postgres.ECHANTILLON) == 3000
        with connexion.cursor() as curseur:
            curseur.execute("SELECT charge_le FROM chargement")
            assert curseur.fetchone()[0] == avant
