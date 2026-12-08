"""Source 4 : scraping des pages publiques du Centre antifraude du Canada.

Deux pages :
- l'index A-Z des fraudes (le catalogue des stratagèmes connus);
- la rubrique des nouvelles (communiqués et alertes récentes).

Le robots.txt est vérifié avant chaque page. Si le site l'interdit, on
s'arrête proprement et on retourne une table vide.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

import pandas as pd
from bs4 import BeautifulSoup

from modele.mod_classes import FicheFraude, Nouvelle, en_dataframe
from utils import mod_utilitaire as http
from utils.mod_config import BRUT, CAFC_PAGE_AZ, CAFC_PAGE_NOUVELLES

log = logging.getLogger(__name__)

_MOTS_IDENTITE = re.compile(
    r"identit|usurp|renseignements personnels|hame[cç]onn|carte sim|vol de donn", re.I
)
_DATE_COMPLETE = re.compile(r"(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")
_DATE_MOIS = re.compile(r"/(20\d{2})/(0[1-9]|1[0-2])/")


def _page(url: str, copie: str, hors_ligne: bool = False) -> BeautifulSoup | None:
    """Télécharge une page (en gardant une copie brute) ou relit la copie."""
    chemin = BRUT / copie
    if hors_ligne:
        return BeautifulSoup(chemin.read_text(encoding="utf-8"), "html.parser")
    if not http.scraping_autorise(url):
        log.warning("Scraping refusé par robots.txt : %s", url)
        return None
    html = http.get(url).text
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(html, encoding="utf-8")
    return BeautifulSoup(html, "html.parser")


def analyser_index_az(soupe: BeautifulSoup, url_page: str = CAFC_PAGE_AZ) -> list[FicheFraude]:
    """Extrait chaque fraude de l'index A-Z avec sa lettre et son lien."""
    zone = soupe.find("main") or soupe
    fiches: list[FicheFraude] = []
    lettre = None
    for element in zone.find_all(["h2", "h3", "a"]):
        texte = element.get_text(" ", strip=True)
        if element.name in ("h2", "h3"):
            if len(texte) == 1 and texte.isalpha():
                lettre = texte.upper()
            continue
        href = element.get("href") or ""
        if lettre is None or not texte or href.startswith("#"):
            continue
        fiches.append(FicheFraude(titre=texte, lettre=lettre, url=urljoin(url_page, href)))
    # Une même fraude peut apparaître deux fois sur la page.
    vues, uniques = set(), []
    for fiche in fiches:
        if fiche.titre not in vues:
            vues.add(fiche.titre)
            uniques.append(fiche)
    return uniques


def analyser_nouvelles(soupe: BeautifulSoup, url_page: str = CAFC_PAGE_NOUVELLES) -> list[Nouvelle]:
    """Extrait les communiqués et alertes, avec la date tirée de l'URL."""
    zone = soupe.find("main") or soupe
    nouvelles = []
    for lien in zone.find_all("a"):
        titre = " ".join(lien.get_text(" ", strip=True).split())
        href = lien.get("href") or ""
        if len(titre) < 25 or href.startswith("#"):
            continue
        url = urljoin(url_page, href)
        date_pub = None
        if trouve := _DATE_COMPLETE.search(url):
            date_pub = "-".join(trouve.groups())
        elif trouve := _DATE_MOIS.search(url):
            date_pub = f"{trouve.group(1)}-{trouve.group(2)}-01"
        nouvelles.append(Nouvelle(titre=titre, url=url, date_publication=date_pub))
    return nouvelles


def collecter(hors_ligne: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retourne (fiches A-Z, nouvelles), avec un indicateur « lié à l'identité »."""
    fiches, nouvelles = pd.DataFrame(columns=FicheFraude._fields), pd.DataFrame(columns=Nouvelle._fields)
    soupe = _page(CAFC_PAGE_AZ, "cafc_index_az.html", hors_ligne)
    if soupe is not None:
        fiches = en_dataframe(analyser_index_az(soupe), FicheFraude._fields)
    soupe = _page(CAFC_PAGE_NOUVELLES, "cafc_nouvelles.html", hors_ligne)
    if soupe is not None:
        nouvelles = en_dataframe(analyser_nouvelles(soupe), Nouvelle._fields)
    for table in (fiches, nouvelles):
        table["lie_identite"] = table["titre"].astype(str).str.contains(_MOTS_IDENTITE)
    log.info("Scraping CAFC : %d fiches A-Z, %d nouvelles", len(fiches), len(nouvelles))
    return fiches, nouvelles
