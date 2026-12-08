"""Représentation des données collectées : graphiques PNG du rapport.

    python -m utils.mod_visualisation
"""

from __future__ import annotations

import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from utils import mod_config as config  # noqa: E402

log = logging.getLogger("fraude.visualisation")

BLEU, ORANGE, AQUA, ROUGE = "#257de0", "#f47230", "#00b894", "#ec4647"
TEXTE, TEXTE_2, GRILLE = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": GRILLE,
    "axes.labelcolor": TEXTE_2, "xtick.color": TEXTE_2, "ytick.color": TEXTE_2,
    "axes.titlesize": 14, "axes.titleweight": "bold", "axes.titlecolor": TEXTE,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRILLE, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight",
})


def _sauver(fig, nom: str) -> None:
    fig.savefig(config.FIGURES / nom, facecolor="white")
    plt.close(fig)


def _milliers(x, _pos=None):
    return f"{x:,.0f}".replace(",", " ")


def signalements_mensuels(df: pd.DataFrame) -> None:
    """Figure 01 : signalements par mois, identité contre autres fraudes."""
    mois = (df.set_index("date_recue").groupby([pd.Grouper(freq="MS"), "atteinte_identite"])
            .size().unstack(fill_value=0).iloc[:-1])  # dernier mois incomplet
    fig, ax = plt.subplots(figsize=(10, 4.6))
    for col, couleur, texte in ((False, BLEU, "Autres fraudes"), (True, ORANGE, "Atteintes à l'identité")):
        ax.plot(mois.index, mois[col], color=couleur, lw=2, label=texte)
        ax.annotate(texte, (mois.index[-1], mois[col].iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", color=TEXTE, va="center", fontsize=10)
    ax.yaxis.set_major_formatter(_milliers)
    ax.set_title("Signalements reçus par le Centre antifraude, par mois")
    ax.set_ylabel("Signalements")
    ax.set_ylim(0)
    ax.legend(loc="upper right")
    _sauver(fig, "01_signalements_mensuels.png")


def police(table: pd.DataFrame) -> None:
    """Figure 02 : fraude à l'identité déclarée par la police, pour 100 000 habitants."""
    t = table[(table.statistique == "taux_100k") & (table.infraction == "Fraude à l'identité")
              & table.geographie.isin(["Canada", "Québec", "Montréal"])]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    for geo, couleur in (("Montréal", ORANGE), ("Québec", ROUGE), ("Canada", BLEU)):
        g = t[t.geographie == geo].sort_values("annee")
        ax.plot(g.annee, g.valeur, color=couleur, lw=2, marker="o", ms=4, label=geo)
        ax.annotate(geo, (g.annee.iloc[-1], g.valeur.iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", color=TEXTE, va="center", fontsize=10)
    ax.set_title("Fraude à l'identité déclarée par la police (taux pour 100 000 hab.)")
    ax.set_ylabel("Taux pour 100 000 habitants")
    ax.set_ylim(0)
    ax.legend(loc="upper left")
    _sauver(fig, "02_police_fraude_identite.png")


def fuites(table: pd.DataFrame) -> None:
    """Figure 03 : comptes exposés par les fuites de données, par année."""
    f = table.copy()
    f["annee"] = pd.to_datetime(f["date_ajout"]).dt.year
    t = f.groupby(["annee", "expose_identite"])["comptes_exposes"].sum().unstack(fill_value=0) / 1e6
    t = t[t.index >= 2015]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    largeur = 0.38
    ax.bar(t.index - largeur / 2, t.get(False, 0), largeur, color=BLEU, label="Autres fuites",
           edgecolor="white", lw=1)
    ax.bar(t.index + largeur / 2, t.get(True, 0), largeur, color=ORANGE,
           label="Fuites exposant des données d'identité", edgecolor="white", lw=1)
    ax.set_title("Comptes exposés dans les fuites publiées, par année")
    ax.set_ylabel("Millions de comptes")
    ax.legend(loc="upper left")
    _sauver(fig, "03_fuites_par_annee.png")


def provinces(df: pd.DataFrame) -> None:
    """Figure 04 : atteintes à l'identité par province."""
    t = (df[df["atteinte_identite"] & ~df["province"].isin(["Inconnu", "Hors Canada"])]
         .groupby("province").size().sort_values())
    fig, ax = plt.subplots(figsize=(9, 5))
    couleurs = [ROUGE if p == "Québec" else BLEU for p in t.index]
    barres = ax.barh(t.index, t.values, color=couleurs, height=0.65)
    for b, v in zip(barres, t.values, strict=True):
        ax.annotate(_milliers(v), (v, b.get_y() + b.get_height() / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXTE_2)
    ax.xaxis.set_major_formatter(_milliers)
    ax.grid(axis="y", visible=False)
    ax.set_title("Atteintes à l'identité signalées, par province (2021 à 2025)")
    _sauver(fig, "04_identite_par_province.png")


def ages(df: pd.DataFrame) -> None:
    """Figure 05 : fraude à l'identité par tranche d'âge."""
    ordre = ["10-19", "20-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80-89"]
    t = df[df["categorie"] == "Identity Fraud"]["tranche_age"].value_counts().reindex(ordre, fill_value=0)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.bar(t.index, t.values, color=ORANGE, width=0.65)
    ax.yaxis.set_major_formatter(_milliers)
    ax.grid(axis="x", visible=False)
    ax.set_title("Fraude à l'identité : âge des personnes visées")
    ax.set_ylabel("Signalements")
    ax.set_xlabel("Tranche d'âge (signalements dont l'âge est connu)")
    _sauver(fig, "05_identite_par_age.png")


def main() -> None:
    """Produit les cinq figures dans docs/figures à partir des tables de donnees/processed."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    config.preparer_dossiers()
    df = pd.read_parquet(config.TRAITE / "signalements.parquet")
    signalements_mensuels(df)
    provinces(df)
    ages(df)
    chemin_police = config.TRAITE / "police_identite.parquet"
    police(pd.read_parquet(chemin_police) if chemin_police.exists()
           else pd.read_csv(config.REFERENCE / "statcan_identite.csv"))
    chemin_fuites = config.TRAITE / "fuites.parquet"
    if chemin_fuites.exists():
        fuites(pd.read_parquet(chemin_fuites))
    log.info("Figures écrites dans %s", config.FIGURES.relative_to(config.RACINE))


if __name__ == "__main__":
    main()
