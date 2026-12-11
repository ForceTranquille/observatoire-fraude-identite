"""Construit rapports/report.md, le rapport publié par CML.

C'est ce qu'on lit dans le commentaire sur le commit, dans le résumé de
l'exécution GitHub Actions et dans le courriel de notification. Il est donc
pensé pour être lu vite, sur un téléphone comme sur un écran :

1. un verdict d'une ligne (tout va bien, ou ce qui manque);
2. les chiffres clés, en gros;
3. ce qu'il faut retenir, en trois phrases;
4. l'évolution par année, avec une barre pour voir la tendance sans graphique;
5. l'état de chaque étape de la chaîne;
6. le détail des sources et des fichiers, replié par défaut.

    python -m io_d.mod_rapport
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pandas as pd

from utils import mod_config as config
from utils.mod_affichage import dollars, entier, pourcentage

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
PROVENANCE = {
    "telechargement": "Téléchargé en direct",
    "api": "API interrogée en direct",
    "site": "Site lu en direct",
    "fichier_local": "Copie locale",
    "copie_brute": "Copie locale",
    "instantane": "Copie de secours (API injoignable)",
    "echantillon": "Échantillon de démonstration",
    "fichier_json": "Fichier JSON du dépôt",
    "fichier_complet": "Fichier complet chargé dans la base",
}
NOMS_SOURCES = {"cafc": "Centre antifraude", "statcan": "Statistique Canada",
                "fuites": "catalogue des fuites", "scraping": "site du Centre antifraude",
                "population": "population par province", "postgres": "base PostgreSQL",
                "mongo": "base MongoDB"}
LARGEUR_BARRE = 12


def _image(nom: str) -> str:
    """Dans GitHub Actions, on pointe vers l'image publiée dans le dépôt, ce qui
    évite à CML de devoir téléverser les fichiers locaux ailleurs."""
    depot = os.getenv("GITHUB_REPOSITORY")
    if depot:
        return f"https://raw.githubusercontent.com/{depot}/main/docs/figures/{nom}"
    return f"../docs/figures/{nom}"


def date_en_francais(moment: datetime) -> str:
    """2026-12-08 04:48 -> « 8 décembre 2026 à 4 h 48 UTC »."""
    return f"{moment.day} {MOIS[moment.month - 1]} {moment.year} à {moment.hour} h {moment:%M} UTC"


def barre(valeur: float, maximum: float) -> str:
    """Petite barre horizontale en caractères, lisible dans un courriel comme sur GitHub."""
    if not maximum:
        return ""
    pleins = round(LARGEUR_BARRE * valeur / maximum)
    return "█" * pleins + "░" * (LARGEUR_BARRE - pleins)


def pluriel(nombre: int, mot: str) -> str:
    """pluriel(0, "message rejeté") -> « 0 message rejeté »; pluriel(3, ...) -> « 3 messages rejetés »."""
    if nombre < 2:
        return f"{entier(nombre)} {mot}"
    return f"{entier(nombre)} " + " ".join(m + "s" for m in mot.split())


def _verdict(bilan: dict) -> list[str]:
    manquantes = bilan.get("sources_manquantes") or []
    recues = [cle for cle in NOMS_SOURCES if bilan.get(cle)]
    secours = [cle for cle in recues if bilan[cle].get("origine") in ("instantane", "copie_brute", "fichier_local")]
    nuance = f", dont {pluriel(len(secours), 'copie locale')} ({', '.join(NOMS_SOURCES[c] for c in secours)})" \
        if secours else ""
    if manquantes:
        return [f"> ⚠️ **Collecte incomplète** : {pluriel(len(recues), 'source reçue')} sur {len(NOMS_SOURCES)}, "
                f"il manque {', '.join(NOMS_SOURCES.get(m, m) for m in manquantes)}. "
                "Les chiffres ci-dessous portent sur ce qui a été reçu."]
    total = len(NOMS_SOURCES)
    if len(recues) < total:
        return [f"> ✅ **Collecte terminée** : {pluriel(len(recues), 'source')} sur {total}{nuance}."]
    return [f"> ✅ **Collecte complète** : {total} sources sur {total}{nuance}."]


def _annee_partielle(fin) -> bool:
    return hasattr(fin, "month") and (fin.month, fin.day) != (12, 31)


def _par_annee() -> pd.DataFrame | None:
    chemin = config.TRAITE / "signalements.parquet"
    if not chemin.exists():
        return None
    df = pd.read_parquet(chemin, columns=["annee", "atteinte_identite", "date_recue"])
    table = df.groupby("annee").agg(signalements=("atteinte_identite", "size"),
                                    identite=("atteinte_identite", "sum"),
                                    part=("atteinte_identite", "mean"),
                                    dernier=("date_recue", "max"))
    return table


def _a_retenir(cafc: dict, annees: pd.DataFrame | None, kafka: dict | None) -> list[str]:
    points = []
    if annees is not None and len(annees) >= 2:
        premiere, derniere = annees.index[0], annees.index[-1]
        fin = annees.loc[derniere, "dernier"]
        partiel = f" (jusqu'au {fin:%d}/{fin:%m})" if _annee_partielle(fin) else ""
        debut_part = pourcentage(annees.loc[premiere, "part"] * 100)
        fin_part = pourcentage(annees.loc[derniere, "part"] * 100)
        points.append(f"La part des atteintes à l'identité passe de **{debut_part}** en {premiere} "
                      f"à **{fin_part}** en {derniere}{partiel}.")
    part_qc = cafc["signalements_quebec"] / cafc["signalements"] * 100 if cafc["signalements"] else 0
    points.append(f"Le Québec compte **{entier(cafc['signalements_quebec'])}** signalements, "
                  f"soit {pourcentage(part_qc)} de l'ensemble des signalements.")
    points.append(f"**{pourcentage(cafc['part_victimes_avec_perte'] * 100)}** des victimes ont perdu de l'argent; "
                  f"les pertes déclarées atteignent {dollars(cafc['pertes_totales'])}.")
    if kafka:
        points.append(f"Dans Kafka, {entier(kafka.get('signalements', 0))} signalements ont été rejoués : "
                      f"{pluriel(kafka.get('alertes_identite', 0), 'alerte')} d'identité, "
                      f"{pluriel(kafka.get('rejetes', 0), 'message rejeté')}.")
    return [f"- {p}" for p in points]


def _etat_chaine(bilan: dict, kafka: dict | None) -> list[str]:
    manquantes = bilan.get("sources_manquantes") or []
    sources = sum(1 for cle in NOMS_SOURCES if bilan.get(cle))
    lignes = ["| Étape | État | Détail |", "|---|:---:|---|"]
    manque = ", il manque " + ", ".join(NOMS_SOURCES.get(m, m) for m in manquantes) if manquantes else ""
    lignes.append(f"| Collecte (fichiers CSV et JSON, API, scraping) | {'⚠️' if manquantes else '✅'} | "
                  f"{pluriel(sources, 'source')}{manque} |")
    lignes.append("| Nettoyage et DataFrames | ✅ | Tables Parquet dans `donnees/processed/` |")
    lignes.append("| SQL local et graphiques | ✅ | `rapports/resultats_sql.md`, `docs/figures/` |")
    postgres, mongo = bilan.get("postgres"), bilan.get("mongo")
    lignes.append(f"| PostgreSQL (transactions par carte) | {'✅' if postgres else '➖'} | "
                  + (f"{entier(postgres['transactions'])} transactions, {entier(postgres['fraudes'])} fraudes "
                     f"({PROVENANCE.get(postgres.get('origine'), '-').lower()}) |" if postgres
                     else "Non lancé pendant cette exécution |"))
    lignes.append(f"| MongoDB (fuites en documents) | {'✅' if mongo else '➖'} | "
                  + (f"{entier(mongo['documents'])} documents, {mongo['types_distincts']} types de données |"
                     if mongo else "Non lancé pendant cette exécution |"))
    jeu, modele = bilan.get("jeu_tabulaire"), bilan.get("modele")
    lignes.append(f"| EDA, prétraitement, jeu X1..XN et y (80/20) | {'✅' if jeu else '➖'} | "
                  + (f"{entier(jeu['lignes'])} lignes, {jeu['variables_x']} variables, "
                     f"{entier(jeu['entrainement'])} / {entier(jeu['test'])} · `donnees/fournisseur/` |" if jeu
                     else "Non lancé pendant cette exécution |"))
    if modele:
        lignes.append(f"| Modèle f (T4) | ✅ | {modele['meilleur'].replace('_', ' ')} : AUC {modele['auc_roc']}, "
                      f"F1 {modele['f1']} sur les 20 % de test · `rapports/modele.md` |")
    if kafka:
        rejets = kafka.get("rejetes", 0)
        lignes.append(f"| Kafka | {'⚠️' if rejets else '✅'} | {entier(kafka.get('signalements', 0))} messages lus, "
                      f"{pluriel(rejets, 'rejeté')}, {pluriel(kafka.get('alertes_identite', 0), 'alerte')} |")
    else:
        lignes.append("| Kafka | ➖ | Non lancé pendant cette exécution |")
    aws = bilan.get("aws")
    if aws is not None:
        erreurs = aws.get("erreurs") or []
        detail = (f"{aws.get('tables_glue', 0)} tables Glue, {aws.get('requetes_ok', 0)} requêtes Athena réussies"
                  + (f"; erreur : {', '.join(erreurs)}" if erreurs else ""))
        lignes.append(f"| AWS (S3, Glue, Athena) | {'⚠️' if erreurs else '✅'} | {detail} |")
    else:
        lignes.append("| AWS (S3, Glue, Athena) | ➖ | Non lancé pendant cette exécution (lab du cours) |")
    return lignes


def _sources(bilan: dict) -> list[str]:
    lignes = ["| Source | Collecte | Volume | Période | Provenance |", "|---|---|---:|---|---|"]
    cafc = bilan["cafc"]
    lignes.append(f"| Centre antifraude du Canada | Fichier CSV | {entier(cafc['signalements'])} signalements | "
                  f"{cafc['periode'][0]} au {cafc['periode'][1]} | {PROVENANCE.get(cafc.get('origine'), '-')} |")
    if bilan.get("statcan"):
        s = bilan["statcan"]
        lignes.append(f"| Statistique Canada (35-10-0177) | API | {entier(s['valeurs'])} valeurs | "
                      f"{s['annees'][0]} à {s['annees'][1]} | {PROVENANCE.get(s.get('origine'), '-')} |")
    if bilan.get("fuites"):
        f = bilan["fuites"]
        lignes.append(f"| Catalogue des fuites (Have I Been Pwned) | API | {entier(f['fuites'])} fuites | — | "
                      f"{PROVENANCE.get(f.get('origine'), '-')} |")
    if bilan.get("population"):
        p = bilan["population"]
        lignes.append(f"| Statistique Canada ({p['tableau']}) | Fichier JSON | {p['provinces']} provinces "
                      f"et territoires | au {p['periode']} | {PROVENANCE.get(p.get('origine'), '-')} |")
    if bilan.get("postgres"):
        t = bilan["postgres"]
        lignes.append(f"| Transactions par carte (ULB, ODbL) | Base PostgreSQL | {entier(t['transactions'])} "
                      f"transactions | septembre 2013 | {PROVENANCE.get(t.get('origine'), '-')} |")
    if bilan.get("mongo"):
        m = bilan["mongo"]
        lignes.append(f"| Catalogue des fuites | Base MongoDB | {entier(m['documents'])} documents | — | "
                      "Enregistré puis relu par agrégation |")
    if bilan.get("scraping"):
        s = bilan["scraping"]
        lignes.append(f"| Site du Centre antifraude | Scraping | {s['fiches']} fiches, {s['nouvelles']} nouvelles "
                      f"| — | {PROVENANCE.get(s.get('origine'), '-')} |")
    return lignes


def construire(execution: dict | None = None) -> str:
    """Rédige le rapport Markdown publié par CML.

    execution : le bilan de mod_main.py (avec Kafka et AWS quand ils ont tourné).
    Sans lui, on relit rapports/bilan_collecte.json et le dernier bilan Kafka.
    """
    bilan = execution or json.loads((config.RAPPORTS / "bilan_collecte.json").read_text(encoding="utf-8"))
    kafka = bilan.get("kafka")
    fichier_kafka = config.RAPPORTS / "bilan_streaming.json"
    if kafka is None and execution is None and fichier_kafka.exists():
        kafka = json.loads(fichier_kafka.read_text(encoding="utf-8"))
    cafc = bilan["cafc"]
    annees = _par_annee()
    ou = "GitHub Actions" if os.getenv("GITHUB_ACTIONS") else "exécution locale"

    lignes = [
        "# 🛡️ Observatoire de la fraude et du vol d'identité",
        "",
        f"**Rapport de collecte** · {date_en_francais(datetime.now(timezone.utc))} · {ou} · v{config.VERSION}",
        "",
        *_verdict(bilan),
        "",
        "## En bref",
        "",
        "| Indicateur | Valeur |",
        "|---|---:|",
        f"| Signalements au Centre antifraude | **{entier(cafc['signalements'])}** |",
        f"| Atteintes à l'identité | **{entier(cafc['atteintes_identite'])}** · "
        f"{pourcentage(cafc['part_identite'] * 100)} |",
        f"| Victimes · tentatives | {entier(cafc['victimes'])} · {entier(cafc['tentatives'])} |",
        f"| Pertes déclarées par les victimes | **{dollars(cafc['pertes_totales'])}** |",
        f"| Signalements venant du Québec | {entier(cafc['signalements_quebec'])} |",
    ]
    if bilan.get("fuites"):
        f = bilan["fuites"]
        lignes.append(f"| Fuites de données exposant l'identité | {entier(f['touchant_identite'])} "
                      f"sur {entier(f['fuites'])} |")

    lignes += ["", "## À retenir", "", *_a_retenir(cafc, annees, kafka)]

    if annees is not None:
        maximum = annees["signalements"].max()
        lignes += ["", "## Évolution par année", "",
                   "| Année | Signalements | | Atteintes à l'identité | Part |", "|---|---:|---|---:|---:|"]
        for annee, r in annees.iterrows():
            lignes.append(f"| {annee} | {entier(r['signalements'])} | `{barre(r['signalements'], maximum)}` | "
                          f"{entier(r['identite'])} | {pourcentage(r['part'] * 100)} |")
        fin = annees["dernier"].iloc[-1]
        if _annee_partielle(fin):
            lignes += ["", f"_{annees.index[-1]} : année partielle, données jusqu'au {fin:%Y-%m-%d}._"]
        lignes += ["", f"![Signalements reçus par mois]({_image('01_signalements_mensuels.png')})"]

    lignes += ["", "## État de la chaîne", "", *_etat_chaine(bilan, kafka)]

    lignes += [
        "", "<details>", "<summary><b>Sources et fichiers produits</b></summary>", "",
        *_sources(bilan), "",
        "**Fichiers** : `donnees/processed/*.parquet` · `rapports/resultats_sql.md` · `rapports/bilan_collecte.json` · "
        "`docs/figures/` · `sortie.txt`. L'artefact de l'exécution les contient tous (onglet Actions).",
        "", "</details>",
        "",
        "---",
        "<sub>Données publiques : Centre antifraude du Canada (signalements anonymisés), Statistique Canada, "
        "catalogue Have I Been Pwned, transactions anonymisées de l'ULB (licence ODbL). "
        "Aucune donnée personnelle n'est collectée. Projet 420-C71-BB, "
        "Collège de Bois-de-Boulogne.</sub>",
    ]
    return "\n".join(lignes) + "\n"


def main(afficher: bool = True, execution: dict | None = None) -> None:
    """Écrit rapports/report.md et l'affiche au besoin."""
    texte = construire(execution)
    (config.RAPPORTS / "report.md").write_text(texte, encoding="utf-8")
    if afficher:
        print(texte)


if __name__ == "__main__":
    main()
