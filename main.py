"""Point d'entrée du projet (comme le main.py du cahier CI/CD).

Enchaîne toutes les étapes et écrit un résumé dans sortie.txt :
1. collecte (fichier, API, scraping) et DataFrames;
2. graphiques;
3. requêtes SQL locales;
4. rapport CML (rapports/report.md).

La console suit la présentation du TP Observatoire énergétique QC : bandeau,
étapes [1/4] à [4/4] avec OK ou ERR, puis les données de chaque source en tableaux.

    python main.py                 # collecte en ligne
    python main.py --echantillon   # démo avec l'échantillon du dépôt
    python main.py --detail        # affiche aussi le journal technique de chaque module
"""

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fraude import affichage, config, pipeline, rapport_cml, sql_local, visualisation  # noqa: E402
from fraude.affichage import console  # noqa: E402

FICHIER_SORTIE = config.RACINE / "sortie.txt"


def configurer_journal(detail: bool) -> None:
    if detail:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    else:
        # Seuls les avertissements et les erreurs s'affichent.
        logging.basicConfig(level=logging.WARNING, format="  WARN %(message)s")
        # Les nouvelles tentatives de connexion de urllib3 sont du bruit : le module
        # qui appelle l'API dit lui-même s'il a dû passer à la copie de secours.
        logging.getLogger("urllib3").setLevel(logging.ERROR)


def ecrire_sortie(bilan: dict, duree: float) -> None:
    FICHIER_SORTIE.write_text(
        "Observatoire de la fraude et du vol d'identité\n"
        f"Exécution du {time.strftime('%Y-%m-%d à %H:%M')}, en {duree:.0f} secondes\n\n"
        f"{affichage.resume(bilan)}\n",
        encoding="utf-8")


def chemin(fichier: Path) -> str:
    return fichier.relative_to(config.RACINE).as_posix()


def afficher_donnees(bilan: dict, resultats_sql: dict) -> None:
    console.print(affichage.section("Signalements au Centre antifraude du Canada"))
    console.print(affichage.chiffres_cles(bilan["cafc"]))
    for nom, resultat in resultats_sql.items():
        console.print(affichage.requete(nom, resultat))

    police = affichage.lire_table("police_identite") if bilan.get("statcan") else None
    if police is not None:
        console.print(affichage.section("Affaires déclarées par la police (Statistique Canada)"))
        for table in affichage.statistique_canada(police):
            console.print(table)

    fuites = affichage.lire_table("fuites") if bilan.get("fuites") else None
    if fuites is not None:
        console.print(affichage.section("Fuites de données"))
        for table in affichage.fuites_de_donnees(fuites, bilan["fuites"]):
            console.print(table)

    if bilan.get("scraping"):
        fiches, nouvelles = affichage.lire_table("fiches_fraudes"), affichage.lire_table("nouvelles_cafc")
        if fiches is not None and nouvelles is not None:
            console.print(affichage.section("Site du Centre antifraude"))
            for table in affichage.site_centre_antifraude(fiches, nouvelles):
                console.print(table)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--echantillon", action="store_true", help="démo avec l'échantillon du dépôt")
    p.add_argument("--hors-ligne", action="store_true", help="relit les copies brutes de data/brut")
    p.add_argument("--detail", action="store_true", help="journal technique de chaque module")
    args = p.parse_args()
    configurer_journal(args.detail)
    debut = time.time()

    console.print(affichage.bandeau())

    # --- Étape 1 : collecte ---
    console.print(affichage.etape(1, 4, "Collecte multi-sources (fichier, API, scraping)"))
    bilan = pipeline.executer(echantillon=args.echantillon, hors_ligne=args.hors_ligne)
    for ligne in affichage.lignes_collecte(bilan):
        console.print(ligne)

    # --- Étape 2 : graphiques ---
    console.print(affichage.etape(2, 4, "Graphiques"))
    visualisation.main()
    for nom, (etiquette, source) in affichage.FIGURES.items():
        figure = config.FIGURES / f"{nom}.png"
        if not bilan.get(source):
            console.print(affichage.avertissement(etiquette, "non régénérée : source absente"))
        elif figure.exists():
            console.print(affichage.ok(etiquette, chemin(figure)))

    # --- Étape 3 : SQL ---
    console.print(affichage.etape(3, 4, "Requêtes SQL (SQLite local)"))
    resultats_sql = sql_local.main(afficher=False)
    for nom, resultat in resultats_sql.items():
        console.print(affichage.ok(affichage.REQUETES_COURTES.get(nom, nom), f"[bold]{len(resultat)}[/bold] ligne(s)"))

    # --- Étape 4 : rapport et fichiers ---
    console.print(affichage.etape(4, 4, "Rapport et fichiers produits"))
    rapport_cml.main(afficher=False)
    duree = time.time() - debut
    ecrire_sortie(bilan, duree)
    for etiquette, fichier in [("Rapport de la chaîne CI", config.RAPPORTS / "report.md"),
                               ("Résultats des requêtes SQL", config.RAPPORTS / "resultats_sql.md"),
                               ("Bilan de la collecte", config.RAPPORTS / "bilan_collecte.json"),
                               ("Résumé de l'exécution", FICHIER_SORTIE)]:
        console.print(affichage.ok(etiquette, chemin(fichier)))

    afficher_donnees(bilan, resultats_sql)

    manquantes = bilan["sources_manquantes"]
    sources = sum(1 for cle in ("cafc", "statcan", "fuites", "scraping") if bilan.get(cle))
    console.print(
        f"\n[bold green]Terminé[/bold green] en {duree:.0f} s — "
        f"Sources collectées : [bold]{sources}[/bold] | "
        f"Erreurs : [bold]{len(manquantes)}[/bold] | "
        f"Signalements : [bold]{affichage.entier(bilan['cafc']['signalements'])}[/bold]\n"
    )
    if manquantes:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
