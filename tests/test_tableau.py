"""Le tableau de bord se construit avec ou sans les résultats des étapes facultatives."""

import json

from io_d import mod_tableau
from utils import mod_config as config


def _bilan(tmp_path, monkeypatch, bilan):
    monkeypatch.setattr(config, "RAPPORTS", tmp_path)
    monkeypatch.setattr(config, "TRAITE", tmp_path)
    (tmp_path / "bilan_execution.json").write_text(json.dumps(bilan), encoding="utf-8")


def test_page_minimale(tmp_path, monkeypatch):
    _bilan(tmp_path, monkeypatch, {"cafc": {"signalements": 3000, "atteintes_identite": 1284, "part_identite": 0.428,
                                            "periode": ["2021-01-02", "2025-09-26"], "origine": "echantillon"}})
    page = mod_tableau.construire()
    assert page.startswith("<!doctype html>")
    assert "3 000" in page and "42,8 %" in page
    assert "1 / 8" in page                      # une seule source reçue
    assert "non reçue à cette exécution" in page


def test_les_sections_facultatives_apparaissent(tmp_path, monkeypatch):
    _bilan(tmp_path, monkeypatch, {
        "cafc": {"signalements": 10, "atteintes_identite": 4, "part_identite": 0.4, "periode": ["a", "b"]},
        "postgres": {"transactions": 284807, "fraudes": 492, "origine": "fichier_complet"},
        "jeu_tabulaire": {"lignes": 10, "variables_x": 19, "cible_1_pct": 40.0, "entrainement": 8, "test": 2},
        "modele": {"meilleur": "gradient_boosting", "auc_roc": 0.933}})
    page = mod_tableau.construire()
    assert "284 807 transactions" in page
    assert "Jeu tabulaire X1" in page and "0,933" in page
