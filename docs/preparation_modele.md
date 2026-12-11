# Des sources au modèle prédictif : le jeu tabulaire X1 … XN, y

Le cours présente la collecte comme la première tâche d'une chaîne plus longue :

```
T1 collecte  >>  T2 EDA  >>  T3 prétraitement  >>  T4 développement du modèle
```

Les sources arrivent sous des formes différentes : fichiers CSV et JSON, API, scraping, flux Kafka, bases de données. Un modèle prédictif, lui, attend **une seule table** : une ligne par observation, des variables explicatives X1 … XN et une cible y. Le modèle f apprend sur 80 % des lignes et on mesure ce qu'il vaut sur les 20 % qu'il n'a jamais vus.

```
{X1 … XN}  ->  f(X)  ->  ŷ (prédiction)
```

Ce document décrit comment le projet passe de ses sources à cette table, puis au modèle f.

## La question posée

**Observation :** un signalement reçu par le Centre antifraude.
**Cible y :** 1 si c'est une atteinte à l'identité (fraude à l'identité, vol de renseignements personnels, hameçonnage), 0 sinon.

Dit autrement : avec ce qu'on sait d'un signalement au moment où il arrive, peut-on reconnaître une atteinte à l'identité ? Un tel modèle servirait par exemple à trier les signalements à traiter en priorité.

## T1 : les sources jointes sur chaque signalement

`utils/mod_pretraitement.py`, fonction `assembler()`.

| Variable | Source | Type de collecte |
|---|---|---|
| province, tranche d'âge, genre, langue, canal, moyen utilisé, type de plainte, nombre de victimes, perte, date | Centre antifraude | Fichier CSV |
| `population_province` | Statistique Canada, 17-10-0009-01 | Fichier JSON |
| `taux_police_canada` : fraude à l'identité déclarée par la police, pour 100 000 habitants. C'est le dernier taux publié au moment du signalement : celui de l'année précédente, puisque Statistique Canada publie l'année A en A+1 | Statistique Canada, 35-10-0177 | API |
| `comptes_exposes_4_semaines` : comptes exposés par des fuites d'identité rendues publiques dans les 28 jours avant le signalement | Have I Been Pwned | API |
| `nouvelles_cafc_30_jours` : alertes et communiqués publiés par le Centre dans les 30 jours avant | Site du Centre antifraude | Scraping |

Les fenêtres de temps ne regardent que **le passé** du signalement, le jour même exclu : au moment de prédire, on ne connaîtrait pas encore les fuites des jours suivants. Pour la même raison, le taux de la police est celui déjà publié. Si une source manque, sa colonne est quand même créée et remplie de 0. Le jeu garde ainsi toujours les mêmes 19 variables, dans le même ordre.

**La catégorie de fraude n'est pas une variable.** La cible en est tirée : la garder dans X reviendrait à donner la réponse au modèle.

**Le flux (stream).** Les signalements peuvent aussi venir du flux Kafka plutôt que du fichier : le consumer écrit chaque lot dans `donnees/flux/signalements/`, et `python -m utils.mod_pretraitement --source flux` construit la même table à partir de ces lots.

## T2 : l'analyse exploratoire (EDA)

`utils/mod_eda.py`. L'EDA regarde la table assemblée **avant** de la corriger, et écrit `rapports/eda.md` et `rapports/eda.json`. Sur les données complètes :

- 350 361 signalements, 0 doublon d'identifiant ;
- y = 1 pour **41,4 %** des signalements : les deux classes sont assez équilibrées ;
- beaucoup de valeurs « Inconnu » : moyen utilisé, tranche d'âge, genre, langue et province (23,5 % de provinces inconnues) ;
- la part de y = 1 varie beaucoup selon le moyen utilisé : 76,9 % quand il est inconnu, 71,1 % par message texte, 13,3 % par appel direct ;
- la variable des nouvelles du Centre n'est pas nulle pour 28,2 % des signalements, mais elle vaut 0 partout avant octobre 2021 : le site ne garde ses communiqués que depuis cette date. Elle marque donc en partie la période.

## T3 : le prétraitement

`utils/mod_pretraitement.py`, fonction `pretraiter()` :

- un signalement par identifiant, aucune valeur manquante à la sortie ;
- la date devient l'année, le mois et le jour de la semaine ;
- la perte, très asymétrique (quelques pertes de plusieurs millions), passe au logarithme (`log_perte`) ;
- l'âge devient un nombre (début de la tranche), avec `age_connu` qui dit s'il était connu ;
- les colonnes de contexte manquantes sont complétées : 0, ou la dernière valeur connue pour le taux de la police de l'année en cours ;
- les variables catégorielles restent en texte lisible. Leur encodage dépend du modèle, il se fait donc en T4.

## Le fournisseur de données

`io_d/mod_fournisseur.py` livre la table dans `donnees/fournisseur/` :

| Fichier | Contenu |
|---|---|
| `jeu_tabulaire.csv` | Toute la table : identifiant, X1 … X19, y |
| `jeu_tabulaire.jsonl.gz` | La même table en JSON, un objet par ligne (JSON Lines), compressée avec gzip : 4,4 Mo au lieu de 147. Un objet par ligne permet de lire la table morceau par morceau, au lieu d'un seul tableau à charger d'un bloc. pandas la relit avec `pd.read_json(chemin, lines=True)` |
| `entrainement.csv` | 80 % des lignes (280 289) |
| `test.csv` | les 20 % restants (70 072) |
| `dictionnaire.json` | Pour chaque colonne : son rôle (X1 … XN ou y), son type, sa source et son sens |

Le découpage est **stratifié** : la part de y = 1 est la même (41,4 %) dans les deux parties. Il est aussi **reproductible** (graine 42) : deux exécutions donnent les mêmes ensembles.

Le jeu part aussi dans AWS. Le bucket de sortie reçoit les fichiers sous `fournisseur/`. Le bucket d'entrée reçoit la table en Parquet sous `curated/jeu_tabulaire/`, que le crawler Glue transforme en table, interrogeable dans Athena.

## T4 : le développement du modèle f

`utils/mod_modele.py`. Le modèle apprend sur les 80 % et il est évalué sur les 20 %. Trois modèles sont comparés :

| Modèle | AUC ROC sur le test (données complètes) |
|---|---:|
| Référence : toujours prédire la classe la plus fréquente | 0,500 |
| Régression logistique (one-hot, variables numériques standardisées) | 0,907 |
| **Gradient boosting** (HistGradientBoosting de scikit-learn) | **0,933** |

L'AUC (aire sous la courbe ROC) vaut 0,5 pour un modèle qui répond au hasard et 1 pour un modèle parfait.

Le gradient boosting est retenu. Sur le test, il atteint une exactitude de 0,874, une précision de 0,888, un rappel de 0,797 et un F1 de 0,840. Il est enregistré dans `modeles/modele_identite.joblib`, et les résultats vont dans `rapports/modele.md`.

### Ce que ce score veut dire, et ce qu'il ne veut pas dire

- **La perte est écartée du modèle.** Le Centre antifraude n'inscrit presque jamais de montant pour une fraude d'identité : il y a une perte dans 1,9 % de ces signalements, contre 41 % pour les autres. Avec la perte, l'AUC monte à 0,956, mais seulement parce que la façon de saisir les signalements trahit la catégorie. C'est une fuite d'information. Le fournisseur livre quand même ces colonnes, avec une mise en garde dans le dictionnaire.
- **Le moyen utilisé reste la variable la plus forte, et il a lui aussi un biais de saisie.** Il est « Inconnu » dans beaucoup de fraudes d'identité (76,9 % de y = 1 dans ce cas), et l'hameçonnage se définit en partie par son moyen (courriel, texto). **Sans cette variable, l'AUC tombe à 0,756** (0,715 pour la régression logistique). Le score de 0,933 dit surtout que ces profils de signalements se reconnaissent bien. Il ne dit pas qu'on peut prévoir qui sera victime. Le dictionnaire signale ce biais.
- **Un découpage dans le temps donne un score un peu plus bas.** Le découpage 80/20 tire les lignes au hasard. Si on entraîne plutôt sur 2021 à 2024 et qu'on teste sur 2025, comme le ferait un modèle mis en service, l'AUC est de 0,912 au lieu de 0,933.
- Les variables de contexte (fuites, nouvelles, taux de la police) pèsent peu dans ce modèle : à elles toutes, elles ajoutent environ 0,004 d'AUC. Elles serviraient davantage dans un modèle qui prévoit le **nombre** d'atteintes par semaine et par province. C'est une autre table, que la même chaîne pourrait produire.

## Orchestration

| Où | Comment |
|---|---|
| `mod_main.py` | Étape [6/10] : T2, T3, fournisseur puis T4. Avec `--sans-modele`, le jeu est préparé sans développer le modèle |
| Airflow | Tâches `eda` >> `pretraitement` >> `modele` après `collecte`. `pretraitement` passe avant `verifier_aws`, pour que S3 reçoive le jeu. Paramètre `sans_modele` |
| Docker | `docker compose run --rm preparation` : T2, T3, fournisseur et T4 dans un conteneur |
| AWS | `fournisseur/` dans le bucket de sortie, `curated/jeu_tabulaire/` dans Glue et Athena |
| CI | Vérifie à chaque push que l'échantillon donne bien 2 400 lignes d'entraînement et 600 de test, puis publie le jeu et les rapports en artefact |

Les tâches ne sont pas toutes écrites dans le même langage : des commandes Bash (`debut`, `fin`), du Python (pandas, scikit-learn), du SQL (SQLite, PostgreSQL, Athena) et des agrégations MongoDB. Airflow les enchaîne toutes dans le même DAG.
