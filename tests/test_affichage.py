import pandas as pd

from utils import mod_affichage as affichage


def test_nombres_a_la_francaise():
    assert affichage.entier(350361) == "350 361"
    assert affichage.pourcentage(41.43) == "41,4 %"
    assert affichage.dollars(2687420243.97) == "2 687 420 244 $"


def test_requete_en_mots_complets():
    df = pd.DataFrame({"categorie": ["Investments", "Spear Phishing"], "victimes_avec_perte": [17132, 2737],
                       "pertes_totales": [1382138342.0, 281667762.0]})
    texte = affichage.en_texte(affichage.requete("pertes_par_categorie", df))
    assert "Placements frauduleux" in texte and "Hameçonnage ciblé" in texte
    assert "1 382 138 342 $" in texte and "17 132" in texte
    assert "pertes_totales" not in texte and "_" not in texte


def test_tranches_age_dans_l_ordre():
    df = pd.DataFrame({"tranche_age": ["10-19", "100+", "1-9", "20-29"], "signalements": [5, 1, 2, 9]})
    lignes = [ligne for ligne in affichage.en_texte(affichage.requete("ages_fraude_identite", df)).splitlines()
              if " ans" in ligne]
    assert "1 à 9 ans" in lignes[0] and "10 à 19 ans" in lignes[1] and "100 ans et plus" in lignes[-1]


def test_collecte_resume_et_chiffres_cles():
    bilan = {"cafc": {"signalements": 10, "periode": ["2021-01-02", "2025-09-29"], "atteintes_identite": 4,
                      "part_identite": 0.4, "victimes": 6, "tentatives": 4, "pertes_totales": 1200.0,
                      "part_victimes_avec_perte": 0.5, "signalements_quebec": 2, "origine": "echantillon"},
             "sources_manquantes": ["fuites"]}
    assert "40,0 %" in affichage.resume(bilan) and "1 200 $" in affichage.resume(bilan)
    lignes = affichage.lignes_collecte(bilan)
    assert "OK" in lignes[0] and "échantillon de démonstration" in lignes[0]
    assert "ERR" in lignes[-1] and "Fuites de données" in lignes[-1]
    assert any("Statistique Canada" in ligne and "ERR" in ligne for ligne in lignes)
    assert "Pertes déclarées par les victimes" in affichage.en_texte(affichage.chiffres_cles(bilan["cafc"]))


def test_crochets_des_donnees_ne_sont_pas_du_balisage():
    df = pd.DataFrame({"date_publication": ["2026-12-01", "2026-12-02"],
                       "titre": ["[Mise à jour] Alerte", "Fraude [/b] test"]})
    texte = affichage.en_texte(affichage.tableau("Nouvelles", df))
    assert "[Mise à jour] Alerte" in texte and "Fraude [/b] test" in texte


def test_rapport_cml_lisible():
    from io_d import mod_rapport

    bilan = {"cafc": {"signalements": 10, "periode": ["2021-01-02", "2025-09-29"], "atteintes_identite": 4,
                      "part_identite": 0.4, "victimes": 6, "tentatives": 4, "pertes_totales": 1200.0,
                      "part_victimes_avec_perte": 0.5, "signalements_quebec": 2, "origine": "telechargement"},
             "sources_manquantes": ["fuites"], "kafka": {"signalements": 10, "rejetes": 0, "alertes_identite": 4}}
    texte = mod_rapport.construire(bilan)
    assert "⚠️ **Collecte incomplète**" in texte and "il manque catalogue des fuites" in texte
    assert "1 200 $" in texte and "40,0 %" in texte and "Téléchargé en direct" in texte
    assert "4 alertes" in texte and "0 message rejeté" in texte
    assert mod_rapport.barre(5, 10) == "██████░░░░░░"
