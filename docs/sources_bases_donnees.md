# Collecte à partir d'un fichier JSON, d'une base relationnelle et de MongoDB

Les quatre premières sources du projet arrivent par un fichier CSV, deux API et du scraping. Les trois sources ajoutées couvrent les autres façons de collecter vues dans le cours : un fichier JSON, une base de données relationnelle (PostgreSQL) et une base NoSQL (MongoDB). Toutes les trois apportent de vraies données sur la fraude.

| # | Type | Données | Module | Ce qu'on en tire |
|---|---|---|---|---|
| 5 | Fichier JSON | Population par province, Statistique Canada (tableau 17-10-0009-01, au 1er juillet 2025) | `io_d/mod_json.py` | Les atteintes à l'identité **pour 100 000 habitants**, pour comparer les provinces entre elles |
| 6 | Base relationnelle | 284 807 transactions par carte de crédit, dont 492 frauduleuses (Université libre de Bruxelles, licence ODbL) | `io_d/mod_postgres.py` | Taux de fraude, montants, heures et tranches de montant, en SQL |
| 7 | Base NoSQL | Le catalogue des fuites de données (source 3), en documents | `io_d/mod_mongo.py` | Les types de données les plus exposés et les fuites par année, par agrégation |

## 5. Le fichier JSON de la population

Le Centre antifraude donne des nombres de signalements. L'Ontario en a le plus, mais c'est aussi la province la plus peuplée. Pour comparer, il faut diviser par la population.

Le fichier `donnees/reference/population_provinces.json` contient la population de chaque province et territoire. Elle vient de l'API de Statistique Canada, à raison d'un vecteur par province, et le fichier décrit sa source :

```json
{
  "source": { "organisme": "Statistique Canada", "tableau": "17-10-0009-01", "periode": "2025-07-01", ... },
  "canada": { "vecteur": 1, "population": 41608982 },
  "provinces": [ { "nom": "Québec", "vecteur": 11, "population": 9051022 }, ... ]
}
```

`mod_json.lire()` lit le fichier avec le module `json`, comme dans la pratique sur le parsing JSON du cours. Il le vérifie avant de s'en servir : les clés attendues doivent être présentes, il faut 13 provinces et territoires, chacun avec une population positive, et leur somme doit donner le total du Canada. Un fichier abîmé est refusé avec un message clair au lieu de fausser les taux.

Le taux est calculé **par an** : les signalements couvrent près de cinq ans (janvier 2021 à septembre 2025), donc on divise le total par la durée couverte avant de le rapporter à 100 000 habitants. On peut ainsi le comparer aux taux de la police (source 2). Les atteintes sans province connue sont comptées à part. En mode `--echantillon`, les taux ne portent que sur 3 000 signalements et servent seulement à la démonstration.

Pour reprendre la population la plus récente :

```powershell
.\.venv\Scripts\python.exe -m io_d.mod_json --actualiser
```

## 6. PostgreSQL : les transactions par carte de crédit

**Les données.** En septembre 2013, une banque européenne a publié deux jours de transactions par carte : 284 807 transactions, dont 492 fraudes (0,17 %). Pour protéger les clients, elle n'a gardé que le temps écoulé depuis la première transaction (en secondes), le montant, la classe (1 = fraude) et 28 variables anonymisées, V1 à V28. C'est le fichier `creditcard.csv` du cours (dossier `prog_data`).

**Le rôle de PostgreSQL.** La base joue le système transactionnel de la banque. On y charge le fichier une seule fois avec `COPY`, la commande de chargement en masse de PostgreSQL. Ça prend quelques secondes. La collecte se fait ensuite comme sur une vraie base, en SQL :

- **la vue d'ensemble** : nombre de transactions et de fraudes, taux de fraude, montant moyen d'une fraude et d'une transaction normale ;
- **le taux de fraude par heure** : il monte à 1,7 % la 3e heure de la journée, contre 0,17 % en moyenne ;
- **le taux de fraude par tranche de montant** : les petits montants (moins de 10) et les gros (500 et plus) sont les plus touchés.

La table `transactions` a ses contraintes (`CHECK` sur la classe et le montant) et un index sur la classe. Une table `chargement` garde la trace du fichier chargé (nom, taille, date de modification) : relancer le pipeline ne recharge rien si le fichier n'a pas changé.

**Attention à l'heure.** Le fichier ne donne que les secondes écoulées depuis la première transaction. « 2 h » veut donc dire la 3e heure de chaque période de 24 h comptée à partir de cette transaction, pas 2 h du matin.

**Le fichier complet ou l'échantillon.** `creditcard.csv` pèse 150 Mo : il ne va pas dans Git. Pour travailler avec le fichier complet, on le copie une fois dans `donnees\raw\` :

```powershell
Copy-Item "..\prog_data\creditcard.csv" donnees\raw\
```

Sans lui, le pipeline charge `donnees/echantillon/transactions_echantillon.csv`. Ce sont 3 000 vraies transactions : les 492 fraudes et 2 508 transactions normales tirées au hasard. C'est ce que fait la CI sur GitHub. Dans l'échantillon, les fraudes sont donc surreprésentées (16 % au lieu de 0,17 %), et la console le signale.

## 7. MongoDB : les fuites de données en documents

Une fuite n'a pas une forme fixe. La liste des types de données exposés (courriels, mots de passe, numéros de téléphone…) change d'une fuite à l'autre. Dans une table, on la range dans une chaîne `a;b;c`. Dans MongoDB, chaque fuite devient un document qui garde cette liste sous forme de tableau :

```json
{ "_id": "123RF", "date_fuite": "2020-03-22", "comptes_exposes": 8661578,
  "types_donnees": ["Email addresses", "Names", "Passwords", "Phone numbers", ...], "expose_identite": true }
```

Le pipeline enregistre le catalogue collecté par l'API (source 3) avec `insert_many`, après avoir vidé la collection : à chaque collecte, la collection reflète exactement le catalogue. Il crée deux index, sur la date et sur les types de données. Puis il relit la collection de trois façons :

- **`find()`** avec un filtre et une projection : les 5 plus grosses fuites qui touchent l'identité ;
- **une agrégation `$group` par année** : le nombre de fuites, combien touchent l'identité et les comptes exposés ;
- **une agrégation `$unwind` puis `$group`** : `$unwind` fait un document par élément du tableau `types_donnees`, ce qui permet de compter les types de données les plus exposés. C'est le genre de requête qui montre l'intérêt de MongoDB : en SQL, il faudrait d'abord découper la chaîne.

## Lancer

Docker Desktop doit être démarré.

```powershell
docker compose up -d postgres mongo       # PostgreSQL sur 127.0.0.1:5433, MongoDB sur 127.0.0.1:27017
.\.venv\Scripts\python.exe mod_main.py    # l'étape [4/10] collecte les deux bases
```

On peut aussi lancer une base seule : `python -m io_d.mod_postgres` ou `python -m io_d.mod_mongo`.

Le port 5433 évite un conflit avec un PostgreSQL déjà installé sur le PC. Les identifiants de la base (`observatoire` / `observatoire`) ne servent qu'en local : les ports ne sont ouverts que sur 127.0.0.1. Pour se brancher ailleurs, on définit `POSTGRES_DSN` et `MONGO_URI`.

Si une base ne tourne pas, l'étape affiche un avertissement jaune et le reste du pipeline continue, comme pour Kafka. Avec `--sans-bases`, l'étape est sautée.

## Dans Airflow

La tâche `bases_donnees` du DAG `pipeline_fraude_identite` appelle le même code (`utils/mod_bases.py`) juste après la collecte, en parallèle des graphiques et du SQL local. Une base éteinte n'arrête pas la tâche : elle finit en succès et son journal dit quelle base a été sautée (contrairement à Kafka et AWS, qui ont leur propre tâche de vérification et passent en « skipped »). Dans Docker, Airflow joint les bases par leur nom de service (`postgres:5432`, `mongo:27017`). Le paramètre `sans_bases` permet de la sauter au déclenchement.

## Tests

`tests/test_sources_bd.py` vérifie :
- le fichier JSON, y compris le refus d'un fichier dont la somme ne tombe pas juste ;
- le calcul des taux ;
- MongoDB avec `mongomock`, une base MongoDB en mémoire : documents, agrégations, et un rechargement qui ne crée pas de doublons ;
- le comportement quand les bases sont éteintes.

Les tests de PostgreSQL tournent contre un vrai serveur quand `POSTGRES_DSN_TESTS` est défini. Ils vident la table : ils refusent donc de tourner sur la base de travail (`POSTGRES_DSN`). La CI leur donne une base à part, `tests`, dans le conteneur.
