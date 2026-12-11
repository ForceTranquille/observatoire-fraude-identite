# Observatoire de la fraude et du vol d'identité

Pipeline de collecte de données sur la fraude et le vol d'identité au Canada : fichiers CSV et JSON, API, scraping, bases PostgreSQL et MongoDB, DataFrames, Kafka sur Docker, Airflow, AWS (S3, Glue, Athena), SQL et GitHub Actions avec CML.

**Site du projet** : [forcetranquille.github.io/observatoire-fraude-identite](https://forcetranquille.github.io/observatoire-fraude-identite/) : le tableau de bord de la collecte, le rapport, la documentation et les rapports de la dernière exécution, mis à jour par GitHub Actions après chaque collecte.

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
| Fichier JSON | [Statistique Canada, tableau 17-10-0009-01](https://www150.statcan.gc.ca/t1/tbl1/fr/tv.action?pid=1710000901) | Population des 13 provinces et territoires au 1er juillet 2025, pour des taux d'atteintes pour 100 000 habitants |
| Base relationnelle (PostgreSQL) | [Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud) (Université libre de Bruxelles, licence ODbL) | 284 807 transactions par carte de septembre 2013, dont 492 frauduleuses, interrogées en SQL |
| Base NoSQL (MongoDB) | Le catalogue des fuites ci-dessus, enregistré en documents | Agrégations `$group` et `$unwind` : types de données les plus exposés, fuites par année |

Les trois dernières sources sont décrites dans [`docs/sources_bases_donnees.md`](docs/sources_bases_donnees.md).

## Des sources au modèle prédictif

Toutes ces sources aboutissent à **une seule table**, comme dans le schéma du cours : une ligne par signalement, 19 variables explicatives X1 … X19 et une cible y (1 si c'est une atteinte à l'identité). Le pipeline suit les tâches **T1 collecte >> T2 EDA >> T3 prétraitement >> T4 développement du modèle**. Le fournisseur de données livre la table en CSV et en JSON, découpée en 80 % d'entraînement et 20 % de test, avec un dictionnaire des variables. Le modèle f, un gradient boosting, atteint une AUC de 0,933 sur les 20 % de test, mais seulement 0,756 sans le moyen utilisé par le fraudeur, une variable biaisée par la façon dont les signalements sont saisis. Le détail, les choix et les limites sont dans [`docs/preparation_modele.md`](docs/preparation_modele.md).

Le scraper lit le `robots.txt` avant chaque page et attend deux secondes entre deux requêtes vers le même site. Le site du Centre antifraude n'a pas de `robots.txt` (erreur 404), donc aucune règle ne l'interdit. Pour les fuites de données, on lit seulement le catalogue : aucune recherche par adresse courriel n'est faite.

## Le workflow

![Workflow du pipeline](docs/figures/00_workflow.png)

1. **Collecte** (`io_d/mod_fichiers.py`, `utils/mod_api_statcan.py`, `utils/mod_api_fuites.py`, `utils/mod_scraping.py`) : un module par source, une session HTTP commune (user-agent clair, reprises automatiques) et une copie brute de chaque réponse dans `donnees/raw/`.
2. **Nettoyage** (`utils/mod_transformations.py`) : montants en texte convertis en nombres, tranches d'âge corrigées, valeurs inconnues uniformisées, provinces traduites.
3. **DataFrames** : chaque table est enregistrée en Parquet dans `donnees/processed/`.
4. **Représentation** (`utils/mod_visualisation.py`) : graphiques dans `docs/figures/`.
5. **Bases de données** (`io_d/mod_postgres.py`, `io_d/mod_mongo.py`) : les transactions sont chargées dans PostgreSQL (`COPY`) puis collectées en SQL; les fuites sont enregistrées dans MongoDB puis relues par agrégation. Le fichier JSON de la population (`io_d/mod_json.py`) est lu pendant la collecte.
6. **Kafka** (`streaming/`, `docker-compose.yml`) : `producer.py` publie les signalements et la dernière fuite, `consumer.py` s'abonne aux topics, tient des compteurs, publie des alertes et écrit des lots JSON prêts pour S3.
7. **Préparation pour un modèle** (`utils/mod_eda.py`, `utils/mod_pretraitement.py`, `io_d/mod_fournisseur.py`, `utils/mod_modele.py`) : EDA, prétraitement, jeu tabulaire X1 … XN, y en CSV et JSON découpé 80/20, puis développement du modèle f.
8. **AWS** (`aws/`) : buckets `observatoire-fraude-identite-input` et `observatoire-fraude-identite-output`, base Glue `c71_glue_db`, crawler `c71-s3-crawler`, workflow `c71-glue-workflow`, requêtes Athena.
9. **SQL local** (`io_d/mod_bd.py`) : les mêmes analyses dans SQLite, sans compte AWS.
10. **Chaîne CI** (`.github/workflows/`) : `ci.yaml` lance ruff, les tests et `mod_main.py` avec un vrai Kafka, PostgreSQL et MongoDB à chaque envoi de code, puis dépose les résultats des tests en artefact. `release.yaml` publie une version (Release) avec le livrable quand je pousse une étiquette `v1.0.0`. Les versions sont décrites dans [CHANGELOG.md](CHANGELOG.md). `cml.yaml` relance la collecte à chaque push de code sur `main` et chaque lundi, publie le rapport CML en commentaire (notification) et dépose les données, graphiques et rapports dans un artefact téléchargeable, `livrable-collecte-N` (sortie). Les six étapes sont détaillées dans le [dossier de conception](docs/dossier_conception.md#7-chaîne-dintégration-continue).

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

python mod_main.py                  # toute la chaîne : collecte, graphiques, SQL, bases, Kafka, S3, Glue, Athena, rapport
python mod_main.py --echantillon    # démo rapide avec les 3 000 vrais signalements de donnees/echantillon/
python -m pytest -q             # tests
```

### PostgreSQL et MongoDB avec Docker

```bash
docker compose up -d postgres mongo     # PostgreSQL sur le port 5433, MongoDB sur 27017
cp ../prog_data/creditcard.csv donnees/raw/   # facultatif : le fichier complet (sinon l'échantillon de 3 000 transactions)
python mod_main.py                      # l'étape [4/10] charge et interroge les deux bases
```

### Kafka avec Docker

```bash
docker compose up -d kafka
docker compose run --rm producer        # publie 5 000 signalements
docker compose run --rm consumer        # s'abonne, compte et publie les alertes
docker exec -it kafka /opt/kafka/bin/kafka-console-consumer.sh --topic fraude.alertes --from-beginning --bootstrap-server localhost:9092
```

Le cours présente Kafka avec Zookeeper. Les versions récentes fonctionnent sans lui (mode KRaft), et c'est ce que fait le `docker-compose.yml`. Le principe ne change pas : producteurs, broker, topics, consommateurs abonnés.

### Orchestration avec Airflow

`mod_main.py` fait tout dans un seul processus. Avec Airflow, chaque étape devient une tâche d'un DAG (`orchestration/dags/mod_dag_fraude_identite.py`) : l'état de chacune est visible dans une interface web, les échecs sont relancés et la chaîne part seule chaque lundi à 6 h.

```bash
docker compose --profile airflow up airflow-init
docker compose --profile airflow up -d --build      # puis http://localhost:8090  (airflow / airflow)
```

Kafka et AWS restent facultatifs : sans eux, leurs tâches sont sautées et le rapport est quand même produit. Détails, correspondance avec le cours et validation dans l'interface : [`docs/orchestration_airflow.md`](docs/orchestration_airflow.md).

La comparaison avec Prefect, Luigi et NiFi est dans [`docs/travail_airflow.md`](docs/travail_airflow.md).

### AWS

```bash
python aws/mod_s3.py              # buckets -input et -output : raw/, curated/, flux/, scripts/
python aws/mod_glue.py --lancer   # job c71-etl-job (script Glue), puis crawler c71-s3-crawler
python aws/mod_athena.py          # requêtes Athena, puis relecture du CSV de sortie -> rapports/athena/
```

Les identifiants viennent de `aws configure` ou des variables d'environnement, jamais du code. Les buckets sont créés privés, versionnés et refusent les connexions sans TLS. Le crawler utilise le rôle `CapstoneGlueRole` du labo.

## Structure

L'organisation suit les conventions du cours 420-C71-BB : un point d'entrée `mod_main.py` à la racine, les classes dans `modele/`, les entrées et sorties dans `io_d/`, les utilitaires et transformations dans `utils/`, les données dans `donnees/`. Les modules portent le préfixe `mod_`.

```
observatoire-fraude-identite/
├── mod_main.py                    point d'entrée unique : les 10 étapes de la chaîne -> sortie.txt
├── modele/
│   └── mod_classes.py             classes : Signalement, FuiteDonnees, StatistiquePolice,
│                                  FicheFraude, Nouvelle, Traitement (consumer Kafka)
├── io_d/
│   ├── mod_fichiers.py            fichier CSV du Centre antifraude, lots JSON Lines
│   ├── mod_bd.py                  base SQLite et requêtes SQL locales
│   ├── mod_json.py                fichier JSON de la population (Statistique Canada)
│   ├── mod_postgres.py            base PostgreSQL : chargement COPY et requêtes de collecte
│   ├── mod_mongo.py               base MongoDB : documents, find() et agrégations
│   ├── mod_fournisseur.py         fournisseur de données : jeu tabulaire en CSV et JSON, 80/20, dictionnaire
│   └── mod_rapport.py             rapport Markdown publié par CML
├── utils/
│   ├── mod_config.py              constantes : chemins, sources, noms AWS, topics Kafka, VERSION
│   ├── mod_utilitaire.py          session HTTP, délai entre requêtes, robots.txt, encodage
│   ├── mod_api_statcan.py         collecte par API : Statistique Canada
│   ├── mod_api_fuites.py          collecte par API : catalogue des fuites de données
│   ├── mod_scraping.py            collecte par scraping : site du Centre antifraude
│   ├── mod_transformations.py     nettoyage, filtrage et variables dérivées
│   ├── mod_pipeline.py            enchaîne la collecte des 5 sources et enregistre les tables
│   ├── mod_bases.py               étape des bases de données (PostgreSQL et MongoDB)
│   ├── mod_pretraitement.py       T1 assemblage des sources et T3 prétraitement : X1..XN, y
│   ├── mod_eda.py                 T2 analyse exploratoire (rapports/eda.md)
│   ├── mod_modele.py              T4 développement du modèle f sur les 80 %, évaluation sur les 20 %
│   ├── mod_visualisation.py       graphiques (docs/figures)
│   ├── mod_affichage.py           console : étapes OK/WARN/ERR et tableaux (rich)
│   └── mod_services.py            vérifie si Kafka et AWS sont joignables
├── streaming/
│   ├── producer.py                publie les signalements dans Kafka
│   └── consumer.py                s'abonne aux topics, valide, publie les alertes
├── aws/
│   ├── mod_s3.py                  buckets -input et -output, envoi des données
│   ├── glue_job_etl.py            script PySpark exécuté par le job Glue
│   ├── mod_glue.py                base, job, crawler et workflow Glue
│   ├── mod_athena.py              requêtes Athena et relecture du CSV
│   └── athena_requetes.sql        les 9 requêtes
├── donnees/
│   ├── raw/                       copies brutes (CSV, JSON, HTML), non versionnées
│   ├── processed/                 tables nettoyées en Parquet, non versionnées
│   ├── flux/                      lots JSON Lines du consumer Kafka, non versionnés
│   ├── echantillon/               3 000 vrais signalements, 3 000 transactions et le catalogue des fuites (démo, tests)
│   └── reference/                 population par province (JSON), instantané StatCan si l'API ne répond pas
├── rapports/                      bilans, résultats SQL et Athena, rapport CML
├── sortie.txt                     résumé de l'exécution (comme dans projet_ci du cours)
├── tests/                         tests pytest
├── docs/                          dossier de conception, rapport, présentation, figures, UML 2
├── docker/Dockerfile              image du producer et du consumer
├── orchestration/                 Airflow : DAG pipeline_fraude_identite et image Docker
├── docker-compose.yml             Kafka + producer + consumer, PostgreSQL, MongoDB (+ Airflow, profil « airflow »)
├── CHANGELOG.md                   journal des versions
└── .github/workflows/             ci.yaml, cml.yaml et release.yaml
```

## Éthique et limites

- Aucune donnée personnelle : le Centre antifraude publie des signalements anonymisés, le catalogue des fuites ne contient aucune adresse et les transactions par carte sont anonymisées (variables V1 à V28).
- Ce sont des fraudes signalées. Beaucoup de victimes ne signalent rien, donc la baisse depuis 2021 ne veut pas forcément dire qu'il y a moins de fraudes.
- Le Centre antifraude n'inscrit aucun montant perdu pour les fraudes d'identité. On ne peut pas mesurer leur coût avec ce fichier.

## Licences des données

- Centre antifraude du Canada : [Licence du gouvernement ouvert – Canada](https://ouvert.canada.ca/fr/licence-du-gouvernement-ouvert-canada)
- Statistique Canada : [Licence ouverte de Statistique Canada](https://www.statcan.gc.ca/fr/reference/licence)
- Have I Been Pwned : [Creative Commons Attribution 4.0](https://haveibeenpwned.com/API/v3#License)
- Credit Card Fraud Detection (ULB, Machine Learning Group) : [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/)
