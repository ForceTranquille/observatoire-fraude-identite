from datetime import date

from bs4 import BeautifulSoup

from modele.mod_classes import FuiteDonnees
from utils.mod_scraping import analyser_index_az, analyser_nouvelles

PAGE_AZ = """
<html><body><main>
  <a href="#a">Fraudes commençant par la lettre A</a>
  <h2>A</h2>
  <ul><li><a href="arnaque-fra.htm">Arnaques des grands-parents</a></li></ul>
  <h2>V</h2>
  <ul><li><a href="identity-identite-fra.htm">Vol d'identité et fraude à l'identité</a></li>
      <li><a href="identity-identite-fra.htm">Vol d'identité et fraude à l'identité</a></li></ul>
</main></body></html>
"""

PAGE_NOUVELLES = """
<html><body><main>
  <a href="../news-nouvelles/2026/2026-06-04-fra.htm">Communiqué : opération internationale contre la fraude</a>
  <a href="https://grc.ca/fr/nouvelles/2026/03/4351625">Avertissement sur les fraudes liées à un grand événement</a>
  <a href="#haut">Haut de page</a>
</main></body></html>
"""


def test_index_az():
    fiches = analyser_index_az(BeautifulSoup(PAGE_AZ, "html.parser"),
                               "https://exemple.ca/scams-fraudes/azindex-fra.htm")
    assert [f.lettre for f in fiches] == ["A", "V"]  # doublon retiré, ancre ignorée
    assert fiches[1].url == "https://exemple.ca/scams-fraudes/identity-identite-fra.htm"


def test_nouvelles_dates():
    nouvelles = analyser_nouvelles(BeautifulSoup(PAGE_NOUVELLES, "html.parser"),
                                   "https://exemple.ca/scams-fraudes/rubrique-fra.htm")
    assert [n.date_publication for n in nouvelles] == ["2026-06-04", "2026-03-01"]


def test_fuite_expose_identite():
    commune = dict(nom="x", date_fuite=date(2024, 1, 1), date_ajout=date(2024, 2, 1), comptes_exposes=10)
    assert FuiteDonnees(**commune, types_donnees=("Email addresses", "Dates of birth")).expose_identite
    assert not FuiteDonnees(**commune, types_donnees=("Email addresses", "Passwords")).expose_identite


def test_accents_lus_en_utf8_sans_charset_declare():
    """Le site du Centre antifraude n'annonce pas de charset : sans correction, « identité » devient « identitÃ© »."""
    import requests

    from utils import mod_utilitaire as http

    reponse = requests.Response()
    reponse._content = "Vol d'identité et fraude à l'identité".encode()
    reponse.headers["Content-Type"] = "text/html"
    reponse.encoding = "ISO-8859-1"  # ce que requests choisit quand le charset manque
    assert http.corriger_encodage(reponse).text == "Vol d'identité et fraude à l'identité"
    reponse.headers["Content-Type"] = "text/html; charset=windows-1252"
    reponse.encoding = "windows-1252"
    assert http.corriger_encodage(reponse).encoding == "windows-1252"  # un charset déclaré est respecté
