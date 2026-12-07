"""Les objets métier du projet.

Chaque source produit des objets simples et typés. Ça garde le reste du code
lisible et ça facilite la conversion en DataFrame à la fin de la collecte.
"""

from __future__ import annotations

from collections import namedtuple
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Iterable

import pandas as pd

# Une fiche de fraude tirée du site du Centre antifraude (même esprit que le
# MeteoInfo de l'exercice de scraping météo).
FicheFraude = namedtuple("FicheFraude", "titre lettre url")
Nouvelle = namedtuple("Nouvelle", "titre url date_publication")


@dataclass(frozen=True)
class Signalement:
    """Un signalement reçu par le Centre antifraude du Canada."""

    identifiant: int
    date_recue: date
    canal: str
    province: str
    categorie: str
    methode: str
    genre: str
    langue: str
    tranche_age: str
    type_plainte: str
    nb_victimes: int
    perte: float

    @property
    def est_victime(self) -> bool:
        return self.type_plainte == "Victim"

    @property
    def a_perdu_de_l_argent(self) -> bool:
        return self.perte > 0


@dataclass(frozen=True)
class FuiteDonnees:
    """Une fuite de données répertoriée dans le catalogue public."""

    nom: str
    date_fuite: date
    date_ajout: date
    comptes_exposes: int
    types_donnees: tuple[str, ...] = field(default_factory=tuple)
    verifiee: bool = True

    @property
    def expose_identite(self) -> bool:
        """Vrai si la fuite touche des données qui servent au vol d'identité."""
        sensibles = {
            "Dates of birth", "Partial dates of birth", "Government issued IDs",
            "Passport numbers", "Social security numbers", "Physical addresses",
            "Bank account numbers", "Credit cards", "Partial credit card data",
            "Security questions and answers", "Places of birth",
        }
        return bool(sensibles.intersection(self.types_donnees))


@dataclass(frozen=True)
class StatistiquePolice:
    """Une valeur annuelle déclarée par la police (Statistique Canada)."""

    annee: int
    geographie: str
    infraction: str
    statistique: str
    valeur: float


def en_dataframe(objets: Iterable) -> pd.DataFrame:
    """Convertit une liste de dataclasses ou de namedtuples en DataFrame."""
    lignes = []
    for objet in objets:
        if hasattr(objet, "_asdict"):
            lignes.append(objet._asdict())
        else:
            lignes.append(asdict(objet))
    return pd.DataFrame(lignes)
