"""Source 1 : les signalements du Centre antifraude du Canada.

Le fichier (environ 75 Mo, 350 000 lignes) est publié chaque trimestre sur le
portail du gouvernement ouvert. On demande d'abord à l'API CKAN du portail
quelle est la ressource CSV la plus récente, puis on la télécharge.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from utils import mod_config as config
from utils import mod_utilitaire as http
from utils.mod_config import BRUT, CAFC_DATASET_ID, CKAN_PACKAGE_SHOW

log = logging.getLogger(__name__)

# Les colonnes du fichier sont bilingues. On garde la version anglaise de
# chaque paire et on la renomme en français pour le reste du projet.
COLONNES = {
    "Numéro d'identification / Number ID": "identifiant",
    "Date Received / Date reçue": "date_recue",
    "Complaint Received Type": "canal",
    "Province/State": "province",
    "Fraud and Cybercrime Thematic Categories": "categorie",
    "Solicitation Method": "methode",
    "Gender": "genre",
    "Language of Correspondence": "langue",
    "Victim Age Range / Tranche d'âge des victimes": "tranche_age",
    "Complaint Type": "type_plainte",
    "Number of Victims / Nombre de victimes": "nb_victimes",
    "Dollar Loss /pertes financières": "perte",
}


def trouver_ressource_csv() -> dict:
    """Retourne la ressource CSV la plus récente du jeu de données."""
    reponse = http.get(CKAN_PACKAGE_SHOW, params={"id": CAFC_DATASET_ID})
    paquet = reponse.json()["result"]
    csvs = [r for r in paquet["resources"] if (r.get("format") or "").upper() == "CSV"]
    if not csvs:
        raise RuntimeError("Aucune ressource CSV trouvée dans le jeu de données du CAFC")
    csvs.sort(key=lambda r: r.get("last_modified") or r.get("created") or "", reverse=True)
    ressource = csvs[0]
    log.info("Ressource CAFC : %s (modifiée %s)", ressource["url"].rsplit("/", 1)[-1],
             ressource.get("last_modified"))
    return ressource


def telecharger(destination: Path | None = None, forcer: bool = False) -> Path:
    """Télécharge le CSV du CAFC dans donnees/raw (une seule fois, sauf si forcer)."""
    ressource = trouver_ressource_csv()
    nom = ressource["url"].rsplit("/", 1)[-1]
    destination = destination or BRUT / nom
    if destination.exists() and not forcer:
        log.info("Déjà téléchargé : %s", destination.name)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporaire = destination.with_suffix(".part")
    try:
        with http.get(ressource["url"], stream=True, timeout=300) as reponse, open(temporaire, "wb") as fichier:
            for bloc in reponse.iter_content(chunk_size=1 << 20):
                fichier.write(bloc)
    except Exception:
        temporaire.unlink(missing_ok=True)
        raise
    if temporaire.stat().st_size < 1_000_000:
        temporaire.unlink()
        raise RuntimeError("Fichier CAFC anormalement petit : téléchargement incomplet ?")
    temporaire.rename(destination)
    log.info("CSV CAFC téléchargé : %.1f Mo", destination.stat().st_size / 1e6)
    return destination


def lire(chemin: Path) -> pd.DataFrame:
    """Lit le CSV brut et ne garde que les colonnes utiles, renommées."""
    brut = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    manquantes = set(COLONNES) - set(brut.columns)
    if manquantes:
        raise ValueError(f"Colonnes absentes du fichier CAFC : {sorted(manquantes)}")
    return brut[list(COLONNES)].rename(columns=COLONNES)


def ecrire_lot(lignes: list[dict], prefixe: str) -> None:
    """Écrit des messages en JSON Lines dans donnees/flux/<prefixe>/annee=/mois=/jour=/."""
    if not lignes:
        return
    maintenant = datetime.now(timezone.utc)
    dossier = (config.FLUX / prefixe
               / f"annee={maintenant:%Y}" / f"mois={maintenant:%m}" / f"jour={maintenant:%d}")
    dossier.mkdir(parents=True, exist_ok=True)
    with open(dossier / f"lot_{maintenant:%H%M%S%f}.jsonl", "w", encoding="utf-8") as f:
        for ligne in lignes:
            f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
