"""Mise en forme de ce que mod_main.py affiche dans la console.

Même présentation que le TP Observatoire énergétique QC : bandeau d'en-tête,
étapes [1/8] à [8/8] avec OK ou ERR pour chaque source, puis des tableaux rich
aux coins arrondis. Tout est écrit en mots complets : nombres à la française,
montants en dollars au complet, catégories du Centre antifraude traduites.
"""

from __future__ import annotations

import io
import numbers
import re

import pandas as pd
from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from utils import mod_config as config

console = Console()
if not console.is_terminal:
    # GitHub Actions et la console Run de PyCharm n'ont pas de vrai terminal :
    # rich prendrait 80 colonnes et couperait les en-têtes longs.
    console = Console(width=140)

ORIGINES = {
    "telechargement": "en direct",
    "api": "en direct",
    "site": "en direct",
    "fichier_local": "copie locale",
    "copie_brute": "copie locale",
    "instantane": "copie de secours",
    "echantillon": "échantillon de démonstration",
    "fichier_json": "fichier du dépôt",
    "fichier_complet": "fichier complet",
}

CATEGORIES = {
    "Identity Fraud": "Fraude à l'identité",
    "Personal Info": "Vol de renseignements personnels",
    "Phishing": "Hameçonnage",
    "Spear Phishing": "Hameçonnage ciblé",
    "Extortion": "Extorsion",
    "Service": "Faux services",
    "Investments": "Placements frauduleux",
    "Merchandise": "Marchandise",
    "Bank Investigator": "Faux enquêteur bancaire",
    "Job": "Offres d'emploi frauduleuses",
    "Counterfeit Merchandise": "Marchandise contrefaite",
    "Other": "Autre",
    "Inconnu": "Inconnue",
    "Vendor Fraud": "Fraude envers un vendeur",
    "Emergency (Jail, Accident, Hospital, Help)": "Fausse urgence (prison, accident, hôpital)",
    "Romance": "Fraude sentimentale",
    "Prize": "Faux prix",
    "False Billing": "Fausse facturation",
    "Recovery Pitch": "Fausse récupération de fonds",
    "Loan": "Prêts frauduleux",
    "GRANT": "Fausses subventions",
    "Foreign Money Offer": "Offre d'argent de l'étranger",
    "Collection Agency": "Fausse agence de recouvrement",
    "Charity / Donation": "Faux organisme de charité",
    "Pyramid": "Système pyramidal",
    "Timeshare": "Multipropriété",
    "Spoofing": "Usurpation de numéro ou d'adresse",
    "Vacation": "Fausses vacances",
    "Psychics": "Faux voyants",
    "Survey": "Faux sondages",
    "Unauthorized Charge": "Frais non autorisés",
    "Telecom Fraud": "Fraude en télécommunications",
    "Health": "Santé",
    "Credit Card": "Carte de crédit",
    "Directory": "Faux annuaire",
    "Office Supplies": "Fournitures de bureau",
    "Fraudulent Cheque": "Chèque frauduleux",
    "Modem-Hijacking": "Détournement de modem",
}

METHODES = {
    "Inconnu": "Inconnu",
    "Direct call": "Appel téléphonique",
    "Internet-social network": "Réseaux sociaux",
    "Email": "Courriel",
    "Internet": "Site Internet",
    "Text message": "Message texte",
    "Door to door/in person": "Porte-à-porte ou en personne",
    "Mail": "Courrier postal",
    "Fax": "Télécopieur",
    "Video Call": "Appel vidéo",
    "Television": "Télévision",
    "Print": "Journaux et imprimés",
    "Radio": "Radio",
}

# Types de données du catalogue des fuites, traduits pour l'affichage.
TYPES_DONNEES = {
    "Email addresses": "Adresses courriel", "Passwords": "Mots de passe", "Names": "Noms",
    "Usernames": "Noms d'utilisateur", "IP addresses": "Adresses IP", "Phone numbers": "Numéros de téléphone",
    "Physical addresses": "Adresses postales", "Dates of birth": "Dates de naissance", "Genders": "Genres",
    "Geographic locations": "Lieux géographiques", "Purchases": "Achats", "Website activity": "Activité sur le site",
    "Job titles": "Titres d'emploi", "Social media profiles": "Profils de réseaux sociaux",
    "Employers": "Employeurs", "Private messages": "Messages privés",
}
# Titre et colonnes de chaque requête SQL locale (io_d/mod_bd.py).
TITRES = {
    "part_identite_par_annee": "Signalements et atteintes à l'identité, par année",
    "provinces_identite": "Atteintes à l'identité, par province",
    "pertes_par_categorie": "Pertes des victimes, par catégorie de fraude (les 10 plus coûteuses)",
    "ages_fraude_identite": "Signalements de fraude à l'identité, par tranche d'âge",
    "methodes_sollicitation": "Comment les fraudeurs ont joint les gens",
    "intervalle_mars_2025": "Atteintes à l'identité signalées en mars 2025",
}
COLONNES = {
    "annee": "Année",
    "signalements": "Signalements",
    "atteintes_identite": "Atteintes à l'identité",
    "pct_identite": "Part des signalements",
    "province": "Province ou territoire",
    "categorie": "Catégorie de fraude",
    "victimes_avec_perte": "Victimes ayant perdu de l'argent",
    "pertes_totales": "Pertes totales",
    "tranche_age": "Tranche d'âge",
    "methode": "Moyen utilisé",
    "tentatives": "Tentatives",
    "victimes": "Victimes",
    "atteintes_identite_mars_2025": "Atteintes à l'identité en mars 2025",
}
# Libellés courts des étapes [2/4] et [3/4].
REQUETES_COURTES = {
    "part_identite_par_annee": "Atteintes par année",
    "provinces_identite": "Atteintes par province",
    "pertes_par_categorie": "Pertes par catégorie",
    "ages_fraude_identite": "Fraude par tranche d'âge",
    "methodes_sollicitation": "Moyens utilisés",
    "intervalle_mars_2025": "Atteintes en mars 2025",
}
# Figure -> (libellé, source dont elle dépend dans le bilan).
FIGURES = {
    "01_signalements_mensuels": ("Signalements par mois", "cafc"),
    "02_police_fraude_identite": ("Affaires policières", "statcan"),
    "03_fuites_par_annee": ("Fuites par année", "fuites"),
    "04_identite_par_province": ("Atteintes par province", "cafc"),
    "05_identite_par_age": ("Atteintes par âge", "cafc"),
}
POURCENTAGES = {"pct_identite"}
DOLLARS = {"pertes_totales"}
ANNEES = {"annee"}


# --- Nombres -----------------------------------------------------------------

def entier(x) -> str:
    """350361 -> « 350 361 »."""
    return f"{round(x):,}".replace(",", " ")


def decimal(x, chiffres: int = 1) -> str:
    """41.43 -> « 41,4 »."""
    return f"{x:,.{chiffres}f}".replace(",", " ").replace(".", ",")


def dollars(x) -> str:
    """2 687 420 243,97 -> « 2 687 420 244 $ » : le montant au complet, arrondi au dollar."""
    return f"{entier(x)} $"


def pourcentage(x) -> str:
    """41.43 -> « 41,4 % »."""
    return f"{decimal(x)} %"


def origine(code: str) -> str:
    """Code de provenance du bilan -> libellé lisible."""
    return ORIGINES.get(code, code)


# --- Éléments d'affichage (même style que le TP Hydro-Québec) ---------------------

def bandeau() -> Panel:
    """Panneau d'en-tête de la console."""
    return Panel.fit(
        f"[bold white]OBSERVATOIRE DE LA FRAUDE ET DU VOL D'IDENTITÉ[/bold white]  [dim]v{config.VERSION}[/dim]\n"
        "[cyan]Collecte multi-sources, SQL, Kafka, AWS et chaîne CI (420-C71-BB)[/cyan]",
        border_style="bright_cyan",
        padding=(0, 2),
    )


def etape(numero: int, total: int, texte: str) -> str:
    """Titre d'étape « [n/total] texte » en cyan."""
    return f"\n[bold cyan][{numero}/{total}] {texte}[/bold cyan]"


def ok(etiquette: str, *details: str) -> str:
    """Ligne verte OK avec des détails séparés par des barres."""
    suite = "".join(f" [dim]|[/dim] {d}" for d in details)
    return f"  [bold green]OK[/bold green]  {etiquette:<30}{suite}"


def avertissement(etiquette: str, message: str) -> str:
    """Ligne jaune WARN : étape sautée ou incomplète."""
    return f"  [yellow]WARN[/yellow] {etiquette:<30} [dim]|[/dim] [yellow]{message}[/yellow]"


def erreur(etiquette: str, message: str) -> str:
    """Ligne rouge ERR."""
    return f"  [bold red]ERR[/bold red] {etiquette:<30} [dim]|[/dim] [red]{message}[/red]"


def section(texte: str) -> str:
    """Titre d'une section de résultats."""
    return f"\n[bold cyan]{texte}[/bold cyan]"


def nouveau_tableau(titre: str) -> Table:
    # min_width : le titre tient sur une ligne même au-dessus d'un tableau étroit.
    """Tableau rich aux coins arrondis, même style que le TP Hydro-Québec."""
    return Table(title=titre, box=box.ROUNDED, border_style="bright_blue", header_style="bold cyan",
                 title_style="bold white", expand=False, min_width=len(titre) + 4)


def en_texte(objet, largeur: int = 140) -> str:
    """Rend un tableau ou un panneau en texte brut (pour les tests)."""
    tampon = Console(width=largeur, color_system=None, file=io.StringIO())
    tampon.print(objet)
    return tampon.file.getvalue()


# --- Tableaux ---------------------------------------------------------------------

def _cellule(colonne: str, valeur):
    if valeur is None or (not isinstance(valeur, str) and pd.isna(valeur)):
        return ""
    if colonne in DOLLARS:
        return dollars(valeur)
    if colonne in POURCENTAGES:
        return pourcentage(valeur)
    if colonne in ANNEES:
        return str(int(valeur))
    if colonne == "categorie":
        return escape(CATEGORIES.get(valeur, valeur))
    if colonne == "methode":
        return escape(METHODES.get(valeur, valeur))
    if isinstance(valeur, numbers.Number) and not isinstance(valeur, bool):
        return entier(valeur)
    # Les textes collectés (titres de nouvelles, noms de fuites) peuvent contenir
    # des crochets : on les échappe pour que rich ne les lise pas comme du balisage.
    return escape(str(valeur))


STYLE_TEXTE = {"categorie": "green", "province": "yellow", "methode": "magenta", "tranche_age": "yellow",
               "nom": "bold white"}


def tableau(titre: str, df: pd.DataFrame, entetes: dict[str, str] | None = None) -> Table:
    """Tableau arrondi : nombres alignés à droite, texte à gauche, en-têtes en français."""
    noms = {**COLONNES, **(entetes or {})}
    table = nouveau_tableau(titre)
    for colonne in df.columns:
        numerique = pd.api.types.is_numeric_dtype(df[colonne]) and colonne not in ANNEES
        table.add_column(noms.get(colonne, colonne), justify="right" if numerique else "left",
                         style=STYLE_TEXTE.get(colonne, "bold" if colonne in DOLLARS else None),
                         no_wrap=colonne != "titre")
    for rangee in df.itertuples(index=False):
        table.add_row(*[_cellule(c, v) for c, v in zip(df.columns, rangee, strict=True)])
    return table


def _debut_tranche(tranche: str) -> int:
    chiffres = re.match(r"\d+", tranche)
    return int(chiffres.group()) if chiffres else 999


def requete(nom: str, df: pd.DataFrame) -> Table:
    """Met en forme le résultat d'une requête SQL locale (tranches d'âge triées et écrites en mots)."""
    if nom == "ages_fraude_identite":
        df = df.assign(_ordre=df["tranche_age"].map(_debut_tranche)).sort_values("_ordre").drop(columns="_ordre")
        texte = df["tranche_age"].str.replace("-", " à ", regex=False)
        df["tranche_age"] = texte.where(~texte.str.endswith("+"), texte.str.rstrip("+") + " ans et plus")
        df["tranche_age"] = df["tranche_age"].where(df["tranche_age"].str.contains("ans"), df["tranche_age"] + " ans")
    return tableau(TITRES.get(nom, nom), df)


# --- Sections par source -------------------------------------------------------------

def lignes_collecte(bilan: dict) -> list[str]:
    """Une ligne OK ou ERR par source, comme l'étape [1/4] du TP Hydro-Québec."""
    lignes = []
    cafc = bilan.get("cafc")
    if cafc:
        debut, fin = cafc["periode"]
        lignes.append(ok("Centre antifraude (fichier CSV)", f"[bold]{entier(cafc['signalements'])}[/bold] signalements",
                         f"{debut} au {fin}", origine(cafc["origine"])))
    statcan = bilan.get("statcan")
    if statcan:
        debut, fin = statcan["annees"]
        lignes.append(ok("Statistique Canada (API)", f"[bold]{entier(statcan['valeurs'])}[/bold] valeurs",
                         f"{debut} à {fin}", origine(statcan["origine"])))
    fuites = bilan.get("fuites")
    if fuites:
        lignes.append(ok("Fuites de données (API)", f"[bold]{entier(fuites['fuites'])}[/bold] fuites",
                         f"{entier(fuites['touchant_identite'])} touchent l'identité", origine(fuites["origine"])))
    scraping = bilan.get("scraping")
    if scraping:
        lignes.append(ok("Site du Centre (scraping)", f"[bold]{scraping['fiches']}[/bold] fiches",
                         f"[bold]{scraping['nouvelles']}[/bold] nouvelles", origine(scraping["origine"])))
    population = bilan.get("population")
    if population:
        lignes.append(ok("Population (fichier JSON)", f"[bold]{population['provinces']}[/bold] provinces",
                         f"{entier(population['population'])} habitants", f"au {population['periode']}"))
    noms = {"statcan": "Statistique Canada (API)", "fuites": "Fuites de données (API)",
            "scraping": "Site du Centre (scraping)", "population": "Population (fichier JSON)"}
    manquantes = list(bilan.get("sources_manquantes") or [])
    if "statcan" not in bilan and "statcan" not in manquantes:
        manquantes.insert(0, "statcan")
    for manquante in manquantes:
        lignes.append(erreur(noms.get(manquante, manquante), "source non collectée"))
    return lignes


def chiffres_cles(cafc: dict) -> Table:
    """Tableau des chiffres clés du Centre antifraude."""
    table = nouveau_tableau("Chiffres clés du Centre antifraude")
    table.add_column("Indicateur", style="bold white", no_wrap=True)
    table.add_column("Valeur", justify="right", style="bold", no_wrap=True)
    for etiquette, valeur in [
        ("Signalements reçus", entier(cafc["signalements"])),
        ("Atteintes à l'identité", entier(cafc["atteintes_identite"])),
        ("Part des signalements touchant l'identité", pourcentage(cafc["part_identite"] * 100)),
        ("Victimes", entier(cafc["victimes"])),
        ("Tentatives (sans victime)", entier(cafc["tentatives"])),
        ("Pertes déclarées par les victimes", dollars(cafc["pertes_totales"])),
        ("Victimes ayant perdu de l'argent", pourcentage(cafc["part_victimes_avec_perte"] * 100)),
        ("Signalements venant du Québec", entier(cafc["signalements_quebec"])),
        ("Lignes retirées au nettoyage", entier(cafc.get("lignes_retirees", 0))),
    ]:
        table.add_row(etiquette, valeur)
    return table


def statistique_canada(police: pd.DataFrame, annees: int = 5) -> list[Table]:
    """Taux pour 100 000 habitants, Canada et Québec, sur les dernières années."""
    recentes = sorted(police["annee"].unique())[-annees:]
    tableaux = []
    for infraction in sorted(police["infraction"].unique()):
        choix = police[(police["infraction"] == infraction) & (police["statistique"] == "taux_100k")
                       & police["geographie"].isin(["Canada", "Québec"]) & police["annee"].isin(recentes)]
        if choix.empty:
            continue
        pivot = choix.pivot_table(index="annee", columns="geographie", values="valeur")
        table = nouveau_tableau(escape(f"{infraction} : affaires pour 100 000 habitants"))
        table.add_column("Année", no_wrap=True)
        for geographie in pivot.columns:
            table.add_column(escape(geographie), justify="right", style="yellow" if geographie == "Québec" else None)
        for annee, rangee in pivot.iterrows():
            table.add_row(str(int(annee)), *[decimal(v) if pd.notna(v) else "" for v in rangee])
        tableaux.append(table)
    return tableaux


def fuites_de_donnees(fuites: pd.DataFrame, bilan_fuites: dict) -> list[Table]:
    """Totaux et 5 plus grosses fuites exposant l'identité."""
    identite = fuites[fuites["expose_identite"]]
    totaux = nouveau_tableau("Fuites de données : vue d'ensemble")
    totaux.add_column("Indicateur", style="bold white", no_wrap=True)
    totaux.add_column("Valeur", justify="right", style="bold", no_wrap=True)
    for etiquette, valeur in [
        ("Fuites vérifiées au catalogue", entier(bilan_fuites["fuites"])),
        ("Fuites exposant des renseignements d'identité", entier(bilan_fuites["touchant_identite"])),
        ("Comptes exposés, toutes fuites confondues", entier(bilan_fuites["comptes_exposes"])),
        ("Comptes exposés par les fuites d'identité", entier(identite["comptes_exposes"].sum())),
    ]:
        totaux.add_row(etiquette, valeur)
    grosses = identite.nlargest(5, "comptes_exposes")[["nom", "date_fuite", "comptes_exposes"]]
    return [totaux, tableau("Les 5 plus grosses fuites exposant l'identité", grosses,
                            {"nom": "Service touché", "date_fuite": "Date de la fuite",
                             "comptes_exposes": "Comptes exposés"})]


def site_centre_antifraude(fiches: pd.DataFrame, nouvelles: pd.DataFrame) -> list[Table]:
    """Fiches liées à l'identité et dernières nouvelles du site."""
    liees = fiches.loc[fiches["lie_identite"], ["titre"]]
    recentes = nouvelles.sort_values("date_publication", ascending=False).head(5)[["date_publication", "titre"]]
    return [
        tableau("Fiches du Centre antifraude liées à l'identité", liees, {"titre": "Fiche"}),
        tableau("Les 5 nouvelles les plus récentes", recentes, {"date_publication": "Date", "titre": "Titre"}),
    ]


def identite_par_habitant(taux: pd.DataFrame, population: dict, cafc: dict) -> Table:
    """Atteintes à l'identité par an pour 100 000 habitants (CAFC + fichier JSON de la population)."""
    debut, fin = cafc["periode"]
    table = nouveau_tableau(f"Atteintes à l'identité par an, pour 100 000 habitants ({debut[:4]} à {fin[:4]})")
    table.add_column("Province ou territoire", style="yellow", no_wrap=True)
    table.add_column("Population", justify="right", no_wrap=True)
    table.add_column("Atteintes (total)", justify="right", no_wrap=True)
    table.add_column("Par an, pour 100 000 hab.", justify="right", style="bold", no_wrap=True)
    for r in taux.itertuples(index=False):
        table.add_row(escape(r.province), entier(r.population), entier(r.atteintes_identite),
                      decimal(r.taux_annuel_100k))
    table.add_row("[dim]Sans province connue[/dim]", "", entier(population.get("atteintes_sans_province", 0)), "")
    if cafc.get("origine") == "echantillon":
        table.add_row("[yellow]Attention[/yellow]", "", "", "[yellow]échantillon de 3 000 signalements[/yellow]")
    return table


def transactions(resume_tx: pd.DataFrame, par_heure: pd.DataFrame, par_montant: pd.DataFrame,
                 origine_tx: str) -> list[Table]:
    """Résultats des requêtes SQL sur PostgreSQL (transactions par carte de crédit)."""
    r = resume_tx.iloc[0]
    totaux = nouveau_tableau("Transactions par carte : vue d'ensemble (PostgreSQL)")
    totaux.add_column("Indicateur", style="bold white", no_wrap=True)
    totaux.add_column("Valeur", justify="right", style="bold", no_wrap=True)
    lignes = [
        ("Transactions dans la base", entier(r["transactions"])),
        ("Transactions frauduleuses", entier(r["fraudes"])),
        ("Taux de fraude", f"{decimal(r['taux_fraude'], 3)} %"),
        ("Montant moyen d'une fraude", decimal(r["montant_moyen_fraude"], 2)),
        ("Montant moyen d'une transaction normale", decimal(r["montant_moyen_normal"], 2)),
        ("Période couverte", f"{decimal(r['heures_couvertes'])} heures"),
    ]
    if origine_tx == "echantillon":
        lignes.append(("Attention", "échantillon : fraudes surreprésentées"))
    for etiquette, valeur in lignes:
        totaux.add_row(etiquette, valeur)

    pires = par_heure.nlargest(5, "taux_fraude").sort_values("heure")
    # Le fichier ne donne que les secondes écoulées depuis la première transaction : « 2 h »
    # veut dire la 3e heure de chaque journée de 24 h comptée à partir de cette transaction.
    heures = nouveau_tableau("Les 5 heures où la fraude est la plus fréquente")
    for titre in ("Heure relative", "Transactions", "Fraudes", "Taux de fraude"):
        heures.add_column(titre, justify="left" if titre == "Heure relative" else "right", no_wrap=True)
    for h in pires.itertuples(index=False):
        heures.add_row(f"{int(h.heure)} h", entier(h.transactions), entier(h.fraudes), f"{decimal(h.taux_fraude, 3)} %")

    montants = nouveau_tableau("Taux de fraude par tranche de montant")
    for titre in ("Montant", "Transactions", "Fraudes", "Taux de fraude"):
        montants.add_column(titre, justify="left" if titre == "Montant" else "right", no_wrap=True)
    for m in par_montant.itertuples(index=False):
        montants.add_row(m.tranche, entier(m.transactions), entier(m.fraudes), f"{decimal(m.taux_fraude, 3)} %")
    return [totaux, heures, montants]


def fuites_mongo(types_exposes: pd.DataFrame, par_annee: pd.DataFrame) -> list[Table]:
    """Résultats des agrégations MongoDB sur le catalogue des fuites."""
    types = nouveau_tableau("Types de données les plus exposés (MongoDB, $unwind + $group)")
    for titre in ("Type de données", "Fuites", "Comptes exposés"):
        types.add_column(titre, justify="left" if titre == "Type de données" else "right", no_wrap=True)
    for t in types_exposes.itertuples(index=False):
        types.add_row(escape(TYPES_DONNEES.get(t.type_donnees, t.type_donnees)), entier(t.fuites),
                      entier(t.comptes_exposes))
    recentes = par_annee.tail(5)
    annees = nouveau_tableau("Fuites par année, les 5 dernières (MongoDB, $group)")
    for titre in ("Année", "Fuites", "Touchant l'identité", "Comptes exposés"):
        annees.add_column(titre, justify="left" if titre == "Année" else "right", no_wrap=True)
    for a in recentes.itertuples(index=False):
        annees.add_row(str(int(a.annee)), entier(a.fuites), entier(a.fuites_identite), entier(a.comptes_exposes))
    return [types, annees]


def jeu_tabulaire(jeu: dict) -> Table:
    """Bilan du fournisseur de données : le jeu X1..XN, y et son découpage 80/20."""
    table = nouveau_tableau("Jeu tabulaire X1 ... XN, y (donnees/fournisseur/)")
    table.add_column("Indicateur", style="bold white", no_wrap=True)
    table.add_column("Valeur", justify="right", style="bold", no_wrap=True)
    for etiquette, valeur in [
        ("Lignes (un signalement par ligne)", entier(jeu["lignes"])),
        ("Variables explicatives X1 ... XN", str(jeu["variables_x"])),
        ("Cible y = 1 (atteinte à l'identité)", pourcentage(jeu["cible_1_pct"])),
        ("Entraînement (80 %)", entier(jeu["entrainement"])),
        ("Test (20 %)", entier(jeu["test"])),
        ("Formats", "CSV, JSON Lines (gzip), dictionnaire JSON"),
    ]:
        table.add_row(etiquette, valeur)
    return table


NOMS_MODELES = {"reference_classe_majoritaire": "Référence (classe majoritaire)",
                "regression_logistique": "Régression logistique", "gradient_boosting": "Gradient boosting"}


def modele(resultat: dict) -> Table:
    """Les modèles comparés à l'étape T4, évalués sur les 20 % de test."""
    table = nouveau_tableau("Modèle f : évaluation sur les 20 % de test (T4)")
    for titre in ("Modèle", "Exactitude", "Précision", "Rappel", "F1", "AUC ROC"):
        table.add_column(titre, justify="left" if titre == "Modèle" else "right", no_wrap=True)
    for nom, m in resultat["resultats"].items():
        style = "bold green" if nom == resultat["meilleur"] else None
        table.add_row(NOMS_MODELES.get(nom, nom), *[decimal(m[c], 3) for c in
                                                    ("exactitude", "precision", "rappel", "f1", "auc_roc")],
                      style=style)
    return table


def kafka(bilan_kafka: dict) -> Table:
    """Bilan du flux Kafka."""
    table = nouveau_tableau("Flux Kafka : producer -> topics -> consumer")
    table.add_column("Indicateur", style="bold white", no_wrap=True)
    table.add_column("Valeur", justify="right", style="bold", no_wrap=True)
    for etiquette, valeur in [
        ("Signalements publiés par le producer", entier(bilan_kafka.get("publies", 0))),
        ("Signalements lus par le consumer", entier(bilan_kafka.get("signalements", 0))),
        ("Messages rejetés", entier(bilan_kafka.get("rejetes", 0))),
        ("Victimes", entier(bilan_kafka.get("victimes", 0))),
        ("Alertes d'identité publiées (fraude.alertes)", entier(bilan_kafka.get("alertes_identite", 0))),
        ("Débit du consumer", f"{decimal(bilan_kafka.get('debit_msg_s') or 0)} messages/s"),
    ]:
        table.add_row(etiquette, valeur)
    return table


def controle_glue(resultat: pd.DataFrame) -> Table:
    """Requête Athena 9 : la table du job Glue contre celle de pandas."""
    noms = {"annee": "Année", "signalements_glue": "Signalements (Glue)",
            "signalements_pandas": "Signalements (pandas)", "atteintes_glue": "Atteintes (Glue)",
            "atteintes_pandas": "Atteintes (pandas)"}
    table = nouveau_tableau("Contrôle Athena : job Glue c71-etl-job contre pandas")
    for colonne in resultat.columns:
        table.add_column(noms.get(colonne, colonne), justify="left" if colonne == "annee" else "right",
                         no_wrap=True)
    table.add_column("Identique", justify="center", no_wrap=True)
    for _, rangee in resultat.iterrows():
        pareil = (rangee.get("signalements_glue") == rangee.get("signalements_pandas")
                  and rangee.get("atteintes_glue") == rangee.get("atteintes_pandas"))
        table.add_row(*[str(int(rangee[c])) if c == "annee" else entier(rangee[c]) for c in resultat.columns],
                      "[bold green]oui[/bold green]" if pareil else "[bold red]non[/bold red]")
    return table


def lire_table(nom: str) -> pd.DataFrame | None:
    """Relit une table Parquet de donnees/processed, ou None si elle n'existe pas."""
    chemin = config.TRAITE / f"{nom}.parquet"
    return pd.read_parquet(chemin) if chemin.exists() else None


def liste(lignes: list[tuple[str, str]]) -> str:
    """Étiquettes alignées, en texte brut (pour sortie.txt)."""
    largeur = max(len(etiquette) for etiquette, _ in lignes)
    return "\n".join(f"  {etiquette.ljust(largeur, '.')}..  {valeur}" for etiquette, valeur in lignes)


def resume(bilan: dict) -> str:
    """Le bilan de collecte en quelques lignes, en texte brut pour sortie.txt."""
    lignes = []
    cafc = bilan.get("cafc")
    if cafc:
        lignes += [
            ("Signalements du Centre antifraude", entier(cafc["signalements"])),
            ("Atteintes à l'identité", f"{entier(cafc['atteintes_identite'])} "
                                       f"({pourcentage(cafc['part_identite'] * 100)})"),
            ("Pertes déclarées", dollars(cafc["pertes_totales"])),
        ]
    if bilan.get("statcan"):
        lignes.append(("Valeurs de Statistique Canada", entier(bilan["statcan"]["valeurs"])))
    if bilan.get("fuites"):
        lignes.append(("Fuites de données", f"{entier(bilan['fuites']['fuites'])}, dont "
                                            f"{entier(bilan['fuites']['touchant_identite'])} touchant l'identité"))
    if bilan.get("scraping"):
        lignes.append(("Pages lues sur le site", f"{bilan['scraping']['fiches']} fiches et "
                                                 f"{bilan['scraping']['nouvelles']} nouvelles"))
    if bilan.get("population"):
        lignes.append(("Population (fichier JSON)", f"{entier(bilan['population']['population'])} habitants, "
                                                    f"au {bilan['population']['periode']}"))
    if bilan.get("postgres"):
        lignes.append(("Transactions dans PostgreSQL", f"{entier(bilan['postgres']['transactions'])}, dont "
                                                       f"{entier(bilan['postgres']['fraudes'])} fraudes"))
    if bilan.get("mongo"):
        lignes.append(("Documents dans MongoDB", f"{entier(bilan['mongo']['documents'])} fuites"))
    if bilan.get("jeu_tabulaire"):
        jeu = bilan["jeu_tabulaire"]
        lignes.append(("Jeu tabulaire X1..XN, y", f"{entier(jeu['lignes'])} lignes, {jeu['variables_x']} variables, "
                                                  f"{entier(jeu['entrainement'])} / {entier(jeu['test'])} (80/20)"))
    if bilan.get("modele"):
        lignes.append(("Modèle retenu (T4)", f"{NOMS_MODELES.get(bilan['modele']['meilleur'])}, "
                                             f"AUC {decimal(bilan['modele']['auc_roc'], 3)} sur le test"))
    if bilan.get("kafka"):
        lignes.append(("Messages Kafka traités", f"{entier(bilan['kafka'].get('signalements', 0))}, "
                                                 f"{entier(bilan['kafka'].get('alertes_identite', 0))} alertes"))
    if bilan.get("aws"):
        aws = bilan["aws"]
        lignes.append(("AWS (S3, Glue, Athena)", f"{aws.get('tables_glue', 0)} tables Glue, "
                                                 f"{aws.get('requetes_ok', 0)} requêtes Athena réussies"))
    manquantes = bilan.get("sources_manquantes") or []
    lignes.append(("Sources manquantes", ", ".join(manquantes) if manquantes else "aucune"))
    return liste(lignes)
