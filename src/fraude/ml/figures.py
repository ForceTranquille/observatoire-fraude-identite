"""Les graphiques du rapport et de la présentation (images PNG)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

# Palette catégorielle validée (ordre fixe) et encres de texte.
BLEU, ORANGE, AQUA, JAUNE, MAGENTA, VERT, VIOLET, ROUGE = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
PALETTE = [BLEU, ORANGE, AQUA, JAUNE, MAGENTA, VERT, VIOLET, ROUGE]
TEXTE, TEXTE_2, GRILLE = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": GRILLE,
    "axes.labelcolor": TEXTE_2, "xtick.color": TEXTE_2, "ytick.color": TEXTE_2,
    "axes.titlesize": 14, "axes.titleweight": "bold", "axes.titlecolor": TEXTE,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRILLE, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight",
})


def _sauver(fig, chemin):
    fig.savefig(chemin, facecolor="white")
    plt.close(fig)


def _milliers(x, _pos=None):
    return f"{x:,.0f}".replace(",", " ")


def signalements_mensuels(df: pd.DataFrame, chemin) -> None:
    mois = df.set_index("date_recue").groupby([pd.Grouper(freq="MS"), "atteinte_identite"]).size().unstack(fill_value=0)
    mois = mois.iloc[:-1]  # dernier mois incomplet
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(mois.index, mois[False], color=BLEU, lw=2, label="Autres fraudes")
    ax.plot(mois.index, mois[True], color=ORANGE, lw=2, label="Atteintes à l'identité")
    for col, couleur, texte in ((False, BLEU, "Autres fraudes"), (True, ORANGE, "Atteintes à l'identité")):
        ax.annotate(texte, (mois.index[-1], mois[col].iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", color=TEXTE, va="center", fontsize=10)
    ax.yaxis.set_major_formatter(_milliers)
    ax.set_title("Signalements reçus par le Centre antifraude, par mois")
    ax.set_ylabel("Signalements")
    ax.set_ylim(0)
    ax.legend(loc="upper right")
    _sauver(fig, chemin)


def police_quebec(police: pd.DataFrame, chemin) -> None:
    t = police[(police.statistique == "taux_100k") & (police.infraction == "Fraude à l'identité")
               & police.geographie.isin(["Canada", "Québec", "Montréal"])]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    for (geo, grp), couleur in zip(t.groupby("geographie"), (BLEU, AQUA, ORANGE)):
        ax.plot(grp.annee, grp.valeur, color=couleur, lw=2, marker="o", ms=4, label=geo)
        ax.annotate(geo, (grp.annee.iloc[-1], grp.valeur.iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", color=TEXTE, va="center", fontsize=10)
    ax.set_title("Fraude à l'identité déclarée par la police (taux pour 100 000 hab.)")
    ax.set_ylabel("Taux pour 100 000 habitants")
    ax.set_ylim(0)
    ax.legend(loc="upper left")
    _sauver(fig, chemin)


def fuites_par_annee(fuites: pd.DataFrame, chemin) -> None:
    f = fuites.copy()
    f["annee"] = pd.to_datetime(f["date_ajout"]).dt.year
    t = f.groupby(["annee", "expose_identite"])["comptes_exposes"].sum().unstack(fill_value=0) / 1e6
    t = t[t.index >= 2015]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    largeur = 0.38
    ax.bar(t.index - largeur / 2, t.get(False, 0), largeur, color=BLEU, label="Autres fuites", edgecolor="white", lw=1)
    ax.bar(t.index + largeur / 2, t.get(True, 0), largeur, color=ORANGE,
           label="Fuites exposant des données d'identité", edgecolor="white", lw=1)
    ax.set_title("Comptes exposés dans les fuites publiées, par année")
    ax.set_ylabel("Millions de comptes")
    ax.legend(loc="upper left")
    _sauver(fig, chemin)


def comparaison_modeles(lignes: pd.DataFrame, chemin, titre: str) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.2))
    mesures = ["exactitude_equilibree", "f1", "auc_roc"]
    noms = {"exactitude_equilibree": "Exactitude équilibrée", "f1": "F1", "auc_roc": "AUC ROC"}
    largeur = 0.26
    positions = range(len(lignes))
    for i, (mesure, couleur) in enumerate(zip(mesures, (BLEU, ORANGE, AQUA))):
        valeurs = lignes[mesure].fillna(0).values
        barres = ax.bar([p + (i - 1) * largeur for p in positions], valeurs, largeur,
                        color=couleur, label=noms[mesure], edgecolor="white", lw=1)
        for b, v in zip(barres, valeurs):
            if v > 0:
                ax.annotate(f"{v:.2f}", (b.get_x() + b.get_width() / 2, v), xytext=(0, 3),
                            textcoords="offset points", ha="center", fontsize=8, color=TEXTE_2)
    ax.set_xticks(list(positions))
    ax.set_xticklabels(lignes["modele"], fontsize=10)
    ax.set_ylim(0, 1.08)
    ax.set_title(titre)
    ax.legend(loc="upper left", ncol=3)
    _sauver(fig, chemin)


def importance(imp: pd.DataFrame, chemin, titre: str) -> None:
    noms = {"canal": "Canal de réception", "province": "Province", "methode": "Méthode de sollicitation",
            "genre": "Genre", "langue": "Langue", "tranche_age": "Tranche d'âge",
            "type_plainte": "Victime ou tentative", "mois": "Mois", "jour_semaine": "Jour de la semaine",
            "categorie": "Catégorie de fraude"}
    t = imp.sort_values("importance")
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.barh([noms.get(v, v) for v in t.variable], t.importance, color=BLEU, height=0.6)
    ax.set_title(titre)
    ax.set_xlabel("Baisse de l'exactitude équilibrée quand on brouille la variable")
    ax.grid(axis="y", visible=False)
    _sauver(fig, chemin)


def prevision(predictions: pd.DataFrame, chemin) -> None:
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(predictions.index, predictions["reel"], color=TEXTE, lw=2, label="Réel")
    ax.plot(predictions.index, predictions["semaine_precedente"], color=BLEU, lw=1.5, ls="--",
            label="Référence : semaine précédente")
    ax.plot(predictions.index, predictions["ridge_sans_fuites"], color=ORANGE, lw=2,
            label="Ridge (meilleur modèle)")
    ax.set_title("Prévision des signalements d'identité, semaine par semaine (période de test)")
    ax.set_ylabel("Signalements par semaine")
    ax.set_ylim(0, predictions.max().max() * 1.3)
    ax.legend(loc="upper left", ncol=3)
    _sauver(fig, chemin)


def groupes(resultat: pd.DataFrame, chemin, traductions: dict) -> None:
    fig, ax = plt.subplots(figsize=(10, 6))
    for g, grp in resultat.groupby("groupe"):
        ax.scatter(grp.pc1, grp.pc2, s=40 + grp.signalements / 400, color=PALETTE[g % 8],
                   edgecolor="white", lw=1.5, label=f"Groupe {g + 1}", alpha=0.95)
        for cat, ligne in grp.iterrows():
            if ligne.signalements < 4000:
                continue
            ax.annotate(traductions.get(cat, cat), (ligne.pc1, ligne.pc2), xytext=(5, 4),
                        textcoords="offset points", fontsize=8, color=TEXTE)
    ax.set_title("Types de fraude regroupés par profil (K-means, projection ACP)")
    ax.text(0.99, 0.01, "Taille du point : nombre de signalements. Étiquettes : catégories de 4 000+ signalements.",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color=TEXTE_2)
    ax.set_xlabel("Composante principale 1")
    ax.set_ylabel("Composante principale 2")
    ax.legend(loc="best")
    _sauver(fig, chemin)
