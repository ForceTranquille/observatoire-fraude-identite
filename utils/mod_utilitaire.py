"""Une session HTTP partagée : user-agent clair, reprises et pause polie."""

from __future__ import annotations

import logging
import time
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from utils.mod_config import DELAI_ENTRE_REQUETES, USER_AGENT

log = logging.getLogger(__name__)

_session: requests.Session | None = None
_dernier_appel: dict[str, float] = {}


def session() -> requests.Session:
    """Session requests partagée : user-agent clair et reprises automatiques."""
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "fr-CA,fr;q=0.9"})
        reprises = Retry(total=3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
        s.mount("https://", HTTPAdapter(max_retries=reprises))
        _session = s
    return _session


def _patienter(hote: str) -> None:
    """Respecte un délai minimum entre deux requêtes vers le même site."""
    ecoule = time.monotonic() - _dernier_appel.get(hote, 0.0)
    if ecoule < DELAI_ENTRE_REQUETES:
        time.sleep(DELAI_ENTRE_REQUETES - ecoule)
    _dernier_appel[hote] = time.monotonic()


def corriger_encodage(reponse: requests.Response) -> requests.Response:
    """Le site du Centre antifraude n'annonce pas de charset dans son en-tête HTTP.
    requests applique alors la norme HTTP (ISO-8859-1) et les accents deviennent
    « IdentitÃ© ». Sans charset déclaré, on lit la page en UTF-8, ce qu'elle est."""
    type_contenu = reponse.headers.get("Content-Type", "").lower()
    if "text/" in type_contenu and "charset" not in type_contenu:
        reponse.encoding = "utf-8"
    return reponse


def get(url: str, **kwargs) -> requests.Response:
    """GET poli (délai entre requêtes), erreur levée si le statut n'est pas 2xx."""
    _patienter(urlparse(url).netloc)
    reponse = session().get(url, timeout=kwargs.pop("timeout", 60), **kwargs)
    reponse.raise_for_status()
    return corriger_encodage(reponse)


def post(url: str, **kwargs) -> requests.Response:
    """POST poli : même délai entre requêtes et même contrôle du statut que get()."""
    _patienter(urlparse(url).netloc)
    reponse = session().post(url, timeout=kwargs.pop("timeout", 60), **kwargs)
    reponse.raise_for_status()
    return reponse


def scraping_autorise(url: str) -> bool:
    """Vérifie le robots.txt du site avant de scraper une page.

    Un robots.txt absent (404) veut dire qu'aucune règle ne s'applique.
    Si le fichier est illisible pour une autre raison, on reste prudent et on
    refuse.
    """
    racine = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    try:
        reponse = session().get(urljoin(racine, "/robots.txt"), timeout=30)
    except requests.RequestException as erreur:
        log.warning("robots.txt injoignable pour %s (%s) : on s'abstient", racine, erreur)
        return False
    if reponse.status_code == 404:
        log.info("Pas de robots.txt sur %s : aucune restriction déclarée", racine)
        return True
    if reponse.status_code != 200:
        log.warning("robots.txt de %s a répondu %s : on s'abstient", racine, reponse.status_code)
        return False
    analyseur = robotparser.RobotFileParser()
    analyseur.parse(reponse.text.splitlines())
    return analyseur.can_fetch(USER_AGENT, url)
