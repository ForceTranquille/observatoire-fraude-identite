# Faire le TP sur ma machine (Windows)

Le principe suit le schéma GitHub Desktop du cours : je travaille dans un dépôt local (`C:\...`), puis je pousse vers GitHub.com. Chaque push déclenche la chaîne CI.

## 1. Ce qu'il faut installer

| Outil | Pour quoi | Vérifier dans PowerShell |
|---|---|---|
| Python 3.12 | Le pipeline | `python --version` |
| GitHub Desktop | Commit et push (cours 03) | — |
| Docker Desktop | Kafka (`docker-compose.yml`) | `docker --version` |
| AWS Academy (Learner Lab) | S3, Glue, Athena | Start Lab, puis AWS Details |

## 2. Mettre le projet sur ma machine

1. Décompresser `observatoire-fraude-identite.zip` dans `C:\Users\rabim\source\`.
2. Dans GitHub Desktop : **File → Add local repository**, puis choisir `C:\Users\rabim\source\observatoire-fraude-identite`. Le dépôt est déjà relié à `github.com/ForceTranquille/observatoire-fraude-identite`.
3. Ouvrir le dossier dans VS Code, puis un terminal PowerShell (``Ctrl+` ``).

## 3. Préparer Python

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # si PowerShell refuse : Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
```

## 4. Lancer le TP, étape par étape

```powershell
python main.py --echantillon          # essai rapide avec les 3 000 vrais signalements du dépôt
python main.py                        # la vraie collecte : fichier, 2 API, scraping (environ 75 Mo)
type sortie.txt                       # le résumé, comme dans projet_ci du cours
python -m pytest -q                   # les tests
ruff check .                          # la qualité du code
```

Les résultats arrivent dans `data\traite\` (DataFrames en Parquet), `docs\figures\` (graphiques) et `rapports\` (rapport, SQL).

## 5. Kafka avec Docker Desktop

Docker Desktop doit être démarré.

```powershell
docker compose up -d kafka
docker compose run --rm producer
docker compose run --rm consumer
docker exec -it kafka /opt/kafka/bin/kafka-console-consumer.sh --topic fraude.alertes --from-beginning --bootstrap-server localhost:9092 --max-messages 5
docker compose down
```

## 6. AWS : l'ETL de base

Dans AWS Academy : **Start Lab**, attendre que le voyant soit vert, puis **AWS Details → AWS CLI : Show**. Copier les trois valeurs dans PowerShell (elles changent à chaque démarrage du lab) :

```powershell
$env:AWS_ACCESS_KEY_ID="..."
$env:AWS_SECRET_ACCESS_KEY="..."
$env:AWS_SESSION_TOKEN="..."
$env:AWS_DEFAULT_REGION="us-east-1"

python aws\envoyer_s3.py               # buckets -input et -output, données et script Glue
python aws\glue_catalogue.py --lancer  # job c71-etl-job, puis crawler c71-s3-crawler
python aws\athena_executer.py          # requêtes, puis relecture du CSV d'Athena -> rapports\athena\
```

Le nom d'un bucket doit être unique dans tout AWS. Si `observatoire-fraude-identite-input` est déjà pris, ajouter un suffixe : `--bucket-input observatoire-fraude-identite-input-rabi` (même chose pour `-output` et les deux autres scripts).

### Plan B : si Python est bloqué vers S3 (compte du labo limité)

Le prof l'a montré en classe : on fait les mêmes étapes à la main dans la console.

1. **S3 → Create bucket** : `observatoire-fraude-identite-input`, puis `observatoire-fraude-identite-output`. Garder « Bloquer tout l'accès public ».
2. Dans le bucket d'entrée, **Upload** :
   - le CSV de `data\brut\` dans le dossier `raw/cafc/`;
   - `aws\glue_job_etl.py` dans `scripts/`.
3. **Glue → ETL jobs → Script editor** : coller `aws\glue_job_etl.py`, nommer le job `c71-etl-job`, choisir le rôle du labo, ajouter le paramètre `--BUCKET_INPUT` = `observatoire-fraude-identite-input`, puis **Run**.
4. **Glue → Crawlers → Create crawler** : `c71-s3-crawler`, source `s3://observatoire-fraude-identite-input/curated/`, base `c71_glue_db`, puis **Run**.
5. **Athena** : dans Settings, mettre le bucket de sortie `s3://observatoire-fraude-identite-output/athena/`, puis coller les requêtes de `aws\athena_requetes.sql`.

À la fin : **End Lab**, pour ne pas consommer le crédit.

## 7. Envoyer sur GitHub à la fin

Dans GitHub Desktop :

1. Vérifier la liste des fichiers modifiés. `data\brut`, `data\traite` et `.venv` n'y sont pas : le `.gitignore` les exclut.
2. Écrire un message de commit (en bas à gauche), puis **Commit to main**.
3. **Push origin**.

Le push déclenche la chaîne CI. Les résultats sont dans l'onglet **Actions** du dépôt sur GitHub : qualité du code, tests, Kafka, puis rapport CML et artefact.
