"""Construit rapports/report.md à partir du bilan de collecte (publié par CML).

    python -m io_d.mod_rapport
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pandas as pd

from utils import mod_config as config


def _image(nom: str) -> str:
    """Dans GitHub Actions, on pointe vers l'image publiée dans le dépôt, ce qui
    évite à CML de devoir téléverser les fichiers locaux ailleurs."""
    depot = os.getenv("GITHUB_REPOSITORY")
    if depot:
        return f"https://raw.githubusercontent.com/{depot}/main/docs/figures/{nom}"
    return f"../docs/figures/{nom}"


def _n(x) -> str:
    return f"{x:,}".replace(",", " ") if isinstance(x, int) else str(x)


def construire() -> str:
    """Rédige le rapport Markdown publié par CML : sources, chiffres clés, résultats Kafka."""
    bilan = json.loads((config.RAPPORTS / "bilan_collecte.json").read_text(encoding="utf-8"))
    cafc = bilan["cafc"]
    ou = "par GitHub Actions" if os.getenv("GITHUB_ACTIONS") else "en local"
    lignes = [
        "# Rapport de collecte : fraude et vol d'identité",
        f"_Généré le {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC {ou}._",
        "",
        "## Sources",
        "",
        "| Source | Type | Volume | Origine |",
        "|---|---|---|---|",
        f"| Centre antifraude du Canada | Fichier CSV | {_n(cafc['signalements'])} signalements "
        f"({cafc['periode'][0]} au {cafc['periode'][1]}) | {cafc.get('origine', '-')} |",
    ]
    if "statcan" in bilan:
        s = bilan["statcan"]
        lignes.append(f"| Statistique Canada | API | {s['valeurs']} valeurs ({s['annees'][0]} à {s['annees'][1]}) "
                      f"| {s.get('origine', '-')} |")
    if "fuites" in bilan:
        f = bilan["fuites"]
        lignes.append(f"| Catalogue des fuites | API | {f['fuites']} fuites, dont {f['touchant_identite']} "
                      f"exposant l'identité | {f.get('origine', '-')} |")
    if "scraping" in bilan:
        s = bilan["scraping"]
        lignes.append(f"| Site du Centre antifraude | Scraping | {s['fiches']} fiches, {s['nouvelles']} nouvelles "
                      f"| {s.get('origine', '-')} |")
    if bilan.get("sources_manquantes"):
        lignes += ["", f"**Sources manquantes : {', '.join(bilan['sources_manquantes'])}**"]

    lignes += [
        "", "## Chiffres clés", "",
        f"- Atteintes à l'identité : {_n(cafc['atteintes_identite'])} ({cafc['part_identite']:.1%} des signalements)",
        f"- Victimes : {_n(cafc['victimes'])}, tentatives : {_n(cafc['tentatives'])}",
        f"- Pertes déclarées : {cafc['pertes_totales'] / 1e9:.2f} milliard $",
        f"- Signalements au Québec : {_n(cafc['signalements_quebec'])}",
        "", f"![Signalements mensuels]({_image('01_signalements_mensuels.png')})",
    ]
    chemin = config.TRAITE / "signalements.parquet"
    if chemin.exists():
        df = pd.read_parquet(chemin, columns=["annee", "atteinte_identite"])
        t = df.groupby("annee")["atteinte_identite"].agg(["size", "sum", "mean"])
        lignes += ["", "## Par année", "",
                   "| Année | Signalements | Atteintes à l'identité | Part |", "|---|---|---|---|"]
        lignes += [f"| {a} | {_n(int(r['size']))} | {_n(int(r['sum']))} | {r['mean']:.1%} |"
                   for a, r in t.iterrows()]
    streaming = config.RAPPORTS / "bilan_streaming.json"
    if streaming.exists():
        b = json.loads(streaming.read_text(encoding="utf-8"))
        lignes += ["", "## Dernier passage Kafka", "",
                   f"- {b.get('signalements', 0)} signalements consommés, "
                   f"{b.get('alertes_identite', 0)} alertes identité, {b.get('rejetes', 0)} rejetés"]
    return "\n".join(lignes) + "\n"


def main(afficher: bool = True) -> None:
    """Écrit rapports/report.md et l'affiche au besoin."""
    texte = construire()
    (config.RAPPORTS / "report.md").write_text(texte, encoding="utf-8")
    if afficher:
        print(texte)


if __name__ == "__main__":
    main()
