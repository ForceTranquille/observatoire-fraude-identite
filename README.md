# Observatoire de la fraude et du vol d'identité

Pipeline de collecte de données et modèles prédictifs sur la fraude et le vol d'identité au Canada.

Travail pratique du cours **420-C71-BB, Collecte de données**, Collège de Bois-de-Boulogne.
Auteur : **Rabi**

---

## La question

Le Centre antifraude du Canada reçoit des dizaines de milliers de signalements par année. Une bonne partie concerne l'identité : quelqu'un a utilisé le nom d'une personne pour ouvrir un compte, a mis la main sur ses renseignements personnels ou l'a piégée par hameçonnage.

Ce projet cherche à répondre à trois questions avec des données réelles :

1. **Dès la réception d'un signalement, peut-on prédire s'il s'agit d'une atteinte à l'identité ?** Un bon triage permet d'envoyer le dossier à la bonne équipe tout de suite.
2. **Chez les victimes, peut-on prédire s'il y a eu une perte d'argent ?**
3. **Peut-on prévoir le nombre de signalements d'identité de la semaine prochaine, et les grosses fuites de données aident-elles à le faire ?**

## Les sources (toutes réelles et publiques)

| Type de collecte | Source | Contenu |
|---|---|---|
| **Fichier** | [Données de déclaration du Centre antifraude du Canada](https://ouvert.canada.ca/data/fr/dataset/6a09c998-cddb-4a22-beff-4dca67ab892f) (GRC, Licence du gouvernement ouvert) | 350 361 signalements, janvier 2021 à septembre 2025. L'URL du CSV est trouvée par l'API CKAN du portail |
| **API** | [Statistique Canada, tableau 35-10-0177](https://www150.statcan.gc.ca/t1/tbl1/fr/tv.action?pid=3510017701), Web Data Service | Vol d'identité et fraude à l'identité déclarés par la police, 2011 à 2025, par province et par ville |
| **API** | [Have I Been Pwned](https://haveibeenpwned.com/PwnedWebsites), catalogue public des fuites | 1 000 fuites vérifiées : date, comptes exposés, types de données volées |
| **Scraping** | [Centre antifraude du Canada](https://antifraudcentre-centreantifraude.ca/index-fra.htm) | Index A-Z des fraudes (81 fiches) et rubrique des nouvelles (57 communiqués) |

Le scraper lit le `robots.txt` avant chaque page et attend deux secondes entre deux requêtes vers le même site. Le site du Centre antifraude n'a pas de `robots.txt` (erreur 404), donc aucune règle ne l'interdit. Pour les fuites de données, on ne lit que le catalogue : aucune recherche par adresse courriel n'est faite.

## Le pipeline

![Workflow du pipeline](docs/figures/00_workflow.png)

1. **Collecte** (`src/fraude/collecte/`) : un module par source, une session HTTP commune avec un user-agent clair, des reprises automatiques et une copie brute de chaque réponse dans `data/brut/`.
2. **Nettoyage** (`src/fraude/nettoyage.py`) : montants en texte convertis en nombres, tranches d'âge corrigées, valeurs inconnues uniformisées, provinces traduites, variables dérivées.
3. **DataFrames** : chaque table est enregistrée en Parquet dans `data/traite/`.
4. **Flux Kafka** (`src/fraude/streaming/`, `docker-compose.yml`) : un producteur publie les signalements et les nouvelles fuites, un consommateur applique le modèle de triage en direct et publie des alertes.
5. **AWS** (`aws/`) : dépôt dans S3, catalogue Glue avec crawler planifié, requêtes Athena.
6. **SQL local** (`src/fraude/sql_local.py`) : les mêmes analyses dans SQLite, sans compte AWS.
7. **Modèles** (`src/fraude/ml/`) : classification, série temporelle et K-means.
8. **CI/CD** (`.github/workflows/`) : tests et test Kafka à chaque envoi, collecte et réentraînement chaque lundi avec un rapport CML.

## Les résultats en bref

Validation **temporelle** : les modèles apprennent sur les signalements reçus avant le 1er juillet 2024 et sont testés sur ceux d'après.

| Modèle | Cible | Meilleur résultat | Référence naïve |
|---|---|---|---|
| Triage (gradient boosting) | Atteinte à l'identité ? | AUC **0,906**, exactitude équilibrée 0,835 | 0,50 |
| Perte (gradient boosting) | Perte d'argent chez une victime ? | AUC **0,955**, rappel 0,95 | 0,50 |
| Prévision hebdomadaire (Ridge) | Signalements d'identité la semaine suivante | MAE **48,4** signalements | 53,7 (semaine précédente) |
| K-means | Profils des 22 catégories de fraude | 4 groupes (silhouette 0,21) | - |

Ce qu'on en retient :

- **Le Québec pèse lourd** : 42 543 atteintes à l'identité signalées, presque autant que l'Ontario (43 354) pour une population bien plus petite. Les chiffres de la police vont dans le même sens : en 2025, la fraude à l'identité atteint 60,5 cas pour 100 000 habitants au Québec et 75,0 à Montréal, contre 53,4 au Canada.
- **Le triage marche**, mais il s'appuie surtout sur la méthode de sollicitation. Les fraudes d'identité arrivent presque toujours avec une méthode « autre ou inconnue » : la victime découvre le problème après coup, sans savoir comment ses renseignements ont été volés.
- **Ajouter les fuites de données n'améliore pas la prévision** (MAE 57,3 avec, 48,4 sans). C'est un résultat négatif, mais il est honnête : à l'échelle de la semaine, les grosses fuites ne se traduisent pas en signalements mesurables.
- Le modèle de perte s'appuie surtout sur la catégorie de fraude. Le Centre antifraude n'inscrit aucun montant pour les fraudes d'identité, donc une partie de ce que le modèle apprend est une pratique d'enregistrement. Le rapport en discute.

Détails, graphiques et limites : [`docs/rapport.md`](docs/rapport.md). Conception : [`docs/dossier_conception.md`](docs/dossier_conception.md). Présentation : [`docs/presentation.pptx`](docs/presentation.pptx).

## Lancer le projet

```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
export PYTHONPATH=src                                     # Windows : set PYTHONPATH=src

python -m fraude.pipeline              # collecte complète (environ 75 Mo à télécharger)
python -m fraude.ml.entrainer          # modèles, figures et rapports/metriques.json
python -m fraude.sql_local             # requêtes SQL dans SQLite
python -m pytest -q                    # tests
```

Pour une démo rapide sans téléchargement : `python -m fraude.pipeline --echantillon` utilise les 3 000 signalements réels de `data/echantillon/`.

### Kafka avec Docker

```bash
docker compose up -d kafka
docker compose run --rm producteur      # publie 5 000 signalements
docker compose run --rm consommateur    # triage en direct, alertes dans fraude.alertes
docker exec -it kafka /opt/kafka/bin/kafka-console-consumer.sh --topic fraude.alertes --from-beginning --bootstrap-server localhost:9092
```

Le cours présente Kafka avec Zookeeper. Les versions récentes fonctionnent sans lui (mode KRaft), c'est ce qu'utilise le `docker-compose.yml`. Le principe reste le même : producteurs, broker, topics, consommateurs abonnés.

### AWS

```bash
python aws/envoyer_s3.py --bucket s3-c71-fraude-<nom>
python aws/glue_catalogue.py --bucket s3-c71-fraude-<nom> --role CapstoneGlueRole --lancer
# puis les requêtes de aws/athena_requetes.sql dans la console Athena
```

Les identifiants viennent de `aws configure` ou des variables d'environnement. Le bucket est créé privé et versionné.

## Structure

```
├── src/fraude/
│   ├── collecte/          fichier_cafc, api_statcan, api_fuites, scraping_cafc, http
│   ├── ml/                classification, serie_temporelle, regroupement, figures, entrainer
│   ├── streaming/         producteur, consommateur (Kafka)
│   ├── modeles.py         objets métier (dataclasses, namedtuples)
│   ├── nettoyage.py       nettoyage et variables dérivées
│   ├── pipeline.py        orchestration de la collecte
│   ├── sql_local.py       analyses SQL dans SQLite
│   └── rapport_cml.py     rapport automatique
├── aws/                   S3, Glue, Athena
├── data/echantillon/      3 000 signalements réels et le catalogue des fuites (démo, tests)
├── data/reference/        instantané StatCan, au cas où l'API ne répond pas
├── docs/                  dossier de conception, rapport, présentation, figures
├── modeles/               modèle de triage entraîné (utilisé par le consommateur Kafka)
├── rapports/              métriques, tableaux de résultats, rapport CML
├── tests/                 tests unitaires et tests anti-fuite de données
├── docker-compose.yml     Kafka + producteur + consommateur
└── .github/workflows/     CI (tests, Kafka) et collecte hebdomadaire
```

## Éthique et limites

- Aucune donnée personnelle : le Centre antifraude publie des signalements anonymisés, et le catalogue des fuites ne contient aucune adresse.
- Ce sont des fraudes **signalées**. Beaucoup de victimes ne signalent rien, et la baisse des signalements depuis 2021 ne veut pas forcément dire qu'il y a moins de fraudes.
- Les modèles servent au triage et à la prévention. Ils ne doivent pas servir à juger une personne.

## Licences des données

- Centre antifraude du Canada : [Licence du gouvernement ouvert – Canada](https://ouvert.canada.ca/fr/licence-du-gouvernement-ouvert-canada)
- Statistique Canada : [Licence ouverte de Statistique Canada](https://www.statcan.gc.ca/fr/reference/licence)
- Have I Been Pwned : catalogue public, [Creative Commons Attribution 4.0](https://haveibeenpwned.com/API/v3#License)
