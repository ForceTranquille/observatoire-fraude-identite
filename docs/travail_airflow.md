# Travail Airflow

Cours 420-C71-BB, exercice 1 : la comparaison des outils d'orchestration.

## Comparaison des outils d'orchestration

Le point de vue est celui de ce projet : une collecte qui lit un fichier CSV, deux API et un site web, puis passe par Kafka et AWS.

| | Airflow | Prefect | Luigi | NiFi |
|---|---|---|---|---|
| Origine | Airbnb, aujourd'hui fondation Apache | Prefect Technologies | Spotify | NSA, aujourd'hui fondation Apache |
| Le flux s'écrit en | Python (un DAG de tâches) | Python (fonctions décorées `@flow` et `@task`) | Python (classes `Task` avec `requires()` et `output()`) | Glisser-déposer dans une interface web |
| Planification | Intégrée (cron, intervalles, événements) | Intégrée (déploiements avec horaire) | Aucune : il faut un cron externe | Intégrée, par processeur |
| Interface | Graphe, journaux par tâche, relance d'une tâche | Tableau de bord moderne, journaux | Visualiseur simple des dépendances | L'interface est l'outil lui-même |
| Reprises en cas d'échec | `retries`, `retry_delay` par tâche | `retries` par tâche | `retry_count` avec le scheduler central; une tâche dont la sortie existe n'est pas refaite | Reprises par relation d'un processeur; files d'attente et contre-pression sur les connexions |
| Mise en place | Plus lourde : base de données, ordonnanceur, serveur web | Légère pour commencer (`pip install prefect`) | Très légère | Serveur Java à part |

**Airflow**

- Avantages : c'est la référence dans le domaine, avec beaucoup d'opérateurs prêts (Bash, Python, AWS, Spark…) et une interface qui montre l'état de chaque tâche, ses journaux et ses reprises. Le flux est du Python, comme le reste du projet.
- Inconvénients : l'installation demande plusieurs services (base de données, ordonnanceur, serveur web), d'où Docker. Airflow n'est pas fait pour faire passer de gros volumes de données d'une tâche à l'autre : XCom sert aux petits messages, les données restent dans les fichiers.

**Prefect**

- Avantages : on écrit des fonctions Python ordinaires, on ajoute un décorateur et ça devient un flux. C'est simple pour démarrer et c'est souple (flux dynamiques, paramètres).
- Inconvénients : l'écosystème d'intégrations est plus petit que celui d'Airflow, et plusieurs fonctions avancées passent par l'offre infonuagique de l'éditeur.

**Luigi**

- Avantages : c'est très léger, sans serveur obligatoire. Une tâche déclare ce qu'elle produit, et Luigi ne refait pas une tâche dont le fichier de sortie existe déjà, ce qui est pratique pour une collecte en plusieurs étapes.
- Inconvénients : il n'y a pas d'ordonnanceur intégré (il faut un cron), l'interface est minimale et la communauté est beaucoup moins active qu'autour d'Airflow ou de Prefect.

**NiFi**

- Avantages : il est fait pour déplacer des données en continu entre systèmes (HTTP, Kafka, S3, bases de données) sans écrire de code. Il garde la trace de chaque donnée (provenance) et gère les files d'attente et la pression entre étapes.
- Inconvénients : c'est un serveur Java plus lourd, les flux construits à la souris se versionnent et se testent moins bien que du code, et les transformations complexes restent plus faciles en Python.

**Choix pour ce projet : Airflow.** Le pipeline est déjà écrit en modules Python (`mod_main.py`, `utils/`, `io_d/`, `streaming/`, `aws/`). Airflow les appelle tels quels, relance une source HTTP qui flanche, lance la chaîne chaque lundi et montre dans son interface ce qui a marché ou non. NiFi aurait du sens pour un flux continu sans code, mais ici la collecte est hebdomadaire et déjà programmée.

## Dans le pipeline du projet

Le DAG principal, `pipeline_fraude_identite`, commence et finit par un `BashOperator`, comme les tâches T1 et T3 de l'exercice du cours : la tâche `debut` (`BashOperator`) annonce le démarrage de la collecte avec la date du run, et la tâche `fin` écrit « Fin du traitement » une fois le rapport produit. Si une étape a échoué, `fin` ne s'exécute pas et le run est marqué en échec. Entre les deux se trouvent les étapes en `PythonOperator`. Les détails sont dans [`orchestration_airflow.md`](orchestration_airflow.md).
