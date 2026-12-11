# Dossier de conception

**Projet :** Observatoire de la fraude et du vol d'identité
**Cours :** 420-C71-BB, Collecte de données, Collège de Bois-de-Boulogne
**Auteur :** Rabi

---

## 1. Domaine d'intérêt

J'ai choisi la fraude et le vol d'identité. J'ai travaillé onze ans dans l'identification et les cartes d'identité biométriques : c'est un domaine que je connais de l'intérieur, et il y a beaucoup de données publiques à son sujet. En 2025, le Bureau de la concurrence a consacré le Mois de la prévention de la fraude à l'usurpation d'identité, qu'il décrit comme une des formes de fraude qui croissent le plus vite ([communiqué](https://www.canada.ca/fr/bureau-concurrence/nouvelles/2025/02/le-mois-de-la-prevention-de-la-fraude-met-laccent-sur-la-fraude-par-usurpation-didentite-lune-des-formes-de-fraude-qui-connait-la-croissance-la-plu.html)). Les signalements au Centre antifraude baissent pourtant depuis 2021 : c'est justement une des questions intéressantes du projet.

## 2. Besoins en données

| Besoin | Pourquoi | Source retenue |
|---|---|---|
| Chaque signalement de fraude : catégorie, méthode, âge de la victime, province, perte | Le portrait principal | Fichier CSV du Centre antifraude du Canada |
| Les infractions d'identité déclarées par la police, par région, sur plusieurs années | Comparer le Québec au Canada sur une plus longue période | API de Statistique Canada |
| Les fuites de données et les types de renseignements exposés | Mesurer la matière première du vol d'identité | API du catalogue Have I Been Pwned |
| Le catalogue des stratagèmes connus et les alertes récentes | Relier les catégories du fichier aux fraudes décrites par les autorités | Scraping du site du Centre antifraude |

### Sources évaluées puis écartées

- **Données du SPVM (actes criminels)** : aucune catégorie liée à l'identité.
- **JSON caché derrière les sites (onglet Réseau du navigateur)** : écarté par principe. On utilise seulement des API publiées ou des pages que le `robots.txt` autorise.

## 3. Notation du processus

Le processus est décrit avec un diagramme de flux (Mermaid), versionné dans `docs/diagrammes/workflow.mmd` :

![Workflow](figures/00_workflow.png)

### Les étapes, dans l'ordre

| # | Étape | Entrée | Sortie | Module |
|---|---|---|---|---|
| 1 | Trouver la ressource CSV la plus récente | API CKAN du portail ouvert | URL du CSV | `io_d/mod_fichiers.py` |
| 2 | Télécharger le fichier | URL | `donnees/raw/*.csv` (75 Mo) | `io_d/mod_fichiers.py` |
| 3 | Vérifier les lieux, puis interroger StatCan | Métadonnées, coordonnées du tableau | Table de 660 valeurs | `utils/mod_api_statcan.py` |
| 4 | Lire le catalogue des fuites | API | Table des fuites | `utils/mod_api_fuites.py` |
| 5 | Vérifier le `robots.txt`, puis scraper | Pages HTML | Fiches A-Z, nouvelles | `utils/mod_scraping.py` |
| 6 | Nettoyer | Tables brutes | DataFrames propres | `mod_transformations.py` |
| 7 | Enregistrer et faire le bilan | DataFrames | `donnees/processed/*.parquet`, `rapports/bilan_collecte.json` | `mod_pipeline.py` |
| 8 | Représenter | Parquet | Graphiques | `mod_visualisation.py` |
| 9 | Diffuser en flux | Parquet | Topics Kafka | `streaming/producer.py` |
| 10 | Consommer | Topics | Compteurs, alertes, lots JSON Lines | `streaming/consumer.py` |
| 11 | Déposer et cataloguer | Parquet, lots | S3, Glue | `aws/mod_s3.py`, `aws/mod_glue.py` |
| 12 | Interroger | Tables Glue | Résultats Athena dans le bucket de sortie | `aws/mod_athena.py` |

Le bilan de collecte indique l'origine de chaque source : téléchargement en direct, copie brute ou instantané. Si une source critique manque, `mod_main.py` se termine en erreur et le workflow GitHub passe au rouge.

## 4. Modèle de données

Les objets métier sont dans `modele/mod_classes.py` :

- `Signalement` (dataclass) : identifiant, date, canal, province, catégorie, méthode, genre, langue, tranche d'âge, type de plainte, nombre de victimes, perte. Propriétés : `est_victime`, `a_perdu_de_l_argent`, `atteinte_identite`. Le consumer Kafka s'en sert pour valider chaque message reçu.
- `FuiteDonnees` (dataclass) : nom, dates, comptes exposés, types de données. Propriété `expose_identite`, vraie si la fuite contient des données qui servent au vol d'identité (date de naissance, pièce d'identité, passeport, adresse, compte bancaire, carte de crédit, questions de sécurité).
- `StatistiquePolice` (dataclass) : année, géographie, infraction, statistique, valeur.
- `FicheFraude` et `Nouvelle` (namedtuples, comme le `MeteoInfo` de la pratique de scraping météo).

### Variables dérivées au nettoyage

| Variable | Définition |
|---|---|
| `atteinte_identite` | Catégorie parmi : fraude à l'identité, renseignements personnels, hameçonnage, harponnage |
| `est_victime` | Type de plainte = « Victim » |
| `a_perte` | Perte supérieure à 0 $ |
| `annee`, `mois`, `jour_semaine`, `semaine` | Tirées de la date de réception |

### Problèmes trouvés dans le fichier brut et corrections

| Problème | Correction |
|---|---|
| Montants en texte (« $1,234.56 ») | Conversion en nombre, 0 si illisible |
| Tranches d'âge précédées d'une apostrophe (« '30 - 39 ») | Apostrophe retirée, format « 30-39 » |
| Plusieurs façons de dire « inconnu » (Not Available, Unknown, Not Specified, Other/unknown...) | Une seule valeur : « Inconnu » |
| États américains mêlés aux provinces | Regroupés sous « Hors Canada » |
| Colonnes bilingues en double | On garde la version anglaise de chaque paire, renommée en français |

## 5. Choix techniques

| Besoin | Choix | Raison |
|---|---|---|
| Requêtes HTTP | `requests` avec reprises automatiques | Tolère les erreurs 429 et 5xx passagères |
| Analyse HTML | BeautifulSoup | Vu en cours, suffisant pour des pages statiques |
| Stockage intermédiaire | Parquet | Typé, compact, lu directement par Athena |
| Flux | Kafka en mode KRaft dans Docker | Pas de Zookeeper à gérer, même principe que vu en cours |
| Cloud | S3, Glue, Athena avec boto3 | Le parcours vu en laboratoire |
| SQL sans compte AWS | SQLite | Les mêmes questions, en local |
| Automatisation | GitHub Actions et CML | Collecte chaque semaine, rapport publié automatiquement (cahier 04) |

### Noms des ressources (conventions des laboratoires)

| Ressource | Nom |
|---|---|
| Bucket des données (entrée) | `observatoire-fraude-identite-input` |
| Bucket des résultats Athena (sortie) | `observatoire-fraude-identite-output` |
| Base Glue | `c71_glue_db` |
| Crawler | `c71-s3-crawler` |
| Workflow et déclencheur Glue | `c71-glue-workflow`, `c71-glue-trigger` |
| Rôle IAM | `CapstoneGlueRole` |
| Topics Kafka | `fraude.signalements`, `fraude.fuites`, `fraude.alertes` |
| Scripts Kafka | `producer.py`, `consumer.py` |
| Workflow CML | `.github/workflows/cml.yaml` |

### Organisation du code

Le code suit les conventions du cours : un seul point d'entrée, un dossier par rôle et le préfixe `mod_` pour les modules.

| Dossier ou fichier | Rôle |
|---|---|
| `mod_main.py` | Point d'entrée (`if __name__ == "__main__":`). Il enchaîne les 10 étapes sans contenir la logique métier |
| `modele/mod_classes.py` | Classes du domaine : `Signalement`, `FuiteDonnees`, `StatistiquePolice`, `FicheFraude`, `Nouvelle`, et `Traitement` pour le consumer Kafka |
| `io_d/` | Entrées et sorties : fichier CSV et lots JSON (`mod_fichiers`), base SQLite (`mod_bd`), fichier JSON de la population (`mod_json`), bases PostgreSQL (`mod_postgres`) et MongoDB (`mod_mongo`), rapport CML (`mod_rapport`) |
| `utils/` | Configuration (`mod_config`), requêtes HTTP (`mod_utilitaire`), collecte par API et scraping, transformations (`mod_transformations`), graphiques et affichage |
| `streaming/` | `producer.py` et `consumer.py`, les noms du TP Kafka du cours |
| `aws/` | `mod_s3`, `mod_glue`, `mod_athena` et le script du job Glue |
| `donnees/` | `raw/` (copies brutes), `processed/` (Parquet), `flux/` (lots Kafka), `echantillon/`, `reference/` |

Les diagrammes UML 2 (classes, composants, séquence, déploiement…) sont dans `docs/uml/`.

## 6. L'ETL de base dans AWS

Le projet suit le schéma « AWS – ETL de base » vu en cours le 7 décembre.

| Étape du schéma | Dans le projet |
|---|---|
| Réception des données (CSV, JSON...) et sauvegarde | `mod_main.py` collecte et garde les copies brutes dans `donnees/raw/` |
| Envoi avec Python et boto3 vers le bucket source | `aws/mod_s3.py` : `raw/cafc/` (CSV), `raw/fuites/` (JSON), `raw/pages/` (HTML) dans `observatoire-fraude-identite-input` |
| Script Glue, lancé avec l'ARN du rôle | `aws/glue_job_etl.py`, job `c71-etl-job` : extraction du CSV brut, transformation (colonnes en français, montants, âges, provinces, valeurs inconnues, avec les mêmes règles que `mod_transformations.py`), chargement en Parquet dans `curated/signalements_glue/`. La requête Athena 9 compare cette table à celle de pandas |
| Destination : base de données (tables) | Le crawler `c71-s3-crawler` crée les tables de `c71_glue_db` |
| Requêtes SQL avec Athena | `aws/athena_requetes.sql`, lancées par `aws/mod_athena.py` |
| Résultat CSV dans le bucket de sortie | `s3://observatoire-fraude-identite-output/athena/` |
| Script Python qui relit le CSV | `aws/mod_athena.py` relit chaque CSV avec boto3 dans un DataFrame et le copie dans `rapports/athena/` |

Le workflow `c71-glue-workflow` enchaîne le tout chaque lundi : un déclencheur planifié lance le job, puis un déclencheur conditionnel lance le crawler quand le job a réussi. Si Python est bloqué vers S3 dans le compte du labo, les mêmes étapes se font à la main dans la console (plan B dans `docs/travailler_en_local.md`).

## 7. Chaîne d'intégration continue

Le projet suit la chaîne CI vue en cours. Ici, le livrable, ce sont les données : chaque exécution produit un artefact qui contient les données collectées, les graphiques et les rapports.

![Chaîne CI](figures/06_chaine_ci.png)

| Étape du cours | Dans le projet |
|---|---|
| ① Pull / checkout | Je récupère la dernière version de la branche `main` (`git pull`), qui contient aussi les résultats poussés par le workflow du lundi |
| ② Push / check-in | J'envoie mes changements sur GitHub (`git push`). Pour une version, j'ajoute une étiquette : `git tag -a v1.0.0` puis `git push origin v1.0.0` |
| ③ Le serveur CI est averti | GitHub Actions réagit à l'événement `push` sur `main` (`ci.yaml` et `cml.yaml`, comme le `cml.yaml` du cours), à une étiquette de version (`release.yaml`) et, pour la collecte, à l'horaire du lundi 10 h 17 UTC. C'est un déclenchement par événement : pas besoin d'interroger le dépôt régulièrement (*polling*), comme le ferait un Jenkins configuré en *Poll SCM* |
| ④ Build | Sur une machine Ubuntu : installation des dépendances, qualité (`ruff`), tests (`pytest`), puis toute la chaîne avec `python mod_main.py`, Kafka compris (démarré dans Docker) |
| ⑤ Notification | CML publie le rapport en commentaire sur le commit, le rapport s'affiche dans le résumé de l'exécution, et GitHub m'envoie un courriel si le workflow échoue (à la personne qui a poussé, ou à moi pour l'exécution du lundi, puisque c'est moi qui ai réglé l'horaire) |
| ⑥ Sortie : livrable | Trois artefacts dans l'onglet Actions : `ci-tests-N` (résultats des tests, rapports), `livrable-collecte-N` (données Parquet, graphiques, rapports, `sortie.txt`) et `livrable-vX.Y.Z`. Pour une étiquette de version, le livrable est aussi publié pour de bon dans l'onglet **Releases** (données, graphiques, documentation) |

### Les outils de la chaîne

| Rôle | Outil du projet | Équivalents vus en cours |
|---|---|---|
| Gestionnaire de code source | Git et GitHub.com | GitLab, Bitbucket |
| Serveur CI | GitHub Actions, configuré par des fichiers `.yaml` | Jenkins, CircleCI |
| Rapports et commentaires automatiques | CML | — |

### Les composantes de l'intégration continue (cours 01, architecture CI/CD)

| Composante du schéma du cours | Dans le projet |
|---|---|
| Gestionnaire de code source | GitHub.com, branche `main`, versions marquées par des étiquettes (`CHANGELOG.md`) |
| Serveur CI | GitHub Actions |
| Poll | Remplacé par les événements `push` et `schedule` |
| Scripts | `mod_main.py`, `aws/*.py`, commandes des fichiers `.yaml` |
| Build | Installation des dépendances et image Docker du producer et du consumer |
| Tests unitaires | Tests `pytest` : nettoyage, scraping, Kafka, S3 et Glue simulés, affichage |
| Suivi de la qualité du code | `ruff` à chaque envoi : le build échoue s'il trouve une erreur |
| Publication automatique des artefacts | `ci-tests-N`, `livrable-collecte-N`, et une Release versionnée à chaque étiquette (`release.yaml`) |
| Système de notification | Commentaire CML, résumé de l'exécution, courriel en cas d'échec |
| Serveur de test | Machine Ubuntu de GitHub Actions, où le pipeline tourne d'abord sur l'échantillon, puis avec un vrai Kafka |

## 8. Sources ajoutées, préparation pour un modèle et tableau de bord (v1.1.0)

- **Trois sources de plus** ([`sources_bases_donnees.md`](sources_bases_donnees.md)) : un fichier JSON (population par province), une base relationnelle PostgreSQL (transactions par carte, chargées par `COPY`) et une base NoSQL MongoDB (les fuites en documents, relues par agrégation).
- **Le pipeline du cours, de T1 à T4** ([`preparation_modele.md`](preparation_modele.md)) : collecte, EDA, prétraitement, puis le fournisseur de données, qui livre le jeu X1 … XN, y en CSV et en JSON, découpé 80/20, et enfin le développement du modèle f.
- **Orchestration** ([`orchestration_airflow.md`](orchestration_airflow.md)) : le DAG Airflow enchaîne toutes ces tâches, de `debut` à `fin`.
- **Tableau de bord** : `cml.yaml` le publie sur GitHub Pages après chaque collecte.

## 9. Respect des sites et éthique

- Lecture du `robots.txt` avant chaque page scrapée. Si la réponse est illisible, le scraper s'arrête.
- Deux secondes minimum entre deux requêtes vers le même site, et un user-agent qui dit qui on est.
- Une copie brute de chaque réponse, pour ne pas rappeler un site sans raison.
- Aucune donnée personnelle : signalements anonymisés à la source, et seulement le catalogue des fuites, jamais une recherche par adresse courriel.
- Aucun identifiant AWS dans le code, et des buckets privés.
