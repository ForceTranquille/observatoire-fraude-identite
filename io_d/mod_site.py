"""Site GitHub Pages du projet : le tableau de bord, plus toute la documentation et les rapports.

Chaque fichier Markdown du dépôt (README, rapport, dossier de conception, documentation,
rapports de la dernière exécution) devient une page HTML avec le même menu en haut. Les
images et la présentation sont copiées à côté. Les liens entre fichiers .md deviennent des
liens entre pages; un lien vers du code pointe vers le fichier sur GitHub.

    python -m io_d.mod_site        # écrit tout dans site/, tableau de bord compris
"""

from __future__ import annotations

import html
import os
import re
import shutil
from pathlib import Path, PurePosixPath

from utils import mod_config as config

SITE = config.RACINE / "site"
DEPOT = "https://github.com/ForceTranquille/observatoire-fraude-identite"

# Source Markdown -> (page produite, titre, libellé du menu ou None)
PAGES = {
    "README.md": ("projet.html", "Le projet", "Projet"),
    "docs/rapport.md": ("docs/rapport.html", "Rapport d'analyse", "Rapport"),
    "rapports/report.md": ("rapports/report.html", "Rapport de la dernière collecte", "Dernière collecte"),
    "docs/dossier_conception.md": ("docs/dossier_conception.html", "Dossier de conception", "Conception"),
    "docs/sources_bases_donnees.md": ("docs/sources_bases_donnees.html", "Sources JSON, PostgreSQL et MongoDB",
                                      "Sources"),
    "docs/preparation_modele.md": ("docs/preparation_modele.html", "Des sources au modèle prédictif", "Modèle"),
    "rapports/eda.md": ("rapports/eda.html", "Analyse exploratoire (EDA)", None),
    "rapports/modele.md": ("rapports/modele.html", "Résultats du modèle", None),
    "docs/orchestration_airflow.md": ("docs/orchestration_airflow.html", "Orchestration avec Airflow", "Airflow"),
    "docs/travail_airflow.md": ("docs/travail_airflow.html", "Comparaison des outils d'orchestration", None),
    "docs/uml/README.md": ("docs/uml/index.html", "Diagrammes UML 2", "UML"),
    "docs/travailler_en_local.md": ("docs/travailler_en_local.html", "Travailler en local", None),
    "CHANGELOG.md": ("journal.html", "Journal des versions", "Versions"),
}
FICHIERS_COPIES = ["docs/figures", "docs/diagrammes", "docs/uml", "docs/presentation.pptx"]
EXTENSIONS_COPIEES = {".png", ".jpg", ".svg", ".pptx"}


def menu(page: str) -> str:
    """Le menu commun, avec des liens relatifs à la page courante."""
    profondeur = page.count("/")
    racine = "../" * profondeur
    liens = [("index.html", "Tableau de bord")] + [(sortie, libelle) for sortie, _t, libelle in PAGES.values()
                                                    if libelle]
    courant = ' aria-current="page"'
    items = "".join(f'<a href="{racine}{cible}"{courant if cible == page else ""}>{html.escape(libelle)}</a>'
                    for cible, libelle in liens)
    return (f'<nav class="menu" aria-label="Pages du projet">{items}'
            f'<a href="{racine}docs/presentation.pptx">Présentation</a>'
            f'<a href="{DEPOT}">Code</a></nav>')


def _lien(href: str, source: PurePosixPath, page: str) -> str:
    """Réécrit un lien du Markdown : .md -> page du site, fichier de code -> GitHub."""
    if re.match(r"^[a-z]+:|^#|^mailto:", href):
        return href
    chemin, _, ancre = href.partition("#")
    cible = PurePosixPath(os.path.normpath(str(source.parent / chemin))).as_posix()
    ancre = f"#{ancre}" if ancre else ""
    if cible in PAGES:
        return os.path.relpath(PAGES[cible][0], start=str(PurePosixPath(page).parent)).replace(os.sep, "/") + ancre
    if Path(cible).suffix.lower() in EXTENSIONS_COPIEES and any(cible.startswith(c) for c in FICHIERS_COPIES):
        return href   # copié à la même place relative
    genre = "tree" if (config.RACINE / cible).is_dir() else "blob"
    return f"{DEPOT}/{genre}/main/{cible}{ancre}"


def convertir(source: str) -> str | None:
    """Une page HTML à partir d'un fichier Markdown du dépôt (None si le fichier n'existe pas)."""
    import markdown

    chemin = config.RACINE / source
    if not chemin.exists():
        return None
    page, titre, _libelle = PAGES[source]
    from markdown.extensions.toc import slugify_unicode

    # Ancres comme sur GitHub (accents gardés) : les liens #section du README fonctionnent tels quels.
    corps = markdown.markdown(chemin.read_text(encoding="utf-8"), extensions=["tables", "fenced_code", "toc"],
                              extension_configs={"toc": {"slugify": slugify_unicode}})
    corps = re.sub(r'<pre><code class="language-mermaid">(.*?)</code></pre>',
                   lambda m: f'<pre class="mermaid">{m.group(1)}</pre>', corps, flags=re.S)
    corps = re.sub(r'(href|src)="([^"]+)"',
                   lambda m: f'{m.group(1)}="{_lien(html.unescape(m.group(2)), PurePosixPath(source), page)}"',
                   corps)
    mermaid = ('<script type="module">import mermaid from '
               '"https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs";'
               'mermaid.initialize({startOnLoad:true,theme:matchMedia("(prefers-color-scheme: dark)").matches'
               '?"dark":"default"});</script>') if 'class="mermaid"' in corps else ""
    return GABARIT.format(titre=html.escape(titre), menu=menu(page), corps=corps, styles=STYLES, mermaid=mermaid,
                          source=f"{DEPOT}/blob/main/{source}")


def publier() -> list[str]:
    """Écrit le tableau de bord et toutes les pages dans site/. Retourne les pages écrites."""
    from io_d import mod_tableau

    SITE.mkdir(exist_ok=True)
    mod_tableau.main()
    ecrites = ["index.html"]
    for source, (page, _titre, _libelle) in PAGES.items():
        contenu = convertir(source)
        if contenu is None:
            continue
        sortie = SITE / page
        sortie.parent.mkdir(parents=True, exist_ok=True)
        sortie.write_text(contenu, encoding="utf-8")
        ecrites.append(page)
    for element in FICHIERS_COPIES:
        origine, destination = config.RACINE / element, SITE / element
        if origine.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
            for f in origine.iterdir():
                if f.suffix.lower() in EXTENSIONS_COPIEES:
                    shutil.copy2(f, destination / f.name)
        elif origine.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origine, destination)
    return ecrites


STYLES = """
:root { --fond:#f6f7f9; --carte:#ffffff; --texte:#1c2330; --doux:#5f6b7a; --ligne:#e3e7ed; --accent:#1f6f5c;
  --code:#eef1f4; }
@media (prefers-color-scheme: dark) { :root { --fond:#11151b; --carte:#1a2029; --texte:#e7ebf0; --doux:#9aa5b3;
  --ligne:#2a323d; --accent:#4fb393; --code:#232a34; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--fond); color:var(--texte);
  font:15px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
.menu { position:sticky; top:0; z-index:5; display:flex; gap:4px; overflow-x:auto; padding:10px 16px;
  background:var(--carte); border-bottom:1px solid var(--ligne); }
.menu a { white-space:nowrap; color:var(--doux); text-decoration:none; padding:5px 10px; border-radius:6px;
  font-size:.88rem; }
.menu a:hover { background:var(--fond); color:var(--texte); }
.menu a[aria-current="page"] { background:var(--accent); color:#fff; }
a { color:var(--accent); }
"""

GABARIT = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titre} · Observatoire de la fraude</title>
<style>{styles}
article {{ max-width:900px; margin:0 auto; padding:28px 16px 48px; }}
article img {{ max-width:100%; height:auto; border-radius:6px; }}
h1 {{ font-size:1.7rem; line-height:1.25; }} h2 {{ margin-top:2em; }}
table {{ display:block; overflow-x:auto; border-collapse:collapse; margin:1em 0; font-size:.9rem; }}
th, td {{ border:1px solid var(--ligne); padding:6px 10px; text-align:left; vertical-align:top; }}
th {{ background:var(--carte); }}
code {{ background:var(--code); padding:1px 5px; border-radius:4px; font-size:.88em; }}
pre {{ background:var(--code); padding:12px 14px; border-radius:8px; overflow-x:auto; }}
pre code {{ background:none; padding:0; }}
pre.mermaid {{ background:var(--carte); text-align:center; }}
blockquote {{ margin:1em 0; padding:8px 16px; border-left:4px solid var(--accent); background:var(--carte); }}
details {{ background:var(--carte); border:1px solid var(--ligne); border-radius:8px; padding:8px 14px; }}
.source {{ color:var(--doux); font-size:.82rem; margin-top:36px; }}
</style>
</head>
<body>
{menu}
<article>
{corps}
<p class="source">Page générée à partir de <a href="{source}">ce fichier du dépôt</a>.</p>
</article>
{mermaid}
</body>
</html>
"""


if __name__ == "__main__":
    for nom in publier():
        print(nom)
