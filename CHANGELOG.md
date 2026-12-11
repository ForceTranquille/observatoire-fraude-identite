# Journal des versions

Chaque version est une étiquette Git (`git tag`). À partir de la v1.0.0, pousser une
étiquette lance le workflow `release.yaml` : GitHub Actions refait toute la chaîne et
publie le livrable dans l'onglet **Releases** du dépôt. Les versions 0.x marquent les
grandes étapes du TP dans l'historique.

## [v1.1.0] - 2026-12-10

Sept sources, le pipeline du cours jusqu'au modèle, et un tableau de bord en ligne.

- Site GitHub Pages (`io_d/mod_site.py`) : en plus du tableau de bord, le README, le rapport,
  le dossier de conception, la documentation, les diagrammes UML et les rapports de la dernière
  collecte (CML, EDA, modèle) deviennent des pages avec un menu commun.
- Tableau de bord de la collecte publié sur GitHub Pages par `cml.yaml` (job `tableau`) :
  chiffres clés, signalements par mois, état des 8 sources, valeurs manquantes, jeu 80/20 et
  modèle. Généré par `io_d/mod_tableau.py` à partir de `rapports/bilan_execution.json`, que
  `mod_main.py` écrit maintenant à chaque exécution.

- Orchestration avec Airflow : le DAG `pipeline_fraude_identite` reprend les 8 étapes de
  `mod_main.py` comme tâches (collecte, graphiques et SQL en parallèle, Kafka, AWS, rapport),
  avec reprises, horaire hebdomadaire et paramètres au déclenchement.
- Services Airflow ajoutés au `docker-compose.yml` sous le profil `airflow` (interface sur le port 8090).
- Documentation : `docs/orchestration_airflow.md` et diagramme `docs/diagrammes/airflow_dag`.
- Test `tests/test_dags.py` (ignoré si Airflow n'est pas installé).
- Le DAG principal commence et finit par un `BashOperator` (`debut`, `fin`), comme la séquence
  T1 - T2 - T3 du travail Airflow.
- `docs/travail_airflow.md` : comparaison d'Airflow, Prefect, Luigi et NiFi pour la collecte.
- Trois nouvelles sources, toutes avec de vraies données (`docs/sources_bases_donnees.md`) :
  - fichier JSON de la population par province (Statistique Canada, 17-10-0009-01), vérifié
    à la lecture, pour les atteintes à l'identité pour 100 000 habitants;
  - base PostgreSQL : 284 807 transactions par carte (ULB, ODbL) chargées par `COPY`, puis
    collectées en SQL (taux de fraude par heure et par tranche de montant);
  - base MongoDB : le catalogue des fuites en documents, relu par `find()` et agrégations
    (`$group`, `$unwind`).
- `mod_main.py` passe à 9 étapes (nouvelle étape 4, bases de données, option `--sans-bases`);
  tâche `bases_donnees` dans le DAG; services `postgres` et `mongo` dans `docker-compose.yml`;
  la CI démarre les deux bases et teste PostgreSQL contre le vrai conteneur.
- Le pipeline du cours, T1 collecte >> T2 EDA >> T3 prétraitement >> T4 modèle
  (`docs/preparation_modele.md`) : les sources sont jointes sur chaque signalement en une table
  X1 … X19, y (y = atteinte à l'identité); l'EDA écrit `rapports/eda.md`; le fournisseur de
  données livre la table en CSV et JSON Lines, découpée 80/20 (stratifiée, graine fixe), avec un
  dictionnaire des variables; le modèle f (gradient boosting, AUC 0,933 sur le test, 0,756 sans
  le moyen utilisé) est comparé à une régression logistique et à une référence. La perte est
  écartée du modèle (fuite d'information); le taux de la police est celui déjà publié. Étape [6/10] de `mod_main.py`, tâches `eda`, `pretraitement` et `modele` du DAG,
  service Docker `preparation`, publication dans S3 (`fournisseur/`, `curated/jeu_tabulaire/`)
  et dans le crawler Glue.

## [v1.0.0] - 2026-12-07

Une seule commande lance tout le projet, organisé selon les conventions du cours.

- Organisation du cours 420-C71-BB : point d'entrée `mod_main.py`, classes dans
  `modele/mod_classes.py`, entrées et sorties dans `io_d/` (`mod_fichiers`, `mod_bd`,
  `mod_rapport`), utilitaires et transformations dans `utils/` (`mod_utilitaire`,
  `mod_transformations`…), données dans `donnees/` (`raw`, `processed`, `flux`).

- `mod_main.py` enchaîne les 8 étapes : collecte (fichier, 2 API, scraping), graphiques,
  SQL local, Kafka (producer puis consumer), S3, Glue (job ETL et crawler), Athena,
  puis rapport. Kafka et AWS sont sautés avec un avertissement s'ils ne sont pas démarrés.
- Versionnement du livrable : workflow `release.yaml` déclenché par une étiquette de version (`v1.0.0` et suivantes),
  qui publie les données, graphiques, rapports et la documentation dans une Release.
- La CI produit des artefacts : résultats des tests (`pytest.xml`), rapports et `sortie.txt`
  (`ci.yaml`), livrable de la collecte (`cml.yaml`) et livrable versionné (`release.yaml`).
- `ci.yaml` et `cml.yaml` démarrent Kafka dans Docker : `mod_main.py` fait aussi l'étape Kafka
  sur GitHub.
- Conception : 7 diagrammes UML 2 dans `docs/uml/` (cas d'utilisation, classes, séquence,
  activité, composants, déploiement, états).
- Présentation mise à jour (21 diapositives) : `mod_main.py`, versions, UML 2, résultats AWS et Kafka réels.
- Commentaires : chaque fonction publique a sa docstring.
- Correction : le site du Centre antifraude n'annonce pas son encodage; les titres scrapés
  sont maintenant lus en UTF-8 (« identité » au lieu de « identitÃ© »), ce qui fait aussi
  remonter les fiches liées à l'identité de 3 à 5.
- Kafka : le consumer de `mod_main.py` ignore les anciens messages du groupe avant de publier.

## [v0.4.0] - 2026-12-07

- Affichage de la console dans le style du TP Observatoire énergétique QC (rich) :
  bandeau, étapes OK/ERR, tableaux en français.
- La collecte se relance à chaque push sur `main`, comme le `cml.yaml` du cours;
  commentaire CML avec `sortie.txt` sous « ## Message: ».
- Chaîne AWS exécutée dans le lab : buckets S3, job Glue `c71-etl-job`, crawler,
  9 requêtes Athena. La table du job Glue et celle de pandas donnent les mêmes chiffres.
- Kafka exécuté sur ma machine avec Docker : 5 000 signalements, 1 995 alertes.

## [v0.3.0] - 2026-12-07

- ETL de base AWS du cours du 7 décembre : script Glue en PySpark, job lancé avec le rôle,
  workflow (job le lundi, puis crawler), relecture des résultats Athena en Python.
- Guide pour travailler sur ma machine Windows (`docs/travailler_en_local.md`).

## [v0.2.0] - 2026-12-07

- Recentrage sur le contenu du cours : collecte, Kafka, AWS, SQL et CI.
- Noms des ressources repris des laboratoires (buckets `-input`/`-output`, `c71_glue_db`,
  `c71-s3-crawler`, `c71-glue-workflow`).
- Chaîne CI en six étapes : notification (commentaire CML, résumé), livrable en artefact,
  qualité du code avec ruff.

## [v0.1.0] - 2026-12-06

- Première version du pipeline : fichier du Centre antifraude, API de Statistique Canada
  et des fuites de données, scraping du site du Centre antifraude, DataFrames, Kafka.
- Documentation : README, dossier de conception, rapport, schéma du workflow.
