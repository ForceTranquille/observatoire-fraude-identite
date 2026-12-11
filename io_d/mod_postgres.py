"""Source 6 : une base relationnelle PostgreSQL, les transactions par carte de crédit.

Le jeu « Credit Card Fraud Detection » (Université libre de Bruxelles, licence ODbL) contient
284 807 transactions faites en deux jours de septembre 2013 par des porteurs de cartes
européens, dont 492 frauduleuses. Pour protéger les clients, la banque n'a publié que le temps
écoulé depuis la première transaction (en secondes), le montant, la classe (1 = fraude) et
28 variables anonymisées V1 à V28.

Ici, PostgreSQL joue le rôle du système transactionnel de la banque : on y charge le fichier
une fois (COPY), puis la collecte se fait comme sur une vraie base, avec des requêtes SQL.

    docker compose up -d postgres
    python -m io_d.mod_postgres                         # charge (si besoin) puis interroge
    python -m io_d.mod_postgres --csv CHEMIN\\creditcard.csv
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from utils import mod_config as config

log = logging.getLogger(__name__)

ECHANTILLON = config.ECHANTILLON / "transactions_echantillon.csv"
COLONNES_V = [f"v{i}" for i in range(1, 29)]

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS transactions (
    id       BIGSERIAL PRIMARY KEY,
    seconde  DOUBLE PRECISION NOT NULL CHECK (seconde >= 0),
    {", ".join(f"{v} DOUBLE PRECISION" for v in COLONNES_V)},
    montant  NUMERIC(10, 2) NOT NULL CHECK (montant >= 0),
    classe   SMALLINT NOT NULL CHECK (classe IN (0, 1))
);
CREATE INDEX IF NOT EXISTS transactions_classe ON transactions (classe);
CREATE TABLE IF NOT EXISTS chargement (
    fichier    TEXT PRIMARY KEY,
    octets     BIGINT NOT NULL,
    lignes     INTEGER NOT NULL,
    charge_le  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE chargement ADD COLUMN IF NOT EXISTS modifie_ns BIGINT;
"""

# Les requêtes de collecte. La table ne contient que des nombres : c'est le SQL qui en tire
# les tendances (taux de fraude par heure, par tranche de montant).
REQUETES = {
    "resume": """
        SELECT count(*)                                              AS transactions,
               coalesce(sum(classe), 0)                              AS fraudes,
               round(100.0 * avg(classe), 3)                         AS taux_fraude,
               round(avg(montant) FILTER (WHERE classe = 1), 2)      AS montant_moyen_fraude,
               round(avg(montant) FILTER (WHERE classe = 0), 2)      AS montant_moyen_normal,
               coalesce(sum(montant) FILTER (WHERE classe = 1), 0)   AS montant_fraudes,
               round((max(seconde) / 3600)::numeric, 1)              AS heures_couvertes
        FROM transactions""",
    # seconde = temps écoulé depuis la première transaction. L'heure n'est donc pas l'heure
    # de l'horloge mais l'heure relative, ramenée sur une journée de 24 h.
    "par_heure": """
        SELECT (floor(seconde / 3600)::int % 24)    AS heure,
               count(*)                             AS transactions,
               sum(classe)                          AS fraudes,
               round(100.0 * avg(classe), 3)        AS taux_fraude
        FROM transactions
        GROUP BY 1
        ORDER BY 1""",
    "par_montant": """
        SELECT tranche, transactions, fraudes, taux_fraude
        FROM (
            SELECT CASE WHEN montant < 10  THEN 1 WHEN montant < 50  THEN 2
                        WHEN montant < 100 THEN 3 WHEN montant < 500 THEN 4 ELSE 5 END AS ordre,
                   CASE WHEN montant < 10  THEN 'moins de 10'  WHEN montant < 50  THEN '10 à 50'
                        WHEN montant < 100 THEN '50 à 100'     WHEN montant < 500 THEN '100 à 500'
                        ELSE '500 et plus' END                  AS tranche,
                   count(*)                                     AS transactions,
                   sum(classe)                                  AS fraudes,
                   round(100.0 * avg(classe), 3)                AS taux_fraude
            FROM transactions
            GROUP BY 1, 2
        ) t
        ORDER BY ordre""",
}


def connecter(dsn: str = config.POSTGRES_DSN, delai: int = 5):
    """Ouvre une connexion psycopg (le pilote PostgreSQL pour Python)."""
    import psycopg

    return psycopg.connect(dsn, connect_timeout=delai)


def disponible(dsn: str = config.POSTGRES_DSN) -> bool:
    """Vrai si PostgreSQL répond (docker compose up -d postgres)."""
    try:
        with connecter(dsn, delai=3) as connexion:
            connexion.execute("SELECT 1")
        return True
    except Exception as erreur:  # noqa: BLE001 : pilote absent, serveur éteint, mauvais mot de passe...
        # Le journal technique (--detail) dit pourquoi : utile si un autre PostgreSQL occupe le port.
        log.info("PostgreSQL injoignable : %s", erreur)
        return False


def fichier_source() -> tuple[Path, str]:
    """Le fichier complet s'il est dans donnees/raw, sinon l'échantillon du dépôt."""
    if config.TRANSACTIONS_CSV.exists():
        return config.TRANSACTIONS_CSV, "fichier_complet"
    return ECHANTILLON, "echantillon"


def charger(connexion, chemin: Path) -> int:
    """Crée les tables et y copie le CSV. Ne refait rien si ce fichier est déjà chargé."""
    chemin = Path(chemin)
    # Le fichier est reconnu à son nom, sa taille et sa date de modification.
    infos = chemin.stat()
    octets, modifie = infos.st_size, infos.st_mtime_ns
    with connexion.cursor() as curseur:
        curseur.execute(SCHEMA)
        curseur.execute("SELECT octets, modifie_ns, lignes FROM chargement WHERE fichier = %s", (chemin.name,))
        deja = curseur.fetchone()
        curseur.execute("SELECT count(*) FROM transactions")
        presentes = curseur.fetchone()[0]
        if deja and deja[0] == octets and deja[1] == modifie and deja[2] == presentes:
            log.info("PostgreSQL : %s déjà chargé (%d lignes)", chemin.name, presentes)
            return presentes

        # Un autre fichier (ou un chargement interrompu) : on repart d'une table vide.
        curseur.execute("TRUNCATE transactions RESTART IDENTITY")
        curseur.execute("DELETE FROM chargement")
        colonnes = ", ".join(["seconde", *COLONNES_V, "montant", "classe"])
        with curseur.copy(f"COPY transactions ({colonnes}) FROM STDIN WITH (FORMAT csv, HEADER true)") as copie:
            with open(chemin, "rb") as fichier:
                while bloc := fichier.read(1 << 20):
                    copie.write(bloc)
        curseur.execute("SELECT count(*) FROM transactions")
        lignes = curseur.fetchone()[0]
        curseur.execute("INSERT INTO chargement (fichier, octets, modifie_ns, lignes) VALUES (%s, %s, %s, %s)",
                        (chemin.name, octets, modifie, lignes))
    connexion.commit()
    log.info("PostgreSQL : %d transactions copiées depuis %s", lignes, chemin.name)
    return lignes


def interroger(connexion) -> dict[str, pd.DataFrame]:
    """Exécute les requêtes de collecte et retourne un DataFrame par requête."""
    resultats = {}
    with connexion.cursor() as curseur:
        for nom, sql in REQUETES.items():
            curseur.execute(sql)
            colonnes = [c.name for c in curseur.description]
            table = pd.DataFrame(curseur.fetchall(), columns=colonnes)
            # NUMERIC arrive en Decimal : en float pour pandas, Parquet et les graphiques.
            resultats[nom] = table.apply(lambda c: pd.to_numeric(c) if c.name != "tranche" else c)
    return resultats


def collecter(chemin: Path | None = None, dsn: str = config.POSTGRES_DSN) -> tuple[dict[str, pd.DataFrame], dict]:
    """Charge le fichier dans PostgreSQL au besoin, puis le collecte en SQL."""
    if chemin is None:
        chemin, origine = fichier_source()
    else:
        origine = "echantillon" if Path(chemin).resolve() == ECHANTILLON.resolve() else "fichier_complet"
    with connecter(dsn) as connexion:
        charger(connexion, chemin)
        resultats = interroger(connexion)
    resume = resultats["resume"].iloc[0]
    bilan = {"transactions": int(resume["transactions"]), "fraudes": int(resume["fraudes"]),
             "taux_fraude": float(resume["taux_fraude"]), "montant_fraudes": float(resume["montant_fraudes"]),
             "origine": origine}
    return resultats, bilan


def main() -> None:
    """Point d'entrée en ligne de commande."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("--csv", type=Path, help="creditcard.csv (sinon donnees/raw/ ou l'échantillon)")
    args = parseur.parse_args()
    if not disponible():
        raise SystemExit("PostgreSQL ne répond pas : lancer « docker compose up -d postgres »")
    resultats, bilan = collecter(args.csv)
    print(bilan)
    for nom, table in resultats.items():
        print(f"\n{nom}\n{table.to_string(index=False)}")


if __name__ == "__main__":
    main()
