"""Point d'entrée du projet : une seule commande lance toute la chaîne.

    [1/8] Collecte (fichier, API, scraping) et DataFrames
    [2/8] Graphiques
    [3/8] Requêtes SQL locales (SQLite)
    [4/8] Kafka : producer -> topics -> consumer          (si Kafka tourne dans Docker)
    [5/8] AWS S3 : buckets d'entrée et de sortie          (si les identifiants du lab sont présents)
    [6/8] AWS Glue : base, job ETL, crawler, workflow     (idem)
    [7/8] AWS Athena : requêtes, puis relecture du CSV    (idem)
    [8/8] Rapport CML et sortie.txt

Kafka et AWS ne sont pas toujours démarrés : mod_main.py le vérifie avant et saute
l'étape avec un avertissement, sans planter. La console suit la présentation
du TP Observatoire énergétique QC.

    python mod_main.py                   # toute la chaîne
    python mod_main.py --echantillon     # démo avec l'échantillon du dépôt (utilisé par la CI)
    python mod_main.py --sans-aws        # sans les étapes AWS
    python mod_main.py --sans-job-glue   # AWS sans relancer le job Glue ni le crawler (4 minutes de moins)
    python mod_main.py --detail          # journal technique de chaque module
"""

import argparse
import logging
import time
import warnings
from pathlib import Path

from io_d import mod_bd as sql_local  # noqa: E402
from io_d import mod_rapport as rapport_cml  # noqa: E402
from utils import mod_affichage as affichage  # noqa: E402
from utils import mod_config as config  # noqa: E402
from utils import mod_pipeline as pipeline  # noqa: E402
from utils import mod_services as services  # noqa: E402
from utils import mod_visualisation as visualisation  # noqa: E402
from utils.mod_affichage import console  # noqa: E402

FICHIER_SORTIE = config.RACINE / "sortie.txt"
TOTAL = 8


def configurer_journal(detail: bool) -> None:
    """Journal court par défaut; --detail rétablit le journal technique complet."""
    if detail:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
        return
    # Seuls les avertissements et les erreurs de notre code s'affichent.
    logging.basicConfig(level=logging.WARNING, format="  WARN %(message)s")
    for bavard in ("urllib3", "kafka", "botocore", "boto3"):
        logging.getLogger(bavard).setLevel(logging.CRITICAL)
    warnings.filterwarnings("ignore", category=DeprecationWarning)


def chemin(fichier: Path) -> str:
    """Chemin relatif à la racine du projet, avec des barres obliques."""
    return fichier.relative_to(config.RACINE).as_posix()


def ecrire_sortie(bilan: dict, duree: float) -> None:
    """Écrit sortie.txt, le résumé publié par la chaîne CI (comme dans projet_ci du cours)."""
    FICHIER_SORTIE.write_text(
        "Observatoire de la fraude et du vol d'identité\n"
        f"Exécution du {time.strftime('%Y-%m-%d à %H:%M')}, en {duree:.0f} secondes\n\n"
        f"{affichage.resume(bilan)}\n",
        encoding="utf-8")


def etape_kafka(args, bilan: dict, erreurs: list[str]) -> None:
    """Étape 4 : producer puis consumer, si un broker Kafka répond sur 127.0.0.1:9092."""
    console.print(affichage.etape(4, TOTAL, "Kafka : producer -> topics -> consumer"))
    if args.sans_kafka:
        console.print(affichage.avertissement("Kafka", "étape sautée (--sans-kafka)"))
        return
    if not services.kafka_disponible():
        console.print(affichage.avertissement("Kafka", "Kafka ne répond pas sur 127.0.0.1:9092 : "
                                                       "lancer « docker compose up -d kafka »"))
        return
    from streaming import consumer, producer
    try:
        consumer.ignorer_arriere()
        with console.status("[cyan]Le producer publie les signalements...[/cyan]"):
            publie = producer.executer(limite=args.messages_kafka, avec_fuite=not args.echantillon)
        console.print(affichage.ok("producer.py", f"[bold]{affichage.entier(publie['publies'])}[/bold] "
                                                  f"signalements", config.TOPIC_SIGNALEMENTS))
        with console.status("[cyan]Le consumer lit les topics...[/cyan]"):
            lu = consumer.executer(max_messages=publie["publies"], attente_max=30)
        console.print(affichage.ok("consumer.py", f"[bold]{affichage.entier(lu.get('signalements', 0))}[/bold] lus",
                                   f"{affichage.entier(lu.get('alertes_identite', 0))} alertes",
                                   config.TOPIC_ALERTES))
        bilan["kafka"] = {**lu, "publies": publie["publies"]}
        if lu.get("signalements", 0) + lu.get("rejetes", 0) < publie["publies"]:
            console.print(affichage.erreur("Kafka", "le consumer a lu moins de messages que le producer en a publié"))
            erreurs.append("kafka")
    except Exception as erreur:  # noqa: BLE001 : on montre l'erreur et on continue la chaîne
        console.print(affichage.erreur("Kafka", str(erreur)[:120]))
        erreurs.append("kafka")


def etapes_aws(args, bilan: dict, erreurs: list[str]) -> list:
    """Étapes 5, 6 et 7. Retourne les résultats Athena."""
    titres = {5: "AWS S3 : buckets d'entrée et de sortie", 6: "AWS Glue : job ETL, crawler et workflow",
              7: "AWS Athena : requêtes SQL et relecture du CSV"}
    arn, raison = None, "étape sautée (--sans-aws)"
    if not args.sans_aws:
        arn, raison = services.aws_identite()
        if arn:
            console.print(affichage.etape(5, TOTAL, titres[5]))
            console.print(affichage.ok("Compte AWS", arn.split("/")[0]))
    if not arn:
        for numero in (5, 6, 7):
            console.print(affichage.etape(numero, TOTAL, titres[numero]))
            console.print(affichage.avertissement("AWS", raison))
        return []

    aws = {}
    try:
        mod_s3 = services.module_aws("mod_s3")
        with console.status("[cyan]Envoi dans S3 (le CSV brut fait 75 Mo)...[/cyan]"):
            envoi = mod_s3.executer(sans_brut=args.echantillon)
        console.print(affichage.ok(config.S3_BUCKET_INPUT[:30], f"{envoi['bruts']} fichiers bruts",
                                   f"{envoi['tables']} tables", f"{envoi['flux']} lots Kafka"))
        console.print(affichage.ok(config.S3_BUCKET_OUTPUT[:30], "prêt pour les résultats Athena"))
    except Exception as erreur:  # noqa: BLE001
        console.print(affichage.erreur("S3", str(erreur)[:120]))
        erreurs.append("s3")
        bilan["aws"] = {"erreurs": ["s3"]}
        return []

    console.print(affichage.etape(6, TOTAL, titres[6]))
    try:
        mod_glue = services.module_aws("mod_glue")
        message = ("[cyan]Job Glue puis crawler en cours (3 à 6 minutes)...[/cyan]" if not args.sans_job_glue
                   else "[cyan]Mise à jour du catalogue Glue...[/cyan]")
        with console.status(message):
            tables = mod_glue.executer(lancer=not args.sans_job_glue)
        console.print(affichage.ok(config.GLUE_DATABASE, f"[bold]{len(tables)}[/bold] tables"))
        if args.sans_job_glue:
            console.print(affichage.avertissement(config.GLUE_JOB, "non relancé (--sans-job-glue)"))
        else:
            console.print(affichage.ok(config.GLUE_JOB, "terminé", "curated/signalements_glue/"))
            console.print(affichage.ok(config.GLUE_CRAWLER, "terminé", ", ".join(tables)[:60]))
        console.print(affichage.ok(config.GLUE_WORKFLOW, "job le lundi, puis crawler"))
        aws["tables_glue"] = len(tables)
    except Exception as erreur:  # noqa: BLE001
        console.print(affichage.erreur("Glue", str(erreur)[:120]))
        erreurs.append("glue")

    console.print(affichage.etape(7, TOTAL, titres[7]))
    resultats = []
    try:
        mod_athena = services.module_aws("mod_athena")
        with console.status("[cyan]Athena exécute les requêtes...[/cyan]"):
            resultats = mod_athena.executer_tout()
        for numero, (titre, resultat) in enumerate(resultats, start=1):
            libelle = f"Requête {numero}"
            if resultat is None:
                console.print(affichage.erreur(libelle, titre[:70]))
            else:
                console.print(affichage.ok(libelle, f"[bold]{len(resultat)}[/bold] ligne(s)",
                                           titre.split(". ", 1)[-1][:55]))
        aws["requetes_ok"] = sum(r is not None for _, r in resultats)
        if aws["requetes_ok"] < len(resultats):
            erreurs.append("athena")
    except Exception as erreur:  # noqa: BLE001
        console.print(affichage.erreur("Athena", str(erreur)[:120]))
        erreurs.append("athena")
    aws["erreurs"] = [e for e in erreurs if e in ("s3", "glue", "athena")]
    bilan["aws"] = aws
    return resultats


def afficher_donnees(bilan: dict, resultats_sql: dict, resultats_athena: list) -> None:
    """Tableaux de résultats de chaque source, après les huit étapes."""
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

    if bilan.get("kafka"):
        console.print(affichage.section("Kafka"))
        console.print(affichage.kafka(bilan["kafka"]))

    controle = [r for titre, r in resultats_athena if r is not None and titre.startswith("9.")]
    if controle:
        console.print(affichage.section("AWS"))
        console.print(affichage.controle_glue(controle[0]))


def main() -> None:
    """Lit les options et enchaîne les huit étapes."""
    p = argparse.ArgumentParser(description="Lance toute la chaîne du projet.")
    p.add_argument("--echantillon", action="store_true", help="démo avec l'échantillon du dépôt")
    p.add_argument("--hors-ligne", action="store_true", help="relit les copies brutes de donnees/raw")
    p.add_argument("--sans-kafka", action="store_true", help="saute l'étape Kafka")
    p.add_argument("--sans-aws", action="store_true", help="saute les étapes S3, Glue et Athena")
    p.add_argument("--sans-job-glue", action="store_true", help="ne relance pas le job Glue ni le crawler")
    p.add_argument("--messages-kafka", type=int, default=5000, help="signalements rejoués dans Kafka")
    p.add_argument("--detail", action="store_true", help="journal technique de chaque module")
    args = p.parse_args()
    configurer_journal(args.detail)
    debut = time.time()
    erreurs: list[str] = []

    console.print(affichage.bandeau())

    console.print(affichage.etape(1, TOTAL, "Collecte multi-sources (fichier, API, scraping)"))
    with console.status("[cyan]Collecte en cours (quelques minutes la première fois)...[/cyan]"):
        bilan = pipeline.executer(echantillon=args.echantillon, hors_ligne=args.hors_ligne)
    for ligne in affichage.lignes_collecte(bilan):
        console.print(ligne)

    console.print(affichage.etape(2, TOTAL, "Graphiques"))
    visualisation.main()
    for nom, (etiquette, source) in affichage.FIGURES.items():
        figure = config.FIGURES / f"{nom}.png"
        if not bilan.get(source):
            console.print(affichage.avertissement(etiquette, "non régénérée : source absente"))
        elif figure.exists():
            console.print(affichage.ok(etiquette, chemin(figure)))

    console.print(affichage.etape(3, TOTAL, "Requêtes SQL (SQLite local)"))
    resultats_sql = sql_local.main(afficher=False)
    for nom, resultat in resultats_sql.items():
        console.print(affichage.ok(affichage.REQUETES_COURTES.get(nom, nom), f"[bold]{len(resultat)}[/bold] ligne(s)"))

    etape_kafka(args, bilan, erreurs)
    resultats_athena = etapes_aws(args, bilan, erreurs)

    console.print(affichage.etape(8, TOTAL, "Rapport et fichiers produits"))
    rapport_cml.main(afficher=False, execution=bilan)
    duree = time.time() - debut
    ecrire_sortie(bilan, duree)
    fichiers = [("Rapport de la chaîne CI", config.RAPPORTS / "report.md", True),
                ("Résultats des requêtes SQL", config.RAPPORTS / "resultats_sql.md", True),
                ("Bilan de la collecte", config.RAPPORTS / "bilan_collecte.json", True),
                ("Bilan Kafka", config.RAPPORTS / "bilan_streaming.json", bool(bilan.get("kafka"))),
                ("Résultats Athena", config.RAPPORTS / "athena", bool(resultats_athena)),
                ("Résumé de l'exécution", FICHIER_SORTIE, True)]
    for etiquette, fichier, produit in fichiers:
        if produit and fichier.exists():  # seulement ce que cette exécution a vraiment produit
            console.print(affichage.ok(etiquette, chemin(fichier)))

    afficher_donnees(bilan, resultats_sql, resultats_athena)

    manquantes = bilan["sources_manquantes"]
    sources = sum(1 for cle in ("cafc", "statcan", "fuites", "scraping") if bilan.get(cle))
    services_ok = [nom for nom, cle in (("Kafka", "kafka"), ("AWS", "aws"))
                   if bilan.get(cle) and not bilan[cle].get("erreurs")]
    console.print(
        f"\n[bold green]Terminé[/bold green] en {duree:.0f} s — "
        f"Sources : [bold]{sources}[/bold] | "
        f"Services : [bold]{', '.join(services_ok) or 'aucun'}[/bold] | "
        f"Erreurs : [bold]{len(manquantes) + len(erreurs)}[/bold] | "
        f"Signalements : [bold]{affichage.entier(bilan['cafc']['signalements'])}[/bold]\n"
    )
    if manquantes or erreurs:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
