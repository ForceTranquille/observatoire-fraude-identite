# Observatoire de la fraude et du vol d'identité

Pipeline de collecte de données sur la fraude et le vol d'identité au Canada : fichier, API, scraping, DataFrames, Kafka sur Docker, AWS (S3, Glue, Athena), SQL et GitHub Actions avec CML.

Travail pratique du cours 420-C71-BB, Collecte de données, Collège de Bois-de-Boulogne (professeur Hafed Benteftifa).
Auteur : Rabi

---

## Le domaine et le besoin en données

Le Centre antifraude du Canada reçoit des dizaines de milliers de signalements par année, et une bonne partie concerne l'identité : quelqu'un a utilisé le nom d'une personne pour ouvrir un compte, a obtenu ses renseignements personnels ou l'a piégée par hameçonnage.

Pour dresser un portrait de la situation au Québec et au Canada, il faut :

- chaque signalement, avec sa catégorie, la méthode utilisée, l'âge de la victime, la province et la perte;
- les infractions d'identité déclarées par la police, sur plusieurs années;
- les fuites de données récentes et les types de renseignements exposés;
- la liste des stratagèmes connus et les alertes publiées par les autorités.

## Les sources, toutes réelles et publiques

| Type de collecte | Source | Contenu |
|---|---|---|
| Fichier | [Données de déclaration du Centre antifraude du Canada](https://ouvert.canada.ca/data/fr/dataset/6a09c998-cddb-4a22-beff-4dca67ab892f) (GRC, Licence du gouvernement ouvert) | 350 361 signalements, de janvier 2021 à septembre 2025. L'URL du CSV est trouvée par l'API CKAN du portail |
| API | [Statistique Canada, tableau 35-10-0177](https://www150.statcan.gc.ca/t1/tbl1/fr/tv.action?pid=3510017701), Web Data Service | Vol d'identité et fraude à l'identité déclarés par la police, 2011 à 2025 : Canada, Québec, Montréal, quatre autres villes du Québec et les provinces de l'Atlantique |
| API | [Have I Been Pwned](https://haveibeenpwned.com/PwnedWebsites), catalogue public des fuites | 1 000 fuites vérifiées : date, comptes exposés, types de données volées |
| Scraping | [Centre antifraude du Canada](https://antifraudcentre-centreantifraude.ca/index-fra.htm) | Index A-Z des fraudes (81 fiches) et rubrique des nouvelles (57 communiqués) |

Le scraper lit le `robots.txt` avant chaque page et attend deux secondes entre deux requêtes vers le même site. Le site du Centre antifraude n'a pas de `robots.txt` (erreur 404), donc aucune règle ne l'interdit. Pour les fuites de données, on lit seulement le catalogue : aucune recherche par adresse courriel n'est faite.

## Le workflow

![Workflow du pipeline](docs/figures/00_workflow.png)

1. **Collecte** (`src/fraude/collecte/`) : un module par source, une session HTTP commune (user-agent clair, reprises automatiques) et une copie brute de chaque réponse dans `data/brut/`.
2. **Nettoyage** (`src/fraude/nettoyage.py`) : montants en texte convertis en nombres, tranches d'âge corrigées, valeurs inconnues uniformisées, provinces traduites.
3. **DataFrames** : chaque table est enregistrée en Parquet dans `data/traite/`.
4. **Représentation** (`src/fraude/visualisation.py`) : graphiques dans `docs/figures/`.
5. **Kafka** (`src/fraude/streaming/`, `docker-compose.yml`) : `producer.py` publie les signalements et la dernière fuite, `consumer.py` s'abonne aux topics, tient des compteurs, publie des alertes et écrit des lots JSON prêts pour S3.
6. **AWS** (`aws/`) : buckets `observatoire-fraude-identite-input` et `observatoire-fraude-identite-output`, base Glue `c71_glue_db`, crawler `c71-s3-crawler`, workflow `c71-glue-workflow`, requêtes Athena.
7. **SQL local** (`src/fraude/sql_local.py`) : les mêmes analyses dans SQLite, sans compte AWS.
8. **Chaîne CI** (`.github/workflows/`) : `ci.yaml` lance ruff, les tests et `main.py` avec un vrai Kafka à chaque envoi de code, puis dépose les résultats des tests en artefact. `release.yaml` publie une version (Release) avec le livrable quand je pousse une étiquette `v1.0.0`. Les versions sont décrites dans [CHANGELOG.md](CHANGELOG.md). `cml.yaml` relance la collecte à chaque push de code sur `main` et chaque lundi, publie le rapport CML en commentaire (notification) et dépose les données, graphiques et rapports dans un artefact téléchargeable, `livrable-collecte-N` (sortie). Les six étapes sont détaillées dans le [dossier de conception](docs/dossier_conception.md#7-chaîne-dintégration-continue).

## Conception (UML 2)

Sept diagrammes UML 2 dans [`docs/uml/`](docs/uml/README.md) : cas d'utilisation, classes, séquence, activité, composants, déploiement et états. GitHub les affiche directement; les images PNG servent à la présentation.

![Déploiement](docs/uml/06_deploiement.png)

## Ce que montrent les données

Chiffres de la collecte du 6 décembre 2026. Ils sont mis à jour chaque semaine dans [`rapports/report.md`](rapports/report.md).

- **350 361 signalements** au Centre antifraude, dont **145 151 atteintes à l'identité** (41 %). Le nombre de signalements a baissé de plus de moitié entre 2021 et 2024, mais la part de l'identité reste autour de 40 %.
- **Le Québec signale presque autant que l'Ontario** : 42 543 atteintes à l'identité contre 43 354, avec une population bien plus petite. Les chiffres de la police vont dans le même sens. En 2025, la fraude à l'identité atteint 60,5 cas pour 100 000 habitants au Québec et 75,0 à Montréal, contre 53,4 au Canada.
- **Les 30 à 39 ans sont les plus visés** par la fraude à l'identité, pas les aînés.
- **474 des 1 000 fuites vérifiées** exposent des données qui servent au vol d'identité (date de naissance, adresse, pièce d'identité, données bancaires).

L'analyse complète est dans [`docs/rapport.md`](docs/rapport.md), la conception dans [`docs/dossier_conception.md`](docs/dossier_conception.md) et la présentation dans [`docs/presentation.pptx`](docs/presentation.pptx).

## Lancer le projet

Pour travailler sur Windows et pousser avec GitHub Desktop, le guide pas à pas est dans [`docs/travailler_en_local.md`](docs/travailler_en_local.md), avec un plan B dans la console AWS si Python est bloqué dans le compte du labo.

```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt

python main.py                  # toute la chaîne : collecte, graphiques, SQL, Kafka, S3, Glue, Athena, rapport
python main.py --echantillon    # démo rapide avec les 3 000 vrais signalements de data/echantillon/
python -m pytest -q             # tests
```

### Kafka avec Docker

```bash
docker compose up -d kafka
docker compose run --rm producer        # publie 5 000 signalements
docker compose run --rm consumer        # s'abonne, compte et publie les alertes
docker exec -it kafka /opt/kafka/bin/kafka-console-consumer.sh --topic fraude.alertes --from-beginning --bootstrap-server localhost:9092
```

Le cours présente Kafka avec Zookeeper. Les versions récentes fonctionnent sans lui (mode KRaft), et c'est ce que fait le `docker-compose.yml`. Le principe ne change pas : producteurs, broker, topics, consommateurs abonnés.

### AWS

```bash
python aws/envoyer_s3.py                 # buckets -input et -output : raw/, curated/, flux/, scripts/
python aws/glue_catalogue.py --lancer    # job c71-etl-job (script Glue), puis crawler c71-s3-crawler
python aws/athena_executer.py            # requêtes Athena, puis relecture du CSV de sortie -> rapports/athena/
```

Les identifiants viennent de `aws configure` ou des variables d'environnement, jamais du code. Les buckets sont créés privés, versionnés et refusent les connexions sans TLS. Le crawler utilise le rôle `CapstoneGlueRole` du labo.

## Structure

```
├── main.py                point d'entrée : lance toute la chaîne en 8 étapes -> sortie.txt
├── CHANGELOG.md           journal des versions (étiquettes Git v0.1.0 à v1.0.0)
├── docs/uml/              7 diagrammes UML 2 (Mermaid et PNG)
├── src/fraude/
│   ├── collecte/          fichier_cafc, api_statcan, api_fuites, scraping_cafc, http
│   ├── streaming/         producer.py, consumer.py (Kafka)
│   ├── modeles.py         objets métier (dataclasses, namedtuples)
│   ├── nettoyage.py       nettoyage et variables dérivées
│   ├── pipeline.py        orchestration de la collecte
│   ├── visualisation.py   graphiques
│   ├── affichage.py       console : étapes OK/WARN/ERR et tableaux (rich)
│   ├── services.py        vérifie si Kafka et AWS sont joignables
│   ├── sql_local.py       requêtes SQL dans SQLite
│   └── rapport_cml.py     rapport publié par CML
├── aws/                   envoyer_s3.py, glue_job_etl.py, glue_catalogue.py, athena_executer.py, athena_requetes.sql
├── data/echantillon/      3 000 vrais signalements et le catalogue des fuites (démo, tests)
├── data/reference/        instantané StatCan, au cas où l'API ne répond pas
├── docs/                  dossier de conception, rapport, présentation, figures, schéma
├── rapports/              bilan de collecte, résultats SQL, rapport CML
├── tests/                 tests (nettoyage, scraping, Kafka, S3 et Glue simulés, affichage, services)
├── docker-compose.yml     Kafka + producer + consumer
└── .github/workflows/     ci.yaml, cml.yaml et release.yaml
```

## Éthique et limites

- Aucune donnée personnelle : le Centre antifraude publie des signalements anonymisés, et le catalogue des fuites ne contient aucune adresse.
- Ce sont des fraudes signalées. Beaucoup de victimes ne signalent rien, donc la baisse depuis 2021 ne veut pas forcément dire qu'il y a moins de fraudes.
- Le Centre antifraude n'inscrit aucun montant perdu pour les fraudes d'identité. On ne peut pas mesurer leur coût avec ce fichier.

## Licences des données

- Centre antifraude du Canada : [Licence du gouvernement ouvert – Canada](https://ouvert.canada.ca/fr/licence-du-gouvernement-ouvert-canada)
- Statistique Canada : [Licence ouverte de Statistique Canada](https://www.statcan.gc.ca/fr/reference/licence)
- Have I Been Pwned : [Creative Commons Attribution 4.0](https://haveibeenpwned.com/API/v3#License)
