"""Tableau de bord de la collecte, publié sur GitHub Pages par la chaîne CML.

Après chaque exécution de mod_main.py, ce module relit ce que la chaîne a produit
(rapports/bilan_execution.json, eda.json, modele.json et la table des signalements) et écrit
une page HTML autonome dans site/index.html : aucun script externe, des graphiques en SVG
dessinés ici, un thème clair ou sombre selon l'appareil.

    python -m io_d.mod_tableau          # puis ouvrir site/index.html
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone

import pandas as pd

from utils import mod_config as config

SITE = config.RACINE / "site"
DEPOT = "https://github.com/ForceTranquille/observatoire-fraude-identite"

MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]

# Clé du bilan -> (nom affiché, type de collecte)
SOURCES = [
    ("cafc", "Centre antifraude du Canada", "Fichier CSV"),
    ("statcan", "Statistique Canada, 35-10-0177", "API"),
    ("fuites", "Catalogue des fuites de données", "API"),
    ("scraping", "Site du Centre antifraude", "Scraping"),
    ("population", "Population par province", "Fichier JSON"),
    ("postgres", "Transactions par carte", "Base PostgreSQL"),
    ("mongo", "Fuites en documents", "Base MongoDB"),
    ("kafka", "Signalements rejoués", "Flux Kafka"),
]
PROVENANCES = {"telechargement": "en direct", "api": "en direct", "site": "en direct", "fichier_local": "copie locale",
               "copie_brute": "copie locale", "instantane": "copie de secours", "echantillon": "échantillon",
               "fichier_json": "fichier du dépôt", "fichier_complet": "fichier complet", "mongodb": "base MongoDB"}
NOMS_MODELES = {"reference_classe_majoritaire": "Référence (classe majoritaire)",
                "regression_logistique": "Régression logistique", "gradient_boosting": "Gradient boosting"}


def entier(n) -> str:
    return f"{round(n):,}".replace(",", " ")


def decimal(x, chiffres: int = 1) -> str:
    return f"{x:,.{chiffres}f}".replace(",", " ").replace(".", ",")


def _lire_json(nom: str) -> dict | None:
    chemin = config.RAPPORTS / nom
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else None


def _volume(cle: str, b: dict) -> str:
    """Ce qu'une source a apporté, en quelques mots."""
    textes = {
        "cafc": lambda: f"{entier(b['signalements'])} signalements",
        "statcan": lambda: f"{entier(b['valeurs'])} valeurs",
        "fuites": lambda: f"{entier(b['fuites'])} fuites",
        "scraping": lambda: f"{b['fiches']} fiches, {b['nouvelles']} nouvelles",
        "population": lambda: f"{b['provinces']} provinces, au {b['periode']}",
        "postgres": lambda: f"{entier(b['transactions'])} transactions",
        "mongo": lambda: f"{entier(b['documents'])} documents",
        "kafka": lambda: f"{entier(b.get('signalements', 0))} messages lus",
    }
    try:
        return textes[cle]()
    except (KeyError, TypeError):
        return "reçue"


# --- Graphiques SVG --------------------------------------------------------------------------

def barres_mensuelles(par_mois: pd.DataFrame) -> str:
    """Signalements par mois, la part « identité » en couleur foncée. Survol : le détail du mois."""
    largeur, hauteur, marge = 920, 200, 2
    n = len(par_mois)
    maximum = max(int(par_mois["signalements"].max()), 1)
    pas = (largeur - 2) / n
    barres = []
    for i, r in enumerate(par_mois.itertuples(index=False)):
        h_total = (hauteur - marge) * r.signalements / maximum
        h_id = (hauteur - marge) * r.identite / maximum
        x = 1 + i * pas
        titre = (f"{MOIS[r.mois.month - 1]} {r.mois.year} : {entier(r.signalements)} signalements, "
                 f"dont {entier(r.identite)} atteintes à l'identité")
        barres.append(
            f'<g><title>{html.escape(titre)}</title>'
            f'<rect x="{x:.1f}" y="{hauteur - marge - h_total:.1f}" width="{pas - 2:.1f}" height="{h_total:.1f}" '
            f'class="b-autre"/>'
            f'<rect x="{x:.1f}" y="{hauteur - marge - h_id:.1f}" width="{pas - 2:.1f}" height="{h_id:.1f}" '
            f'class="b-identite"/></g>')
    debut, fin = par_mois["mois"].iloc[0], par_mois["mois"].iloc[-1]
    return (f'<svg viewBox="0 0 {largeur} {hauteur}" role="img" aria-label="Signalements reçus par mois" '
            f'preserveAspectRatio="none" class="graphe">{"".join(barres)}'
            f'<line x1="0" y1="{hauteur - marge}" x2="{largeur}" y2="{hauteur - marge}" class="axe"/></svg>'
            # Les dates sont hors du SVG : étiré à la largeur de l'écran, il déformerait le texte.
            f'<div class="bornes"><span>{MOIS[debut.month - 1]} {debut.year}</span>'
            f'<span>{MOIS[fin.month - 1]} {fin.year}</span></div>')


def barres_horizontales(lignes: list[tuple[str, float, str]], maximum: float | None = None, classe: str = "") -> str:
    """Liste de barres horizontales : (libellé, valeur, texte affiché à droite)."""
    maximum = maximum or max((v for _, v, _ in lignes), default=1) or 1
    rangees = []
    for libelle, valeur, texte in lignes:
        pct = max(0.0, min(100.0, 100 * valeur / maximum))
        rangees.append(f'<div class="rangee"><span class="lib">{html.escape(libelle)}</span>'
                       f'<span class="piste"><span class="remplie {classe}" style="width:{pct:.1f}%"></span></span>'
                       f'<span class="val">{html.escape(texte)}</span></div>')
    return "".join(rangees)


# --- Page ------------------------------------------------------------------------------------

def _par_mois() -> pd.DataFrame | None:
    chemin = config.TRAITE / "signalements.parquet"
    if not chemin.exists():
        return None
    s = pd.read_parquet(chemin, columns=["date_recue", "atteinte_identite"])
    s["mois"] = pd.to_datetime(s["date_recue"]).dt.to_period("M").dt.to_timestamp()
    return (s.groupby("mois").agg(signalements=("atteinte_identite", "size"), identite=("atteinte_identite", "sum"))
            .reset_index())


def construire() -> str:
    """Assemble la page HTML à partir des fichiers produits par la dernière exécution."""
    bilan = _lire_json("bilan_execution.json") or _lire_json("bilan_collecte.json") or {}
    eda, modele = _lire_json("eda.json"), _lire_json("modele.json")
    cafc = bilan.get("cafc", {})
    quand = bilan.get("execute_le") or datetime.now(timezone.utc).isoformat(timespec="minutes")
    date_lisible = quand[:16].replace("T", " à ")
    actives = sum(1 for cle, _, _ in SOURCES if bilan.get(cle))

    tuiles = [
        (entier(cafc.get("signalements", 0)), "signalements collectés"),
        (entier(cafc.get("atteintes_identite", 0)), "atteintes à l'identité"),
        (f"{decimal(100 * cafc.get('part_identite', 0))} %", "des signalements touchent l'identité"),
        (f"{actives} / {len(SOURCES)}", "sources reçues à cette exécution"),
    ]
    if bilan.get("modele"):
        tuiles.append((decimal(bilan["modele"]["auc_roc"], 3), "AUC du modèle sur le test"))
    html_tuiles = "".join(f'<div class="tuile"><strong>{v}</strong><span>{html.escape(t)}</span></div>'
                          for v, t in tuiles)

    sections = []
    par_mois = _par_mois()
    if par_mois is not None and len(par_mois) > 1:
        sections.append(
            '<section class="carte large"><h2>Signalements reçus par mois</h2>'
            f'{barres_mensuelles(par_mois)}'
            '<p class="legende"><i class="pastille identite"></i>atteintes à l\'identité '
            '<i class="pastille autre"></i>autres fraudes · survolez une colonne pour le détail</p></section>')

    lignes_sources = []
    for cle, nom, type_ in SOURCES:
        b = bilan.get(cle)
        if b:
            provenance = PROVENANCES.get(b.get("origine"), "en direct" if cle == "kafka" else "reçue")
            etat, detail = "ok", f"{_volume(cle, b)} · {provenance}"
        else:
            etat, detail = "absente", "non reçue à cette exécution"
        lignes_sources.append(f'<tr><td><span class="etat {etat}" aria-hidden="true"></span>{html.escape(nom)}</td>'
                              f'<td>{html.escape(type_)}</td><td>{html.escape(detail)}</td></tr>')
    sections.append('<section class="carte large"><h2>Par source</h2><table><thead><tr><th>Source</th>'
                    '<th>Collecte</th><th>Cette exécution</th></tr></thead><tbody>'
                    + "".join(lignes_sources) + "</tbody></table></section>")

    if eda:
        trous = [(m["colonne"], m["manquantes_pct"], f"{decimal(m['manquantes_pct'])} %")
                 for m in eda["manquantes"] if m["manquantes_pct"] > 0][:7]
        sections.append('<section class="carte"><h2>Valeurs manquantes avant le prétraitement</h2>'
                        f'{barres_horizontales(trous, 100, "alerte")}'
                        '<p class="note">Part des « Inconnu » ou des vides par colonne (EDA, T2). '
                        'Le prétraitement (T3) n\'en laisse aucune.</p></section>')
    jeu = bilan.get("jeu_tabulaire")
    if jeu:
        sections.append(
            '<section class="carte"><h2>Jeu tabulaire X1 … XN, y</h2>'
            + barres_horizontales([("Entraînement (80 %)", jeu["entrainement"], entier(jeu["entrainement"])),
                                   ("Test (20 %)", jeu["test"], entier(jeu["test"]))], jeu["lignes"])
            + f'<p class="note">{jeu["variables_x"]} variables X et la cible y (atteinte à l\'identité : '
            f'{decimal(jeu["cible_1_pct"])} %). Livré en CSV et en JSON par le fournisseur de données.</p></section>')
    if modele:
        lignes = [(NOMS_MODELES.get(nom, nom), m["auc_roc"], decimal(m["auc_roc"], 3))
                  for nom, m in modele["resultats"].items()]
        sections.append('<section class="carte"><h2>Modèle f : AUC sur les 20 % de test</h2>'
                        f'{barres_horizontales(lignes, 1)}'
                        '<p class="note">0,5 = hasard, 1 = parfait. La perte est écartée du modèle (biais de '
                        'saisie). Détails dans <code>rapports/modele.md</code>.</p></section>')
    services = []
    for nom, cle in (("Kafka", "kafka"), ("PostgreSQL", "postgres"), ("MongoDB", "mongo"), ("AWS", "aws")):
        b = bilan.get(cle)
        ok = bool(b) and not (isinstance(b, dict) and b.get("erreurs"))
        services.append((nom, 1 if ok else 0, "a tourné" if ok else "non lancé"))
    sections.append('<section class="carte"><h2>Services de la chaîne</h2>'
                    + "".join(f'<div class="rangee"><span class="lib">{n}</span><span class="val">'
                              f'<span class="etat {"ok" if v else "absente"}"></span>{t}</span></div>'
                              for n, v, t in services)
                    + '<p class="note">Kafka, PostgreSQL et MongoDB tournent dans Docker sur GitHub Actions. '
                    'AWS dépend des identifiants du lab.</p></section>')

    from io_d import mod_site

    return GABARIT.format(date=html.escape(date_lisible), tuiles=html_tuiles, sections="".join(sections),
                          depot=DEPOT, periode=html.escape(" au ".join(cafc.get("periode", ["", ""]))),
                          menu=mod_site.menu("index.html"),
                          styles_menu=mod_site.STYLES)


def main() -> None:
    """Écrit site/index.html."""
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(construire(), encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Tableau de bord : {SITE / 'index.html'}")


GABARIT = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tableau de bord de la collecte</title>
<meta name="description" content="État de la collecte, des sources et du jeu tabulaire de l'observatoire.">
<style>
{styles_menu}
:root {{ --fond:#f6f7f9; --carte:#ffffff; --texte:#1c2330; --doux:#5f6b7a; --ligne:#e3e7ed;
  --accent:#1f6f5c; --accent-clair:#9cc9bb; --alerte:#c98a1c; --piste:#edf0f3; --ok:#2e8b57; --absent:#b8c0ca; }}
@media (prefers-color-scheme: dark) {{ :root {{ --fond:#11151b; --carte:#1a2029; --texte:#e7ebf0; --doux:#9aa5b3;
  --ligne:#2a323d; --accent:#4fb393; --accent-clair:#2c5e51; --alerte:#e0a845; --piste:#262d37; --ok:#4fb393;
  --absent:#55606d; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--fond); color:var(--texte);
  font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }}
main {{ max-width:980px; margin:0 auto; padding:32px 16px 48px; }}
h1 {{ font-size:1.6rem; margin:0 0 4px; }}
h2 {{ font-size:1rem; margin:0 0 14px; }}
.sous {{ color:var(--doux); margin:0 0 22px; font-size:.9rem; }}
.tuiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:16px; }}
.tuile, .carte {{ background:var(--carte); border:1px solid var(--ligne); border-radius:10px; }}
.tuile {{ padding:14px 16px; }}
.tuile strong {{ display:block; font-size:1.6rem; font-variant-numeric:tabular-nums; }}
.tuile span {{ color:var(--doux); font-size:.85rem; }}
.grille {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:16px; }}
.carte {{ padding:18px 20px; min-width:0; }}
.large {{ grid-column:1/-1; }}
.graphe {{ width:100%; height:200px; display:block; }}
.bornes {{ display:flex; justify-content:space-between; color:var(--doux); font-size:.78rem; margin-top:4px; }}
.b-autre {{ fill:var(--accent-clair); }} .b-identite {{ fill:var(--accent); }}
g:hover rect {{ opacity:.75; }}
.axe {{ stroke:var(--ligne); }}
.legende, .note {{ color:var(--doux); font-size:.82rem; margin:10px 0 0; }}
.pastille {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin:0 5px 0 10px; }}
.pastille.identite {{ background:var(--accent); margin-left:0; }} .pastille.autre {{ background:var(--accent-clair); }}
.rangee {{ display:grid; grid-template-columns:1fr auto; align-items:center; column-gap:10px; row-gap:4px;
  margin:9px 0; font-size:.88rem; }}
.lib {{ overflow-wrap:anywhere; }}
.piste {{ grid-column:1/-1; grid-row:2; height:10px; background:var(--piste); border-radius:5px; overflow:hidden; }}
.remplie {{ display:block; height:100%; background:var(--accent); border-radius:6px; }}
.remplie.alerte {{ background:var(--alerte); }}
.val {{ font-variant-numeric:tabular-nums; color:var(--doux); min-width:56px; text-align:right; }}
table {{ width:100%; border-collapse:collapse; font-size:.88rem; }}
th, td {{ text-align:left; padding:8px 6px; border-bottom:1px solid var(--ligne); vertical-align:top; }}
th {{ color:var(--doux); font-weight:600; }}
.etat {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:8px; background:var(--absent); }}
.etat.ok {{ background:var(--ok); }}

code {{ font-size:.85em; }}
footer {{ color:var(--doux); font-size:.8rem; margin-top:28px; }}
a {{ color:var(--accent); }}
@media (max-width:600px) {{ .table-defile {{ overflow-x:auto; }} th:nth-child(2), td:nth-child(2) {{ display:none; }} }}
</style>
</head>
<body>
{menu}
<main>
<h1>Tableau de bord de la collecte</h1>
<p class="sous">Observatoire de la fraude et du vol d'identité · mis à jour le {date} (UTC) par GitHub Actions ·
signalements du {periode}</p>
<div class="tuiles">{tuiles}</div>
<div class="grille">{sections}</div>
<footer>Données publiques : Centre antifraude du Canada, Statistique Canada, Have I Been Pwned, transactions
anonymisées de l'ULB (ODbL). Aucune donnée personnelle. Projet 420-C71-BB, Collège de Bois-de-Boulogne ·
<a href="{depot}">code source</a> · <a href="projet.html">documentation complète</a></footer>
</main>
</body>
</html>
"""


if __name__ == "__main__":
    main()
