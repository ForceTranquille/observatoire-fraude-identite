"""Construit rapports/report.md à partir des résultats (publié par CML).

    python -m fraude.rapport_cml
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from fraude import config


def _f(x, n=3):
    return f"{x:.{n}f}" if isinstance(x, (int, float)) else "-"


def _image(nom: str) -> str:
    """Dans GitHub Actions, on pointe vers l'image publiée dans le dépôt, ce qui
    évite à CML de devoir téléverser les fichiers locaux ailleurs."""
    depot = os.getenv("GITHUB_REPOSITORY")
    if depot:
        return f"https://raw.githubusercontent.com/{depot}/main/docs/figures/{nom}"
    return f"../docs/figures/{nom}"


def _tableau(resultats: list[dict]) -> str:
    lignes = ["| Modèle | Exactitude équilibrée | Précision | Rappel | F1 | AUC |",
              "|---|---|---|---|---|---|"]
    for r in resultats:
        lignes.append(f"| {r['modele']} | {_f(r['exactitude_equilibree'])} | {_f(r['precision'])} | "
                      f"{_f(r['rappel'])} | {_f(r['f1'])} | {_f(r.get('auc_roc'))} |")
    return "\n".join(lignes)


def construire() -> str:
    bilan = json.loads((config.RAPPORTS / "bilan_collecte.json").read_text(encoding="utf-8"))
    m = json.loads((config.RAPPORTS / "metriques.json").read_text(encoding="utf-8"))
    cafc = bilan["cafc"]
    st = m["serie_temporelle"]["modeles"]
    morceaux = [
        "# Rapport automatique : fraude et vol d'identité",
        f"_Généré le {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC par GitHub Actions._",
        "## Collecte",
        f"- Signalements CAFC : **{cafc['signalements']:,}** ({cafc['periode'][0]} au {cafc['periode'][1]})".replace(",", " "),
        f"- Atteintes à l'identité : **{cafc['atteintes_identite']:,}** ({cafc['part_identite']:.1%})".replace(",", " "),
        f"- Fuites de données vérifiées : {bilan.get('fuites', {}).get('fuites', '-')}",
        f"- Statistiques policières : {bilan.get('statcan', {}).get('valeurs', '-')} valeurs",
        f"- Pages scrapées : {bilan.get('scraping', {}).get('fiches', '-')} fiches, "
        f"{bilan.get('scraping', {}).get('nouvelles', '-')} nouvelles",
        "## Triage : atteinte à l'identité ?", _tableau(m["triage"]["resultats"]),
        f"![triage]({_image('04_triage_modeles.png')})",
        "## Perte d'argent chez les victimes", _tableau(m["perte"]["resultats"]),
        "## Prévision hebdomadaire (erreur absolue moyenne, en signalements)",
        "\n".join(f"- {nom} : MAE {v['mae']}, RMSE {v['rmse']}" for nom, v in st.items()),
        f"![prevision]({_image('08_prevision_hebdomadaire.png')})",
        f"## Regroupement : {m['regroupement']['k_retenu']} groupes de fraudes",
    ]
    return "\n\n".join(morceaux) + "\n"


def main() -> None:
    (config.RAPPORTS / "report.md").write_text(construire(), encoding="utf-8")
    print((config.RAPPORTS / "report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
