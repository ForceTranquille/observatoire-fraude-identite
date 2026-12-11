"""Le site GitHub Pages : liens réécrits entre les pages, menu commun."""

import re
from pathlib import PurePosixPath

from io_d import mod_site


def test_un_lien_md_devient_une_page_du_site():
    lien = mod_site._lien("docs/rapport.md", PurePosixPath("README.md"), "projet.html")
    assert lien == "docs/rapport.html"
    lien = mod_site._lien("preparation_modele.md#t4", PurePosixPath("docs/rapport.md"), "docs/rapport.html")
    assert lien == "preparation_modele.html#t4"
    lien = mod_site._lien("../../CHANGELOG.md", PurePosixPath("docs/uml/README.md"), "docs/uml/index.html")
    assert lien == "../../journal.html"


def test_un_lien_vers_du_code_pointe_vers_github():
    lien = mod_site._lien("../io_d/mod_json.py", PurePosixPath("docs/sources_bases_donnees.md"),
                          "docs/sources_bases_donnees.html")
    assert lien == f"{mod_site.DEPOT}/blob/main/io_d/mod_json.py"
    assert mod_site._lien("https://exemple.ca", PurePosixPath("README.md"), "projet.html") == "https://exemple.ca"


def test_le_menu_marque_la_page_courante():
    menu = mod_site.menu("docs/rapport.html")
    assert 'href="../docs/rapport.html" aria-current="page"' in menu
    assert 'href="../index.html"' in menu


def test_une_page_markdown_devient_du_html():
    page = mod_site.convertir("docs/preparation_modele.md")
    assert page.startswith("<!doctype html>") and "<table>" in page
    # Plus aucun lien relatif vers un .md : ils pointent tous vers une page du site ou vers GitHub.
    assert not re.search(r'href="(?!https?:)[^"]*\.md[#"]', page)
