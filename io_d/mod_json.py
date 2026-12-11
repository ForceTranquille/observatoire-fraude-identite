"""Source 5 : un fichier JSON, la population de chaque province (Statistique Canada).

Le Centre antifraude donne des nombres de signalements. L'Ontario en a le plus, mais c'est
aussi la province la plus peuplée. Pour comparer les provinces entre elles, il faut un
taux : les atteintes à l'identité pour 100 000 habitants. La population vient d'un fichier
JSON qu'on lit avec le module json, comme dans la pratique sur le parsing JSON du cours.

    python -m io_d.mod_json               # lit le fichier et affiche les taux
    python -m io_d.mod_json --actualiser  # refait le fichier avec l'API de Statistique Canada
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from utils import mod_config as config

log = logging.getLogger(__name__)

def lire(chemin: Path = config.POPULATION_JSON) -> tuple[pd.DataFrame, dict]:
    """Lit le fichier JSON et retourne (une ligne par province, la description de la source).

    Le fichier est vérifié avant d'être utilisé : les 13 provinces et territoires doivent y être,
    chacun avec une population positive, et leur somme doit donner le total du Canada.
    """
    document = json.loads(Path(chemin).read_text(encoding="utf-8"))
    for cle in ("source", "canada", "provinces"):
        if cle not in document:
            raise ValueError(f"{Path(chemin).name} : la clé « {cle} » manque")

    provinces = pd.DataFrame(document["provinces"])
    if len(provinces) != 13 or provinces["nom"].duplicated().any():
        raise ValueError(f"{Path(chemin).name} : 13 provinces et territoires attendus, {len(provinces)} trouvés")
    if (provinces["population"] <= 0).any():
        raise ValueError(f"{Path(chemin).name} : une population est nulle ou négative")
    total = int(provinces["population"].sum())
    if total != document["canada"]["population"]:
        raise ValueError(f"{Path(chemin).name} : la somme des provinces ({total}) ne donne pas "
                         f"le total du Canada ({document['canada']['population']})")

    provinces = provinces[["nom", "population"]].rename(columns={"nom": "province"})
    return provinces.sort_values("population", ascending=False).reset_index(drop=True), document["source"]


def annees_couvertes(signalements: pd.DataFrame) -> float:
    """Durée couverte par les signalements, en années (2021-01-02 au 2025-09-29 : 4,74 ans)."""
    dates = pd.to_datetime(signalements["date_recue"])
    return max((dates.max() - dates.min()).days + 1, 1) / 365.25


def taux_par_province(signalements: pd.DataFrame, population: pd.DataFrame) -> pd.DataFrame:
    """Atteintes à l'identité par province : le nombre total et le taux annuel pour 100 000 habitants.

    Le fichier couvre près de cinq ans. On divise donc le total par la durée couverte pour avoir
    un taux par année, comparable aux taux de la police (Statistique Canada, source 2).
    Les signalements sans province connue n'entrent dans aucune ligne.
    """
    identite = signalements[signalements["atteinte_identite"]]
    comptes = identite.groupby("province").size().rename("atteintes_identite")
    table = population.merge(comptes, left_on="province", right_index=True, how="left")
    table["atteintes_identite"] = table["atteintes_identite"].fillna(0).astype(int)
    par_an = table["atteintes_identite"] / annees_couvertes(signalements)
    table["taux_annuel_100k"] = (par_an / table["population"] * 100_000).round(1)
    return table.sort_values("taux_annuel_100k", ascending=False).reset_index(drop=True)


def collecter(signalements: pd.DataFrame, chemin: Path = config.POPULATION_JSON) -> tuple[pd.DataFrame, dict]:
    """Lit le JSON et calcule les taux. Retourne (table des taux, bilan de la source)."""
    population, source = lire(chemin)
    taux = taux_par_province(signalements, population)
    identite = signalements["atteinte_identite"]
    sans_province = identite & ~signalements["province"].isin(population["province"])
    bilan = {"provinces": int(len(population)), "population": int(population["population"].sum()),
             "periode": source["periode"], "tableau": source["tableau"], "origine": "fichier_json",
             "annees_signalements": round(annees_couvertes(signalements), 2),
             "atteintes_sans_province": int(sans_province.sum())}
    log.info("Population : %d provinces, %s habitants au %s", len(population), bilan["population"],
             source["periode"])
    return taux, bilan


def actualiser(chemin: Path = config.POPULATION_JSON) -> dict:
    """Redemande à l'API de Statistique Canada la dernière population de chaque vecteur du fichier."""
    from utils import mod_utilitaire as http

    document = json.loads(Path(chemin).read_text(encoding="utf-8"))
    vecteurs = [document["canada"]["vecteur"]] + [p["vecteur"] for p in document["provinces"]]
    reponse = http.post(f"{config.STATCAN_WDS}/getDataFromVectorsAndLatestNPeriods",
                        data=json.dumps([{"vectorId": v, "latestN": 1} for v in vecteurs]),
                        headers={"Content-Type": "application/json"})
    valeurs, periodes = {}, set()
    for item in reponse.json():
        if item.get("status") != "SUCCESS":
            raise RuntimeError(f"Statistique Canada a refusé un vecteur : {item}")
        point = item["object"]["vectorDataPoint"][-1]
        valeurs[item["object"]["vectorId"]] = int(point["value"])
        periodes.add(point["refPer"])
    if len(periodes) != 1:
        raise RuntimeError(f"Périodes différentes selon les provinces : {sorted(periodes)}")

    document["canada"]["population"] = valeurs[document["canada"]["vecteur"]]
    for province in document["provinces"]:
        province["population"] = valeurs[province["vecteur"]]
    document["source"]["periode"] = periodes.pop()
    document["source"]["obtenu_par"] = "API WDS, getDataFromVectorsAndLatestNPeriods"
    Path(chemin).write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lire(chemin)  # le nouveau fichier doit passer les mêmes vérifications
    return document["source"]


def main() -> None:
    """Point d'entrée en ligne de commande."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("--actualiser", action="store_true", help="refait le fichier avec l'API de StatCan")
    if parseur.parse_args().actualiser:
        source = actualiser()
        print(f"Fichier mis à jour : population au {source['periode']}")
    chemin = config.TRAITE / "signalements.parquet"
    if not chemin.exists():
        raise SystemExit("Lancez d'abord la collecte (python mod_main.py) pour avoir les signalements.")
    taux, _bilan = collecter(pd.read_parquet(chemin))
    print(taux.to_string(index=False))


if __name__ == "__main__":
    main()
