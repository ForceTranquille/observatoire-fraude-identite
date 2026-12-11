# Orchestration avec Airflow

`mod_main.py` lance les huit étapes du pipeline d'un seul coup, dans un seul processus. Si la collecte échoue à la troisième source, tout s'arrête et rien n'indique où; personne ne le relance chaque semaine non plus. Airflow règle ces deux problèmes : chaque étape devient une tâche avec son journal, ses reprises et son état, et le tout part tout seul le lundi matin.

`mod_main.py` reste le moyen de lancer le projet à la main. Le DAG appelle les mêmes modules, il ne les remplace pas.

## Les concepts du cours, appliqués au projet

| Concept | Dans ce projet |
|---|---|
| Workflow | Les 8 étapes : collecte, graphiques, SQL, Kafka, S3, Glue, Athena, rapport |
| DAG (graphe orienté acyclique) | `orchestration/dags/mod_dag_fraude_identite.py`, `dag_id = pipeline_fraude_identite` |
| Nœuds et arêtes | Chaque tâche est un nœud; `>>` trace l'arête (voir le diagramme `diagrammes/airflow_dag.png`) |
| `PythonOperator` | Toutes les étapes de traitement : elles appellent les modules du projet |
| `ShortCircuitOperator` | `verifier_kafka` et `verifier_aws` : si le broker ou les identifiants AWS sont absents, la branche est sautée |
| Dépendances | `collecte >> [graphiques, sql_local, verifier_kafka]`, puis les chaînes Kafka et AWS, puis `rapport` |
| `schedule` | `0 6 * * 1` : chaque lundi à 6 h (Montréal) |
| Reprises (`retries`) | 2 reprises, 2 minutes d'écart : une source HTTP qui flanche est réessayée |
| XCom | La collecte passe son bilan au rapport; Kafka et AWS passent leurs compteurs |
| Params | Cases à cocher au déclenchement : `echantillon`, `sans_kafka`, `sans_aws`, `sans_job_glue`, `messages_kafka` |

![DAG](diagrammes/airflow_dag.png)

## Comportement à connaître

- La collecte échoue (et se relance) si une source est manquante. Le fichier de signalements, lui, retombe sur l'instantané du dépôt, comme dans `mod_main.py`.
- Sans Kafka démarré : `verifier_kafka` retourne faux, `kafka_producer` et `kafka_consumer` sont **sautés** (gris dans l'interface), le reste continue.
- Sans identifiants AWS : `verifier_aws` retourne faux, S3, Glue et Athena sont sautés. Le rapport est produit quand même (règle `all_done`).
- Les modules du projet sont importés dans les fonctions des tâches et non en haut du fichier, parce qu'Airflow relit le fichier du DAG toutes les 30 secondes.
- Le DAG est créé en pause. Le lundi ne se déclenche qu'après activation de l'interrupteur.

## Lancer

Kafka et Airflow partagent le même `docker-compose.yml`; Airflow est dans un profil à part.

```
docker compose up -d kafka                      # facultatif : sans lui, l'étape Kafka est sautée
docker compose --profile airflow up airflow-init
docker compose --profile airflow up -d --build
```

Interface : http://localhost:8090 (utilisateur `airflow`, mot de passe `airflow`).

**Sous Linux**, créer d'abord un fichier `.env` avec `AIRFLOW_UID=$(id -u)` (valeur numérique de ton UID), sinon le conteneur ne peut pas écrire dans `donnees/` et `rapports/`.

Pour AWS, définir les variables avant de lancer (PowerShell : `$env:AWS_ACCESS_KEY_ID="..."`), ou les mettre dans un fichier `.env` qui reste hors de Git.

## Valider dans l'interface

1. Activer `pipeline_fraude_identite`, puis ▶ **Trigger DAG w/ config**. Cocher `echantillon` pour une démo rapide.
2. Onglet **Graph** : toutes les tâches exécutées en vert; les branches Kafka ou AWS non disponibles en rose (*skipped*).
3. Cliquer une tâche, **Logs** : par exemple `collecte` affiche les sources lues.
4. Vérifier que `rapports/report.md` a été mis à jour.

## Pourquoi Airflow

La comparaison avec Prefect, Luigi et NiFi est dans le dossier du Travail Airflow (`travail_airflow/LISEZMOI.md`, remis à part). En deux mots : Airflow décrit le flux en Python comme le reste du projet, relance seul ce qui échoue, et son interface montre ce qui s'est passé.

- Les tâches `kafka_producer`, `kafka_consumer` et `aws_glue` n'ont pas de reprise automatique (doublons ou chevauchement possibles); `collecte` en a deux.
- Si une étape Kafka ou AWS échoue, AWS et le rapport tournent quand même; le run est marqué en échec et le rapport liste les étapes AWS en erreur.

## Limites

Airflow tourne ici en `LocalExecutor` avec les tâches dans le même conteneur : suffisant pour une machine, pas pour un déploiement réel. Les mots de passe `airflow` / `airflow` ne sont là que pour le travail local.
