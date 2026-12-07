"""Point d'entrée du projet (comme le main.py du cahier CI/CD).

Enchaîne toutes les étapes et écrit un résumé dans sortie.txt :
1. collecte (fichier, API, scraping) et DataFrames;
2. graphiques;
3. requêtes SQL locales;
4. rapport CML (rapports/report.md).

    python main.py                 # collecte en ligne
    python main.py --echantillon   # démo avec l'échantillon du dépôt
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fraude import pipeline, rapport_cml, sql_local, visualisation  # noqa: E402


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--echantillon", action="store_true")
    p.add_argument("--hors-ligne", action="store_true")
    args = p.parse_args()

    bilan = pipeline.executer(echantillon=args.echantillon, hors_ligne=args.hors_ligne)
    visualisation.main()
    sql_local.main()
    rapport_cml.main()

    cafc = bilan["cafc"]
    with open("sortie.txt", "w", encoding="utf-8") as fout:
        fout.write(f"Signalements collectés : {cafc['signalements']}\n")
        fout.write(f"Atteintes à l'identité : {cafc['atteintes_identite']}\n")
        fout.write(f"Sources : {', '.join(k for k in bilan if k not in ('sources_manquantes',))}\n")
        fout.write(f"Sources manquantes : {', '.join(bilan['sources_manquantes']) or 'aucune'}\n")
    print(json.dumps(bilan, ensure_ascii=False, indent=2))
    if bilan["sources_manquantes"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
