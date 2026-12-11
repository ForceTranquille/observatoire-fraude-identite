"""Source 7 : une base NoSQL MongoDB, le catalogue des fuites de données en documents.

Une fuite n'a pas une forme fixe : la liste des types de données exposées (courriels, mots de
passe, numéros de téléphone...) change d'une fuite à l'autre. Dans une table, on la range dans
une chaîne « a;b;c ». MongoDB la garde telle quelle, comme un tableau dans le document, et ses
agrégations savent le déplier ($unwind) pour compter.

Le pipeline enregistre d'abord les fuites collectées par l'API (source 3) dans la collection,
puis il les relit avec find() et deux pipelines d'agrégation.

    docker compose up -d mongo
    python -m io_d.mod_mongo
"""

from __future__ import annotations

import logging
from datetime import datetime

import pandas as pd

from utils import mod_config as config

log = logging.getLogger(__name__)

# Agrégation 1 : par année de la fuite, le nombre de fuites, les comptes exposés et
# combien de fuites touchent l'identité.
PAR_ANNEE = [
    {"$group": {
        "_id": {"$year": "$date_fuite"},
        "fuites": {"$sum": 1},
        "comptes_exposes": {"$sum": "$comptes_exposes"},
        "fuites_identite": {"$sum": {"$cond": ["$expose_identite", 1, 0]}},
    }},
    {"$sort": {"_id": 1}},
    {"$project": {"_id": 0, "annee": "$_id", "fuites": 1, "comptes_exposes": 1, "fuites_identite": 1}},
]

# Agrégation 2 : les types de données les plus souvent exposés. $unwind fait un document
# par élément du tableau types_donnees, puis $group les compte.
TYPES_EXPOSES = [
    {"$unwind": "$types_donnees"},
    {"$group": {"_id": "$types_donnees", "fuites": {"$sum": 1}, "comptes_exposes": {"$sum": "$comptes_exposes"}}},
    {"$sort": {"fuites": -1, "_id": 1}},
    {"$limit": 10},
    {"$project": {"_id": 0, "type_donnees": "$_id", "fuites": 1, "comptes_exposes": 1}},
]


def client(uri: str = config.MONGO_URI, delai_ms: int = 3000):
    """Client pymongo avec un délai court : on ne veut pas attendre 30 s si Mongo est éteint."""
    from pymongo import MongoClient

    return MongoClient(uri, serverSelectionTimeoutMS=delai_ms)


def disponible(uri: str = config.MONGO_URI) -> bool:
    """Vrai si MongoDB répond (docker compose up -d mongo)."""
    try:
        connexion = client(uri, delai_ms=2000)
    except Exception:  # noqa: BLE001 : pymongo absent ou URI invalide
        return False
    try:
        connexion.admin.command("ping")
        return True
    except Exception:  # noqa: BLE001
        return False
    finally:
        connexion.close()


def _date(valeur) -> datetime | None:
    """« 2020-03-22 » ou une date -> datetime (MongoDB n'a pas de type date seule); vide -> None."""
    if valeur is None or pd.isna(valeur):
        return None
    return datetime.fromisoformat(str(valeur)[:10])


def en_documents(fuites: pd.DataFrame) -> list[dict]:
    """Une ligne du DataFrame des fuites -> un document MongoDB.

    Le nom de la fuite sert de clé (_id) : MongoDB refuse deux documents avec le même nom.
    """
    documents = []
    # Le nom est la clé : une fuite en double ferait échouer insert_many à mi-chemin.
    for ligne in fuites.drop_duplicates("nom").to_dict("records"):
        types = [t for t in str(ligne.get("types_donnees") or "").split(";") if t]
        documents.append({
            "_id": ligne["nom"],
            "date_fuite": _date(ligne.get("date_fuite")),
            "date_ajout": _date(ligne.get("date_ajout")),
            "comptes_exposes": int(ligne["comptes_exposes"]),
            "types_donnees": types,
            "expose_identite": bool(ligne["expose_identite"]),
        })
    return documents


def charger(collection, fuites: pd.DataFrame) -> int:
    """Remplace le contenu de la collection par le catalogue reçu, puis crée les index.

    Le catalogue de l'API est complet à chaque collecte : on vide la collection et on
    réinsère tout (insert_many), ce qui retire aussi une fuite qui aurait quitté le catalogue.
    """
    documents = en_documents(fuites)
    collection.delete_many({})
    if documents:
        collection.insert_many(documents, ordered=False)
    collection.create_index("date_fuite")
    collection.create_index("types_donnees")
    return len(documents)


def interroger(collection) -> dict[str, pd.DataFrame]:
    """find() pour les plus grosses fuites d'identité, puis les deux agrégations."""
    curseur = (collection.find({"expose_identite": True},
                               {"_id": 1, "date_fuite": 1, "comptes_exposes": 1})
               .sort("comptes_exposes", -1).limit(5))
    plus_grosses = pd.DataFrame([{"fuite": d["_id"],
                                  "date_fuite": d["date_fuite"].date().isoformat() if d.get("date_fuite") else None,
                                  "comptes_exposes": d["comptes_exposes"]} for d in curseur],
                                columns=["fuite", "date_fuite", "comptes_exposes"])
    return {
        "plus_grosses_identite": plus_grosses,
        "par_annee": pd.DataFrame(list(collection.aggregate(PAR_ANNEE))).reindex(
            columns=["annee", "fuites", "fuites_identite", "comptes_exposes"]),
        "types_exposes": pd.DataFrame(list(collection.aggregate(TYPES_EXPOSES))).reindex(
            columns=["type_donnees", "fuites", "comptes_exposes"]),
    }


def collecter(fuites: pd.DataFrame, uri: str = config.MONGO_URI,
              collection=None) -> tuple[dict[str, pd.DataFrame], dict]:
    """Enregistre les fuites dans MongoDB puis les collecte. Retourne (tables, bilan).

    collection : une collection déjà ouverte (les tests passent une collection mongomock).
    """
    connexion = None
    if collection is None:
        connexion = client(uri)
        collection = connexion[config.MONGO_BASE][config.MONGO_COLLECTION]
    try:
        ecrits = charger(collection, fuites)
        resultats = interroger(collection)
        bilan = {"documents": int(collection.count_documents({})), "ecrits": ecrits,
                 "types_distincts": len(collection.distinct("types_donnees")), "origine": "mongodb"}
    finally:
        if connexion is not None:
            connexion.close()
    log.info("MongoDB : %d documents, %d types de données", bilan["documents"], bilan["types_distincts"])
    return resultats, bilan


def main() -> None:
    """Point d'entrée en ligne de commande : relit les fuites collectées et les passe par MongoDB."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    chemin = config.TRAITE / "fuites.parquet"
    if not chemin.exists():
        raise SystemExit("Lancez d'abord la collecte (python mod_main.py) pour avoir les fuites.")
    if not disponible():
        raise SystemExit("MongoDB ne répond pas : lancer « docker compose up -d mongo »")
    resultats, bilan = collecter(pd.read_parquet(chemin))
    print(bilan)
    for nom, table in resultats.items():
        print(f"\n{nom}\n{table.to_string(index=False)}")


if __name__ == "__main__":
    main()
