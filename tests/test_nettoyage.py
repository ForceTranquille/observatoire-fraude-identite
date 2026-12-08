import pandas as pd

from io_d import mod_fichiers as fichier_cafc
from utils import mod_transformations as nettoyage
from utils.mod_config import ECHANTILLON


def test_montant_texte_vers_nombre():
    s = pd.Series(["$0.00", "$1,234.56", "", "n/a"])
    assert nettoyage.montant(s).tolist() == [0.0, 1234.56, 0.0, 0.0]


def test_tranche_age_sans_apostrophe():
    s = pd.Series(["'30 - 39", "'Not Available / non disponible", "'100 +"])
    assert nettoyage.tranche_age(s).tolist() == ["30-39", "Inconnu", "100+"]


def test_nettoyage_echantillon():
    brut = fichier_cafc.lire(ECHANTILLON / "cafc_echantillon.csv")
    df = nettoyage.nettoyer(brut)
    assert len(df) == len(brut)
    assert df["identifiant"].is_unique
    assert df["date_recue"].is_monotonic_increasing
    assert (df["perte"] >= 0).all()
    # Les provinces sont traduites, les états américains regroupés
    assert "Quebec" not in set(df["province"])
    assert set(df["province"]) <= set(nettoyage.PROVINCES_FR.values()) | {"Inconnu", "Hors Canada"}
    # Une perte n'existe que chez une victime ou dans les cas non classés
    assert not df.loc[df["type_plainte"] == "Attempt", "a_perte"].any()


def test_resume_coherent():
    df = nettoyage.nettoyer(fichier_cafc.lire(ECHANTILLON / "cafc_echantillon.csv"))
    r = nettoyage.resume(df)
    assert r["signalements"] == len(df)
    assert 0 < r["part_identite"] < 1
    assert r["victimes"] + r["tentatives"] <= r["signalements"]
