"""Pipeline de collecte complet : sources -> nettoyage -> DataFrames -> fichiers.

Cinq sources sont collectées ici : le fichier CSV du Centre antifraude, deux API, le scraping
et le fichier JSON de la population. Les deux bases de données (PostgreSQL et MongoDB)
tournent dans Docker et sont collectées à part, par utils/mod_bases.py.

Utilisation :
    python -m utils.mod_pipeline                 # collecte tout depuis Internet
    python -m utils.mod_pipeline --cafc FICHIER  # utilise un CSV du CAFC déjà téléchargé
    python -m utils.mod_pipeline --hors-ligne    # relit les copies brutes de donnees/raw
    python -m utils.mod_pipeline --echantillon   # mode démo avec l'échantillon du dépôt
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from io_d import mod_fichiers as fichier_cafc
from io_d import mod_json as fichier_json
from utils import mod_api_fuites as api_fuites
from utils import mod_api_statcan as api_statcan
from utils import mod_config as config
from utils import mod_scraping as scraping_cafc
from utils import mod_transformations as nettoyage

log = logging.getLogger("fraude.pipeline")


def _enregistrer(table: pd.DataFrame, nom: str) -> None:
    chemin = config.TRAITE / f"{nom}.parquet"
    table.to_parquet(chemin, index=False)
    log.info("  -> %s (%d lignes)", chemin.relative_to(config.RACINE), len(table))


def _etape(nom: str, fonction, *args):
    """Exécute une étape sans faire tomber tout le pipeline si une source flanche."""
    try:
        return fonction(*args)
    except Exception as erreur:  # noqa: BLE001
        log.error("Étape « %s » en échec : %s", nom, erreur)
        return None


def executer(cafc: Path | None = None, echantillon: bool = False, hors_ligne: bool = False) -> dict:
    """Lance la collecte des cinq sources, nettoie, enregistre en Parquet et retourne le bilan."""
    config.preparer_dossiers()
    bilan: dict = {}

    # 1. Fichier : signalements du Centre antifraude
    if echantillon:
        chemin = config.ECHANTILLON / "cafc_echantillon.csv"
    elif cafc:
        chemin = cafc
    elif hors_ligne:
        copies = sorted(config.BRUT.glob("cafc-open-gouv-database-*.csv"))
        if not copies:
            raise FileNotFoundError("Mode hors ligne : aucun CSV du CAFC dans donnees/raw. "
                                    "Lancez d'abord la collecte en ligne.")
        chemin = copies[-1]
    else:
        chemin = fichier_cafc.telecharger()
    log.info("1/5 Fichier CAFC : %s", chemin.name)
    signalements = nettoyage.nettoyer(fichier_cafc.lire(chemin))
    _enregistrer(signalements, "signalements")
    if echantillon:
        origine = "echantillon"
    elif cafc or hors_ligne:
        origine = "fichier_local"
    else:
        origine = "telechargement"
    bilan["cafc"] = {**nettoyage.resume(signalements), "origine": origine}

    # 2. API : statistiques policières de Statistique Canada
    log.info("2/5 API Statistique Canada")
    resultat = _etape("statcan", api_statcan.collecter)
    if resultat is not None:
        police, origine = resultat
        _enregistrer(police, "police_identite")
        bilan["statcan"] = {"valeurs": int(len(police)), "origine": origine,
                            "annees": [int(police.annee.min()), int(police.annee.max())]}

    # 3. API : catalogue des fuites de données
    log.info("3/5 API fuites de données")
    if echantillon:
        fuites = pd.read_csv(config.ECHANTILLON / "fuites_echantillon.csv")
    else:
        fuites = _etape("fuites", api_fuites.collecter, hors_ligne)
    if fuites is not None:
        _enregistrer(fuites, "fuites")
        bilan["fuites"] = {"fuites": int(len(fuites)),
                           "origine": "echantillon" if echantillon else ("copie_brute" if hors_ligne else "api"),
                           "touchant_identite": int(fuites["expose_identite"].sum()),
                           "comptes_exposes": int(fuites["comptes_exposes"].sum())}

    # 4. Scraping : pages du Centre antifraude
    log.info("4/5 Scraping du site du Centre antifraude")
    if not echantillon:
        resultat = _etape("scraping", scraping_cafc.collecter, hors_ligne)
        if resultat is not None:
            fiches, nouvelles = resultat
            _enregistrer(fiches, "fiches_fraudes")
            _enregistrer(nouvelles, "nouvelles_cafc")
            bilan["scraping"] = {"fiches": int(len(fiches)), "nouvelles": int(len(nouvelles)),
                                 "origine": "copie_brute" if hors_ligne else "site",
                                 "fiches_identite": int(fiches["lie_identite"].sum())}

    # 5. Fichier JSON : population par province, pour des taux pour 100 000 habitants
    log.info("5/5 Fichier JSON de la population")
    resultat = _etape("population", fichier_json.collecter, signalements)
    if resultat is not None:
        taux, bilan["population"] = resultat
        _enregistrer(taux, "identite_par_habitant")

    manquantes = [s for s in ("fuites", "population") + (() if echantillon else ("scraping",)) if s not in bilan]
    bilan["sources_manquantes"] = manquantes
    (config.RAPPORTS / "bilan_collecte.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Collecte terminée")
    return bilan


def main() -> None:
    """Point d'entrée en ligne de commande du pipeline seul."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("--cafc", type=Path, help="CSV du CAFC déjà téléchargé")
    parseur.add_argument("--hors-ligne", action="store_true", help="relit les copies brutes de donnees/raw")
    parseur.add_argument("--echantillon", action="store_true", help="mode démo avec l'échantillon du dépôt")
    args = parseur.parse_args()
    bilan = executer(cafc=args.cafc, echantillon=args.echantillon, hors_ligne=args.hors_ligne)
    print(json.dumps(bilan, ensure_ascii=False, indent=2))
    if bilan["sources_manquantes"]:
        raise SystemExit(f"Sources manquantes : {', '.join(bilan['sources_manquantes'])}")


if __name__ == "__main__":
    main()
