# Dossier de conception

**Projet :** Observatoire de la fraude et du vol d'identité
**Cours :** 420-C71-BB, Collecte de données, Collège de Bois-de-Boulogne
**Auteur :** Rabi

---

## 1. Domaine d'intérêt

La fraude à l'identité est une des formes de fraude qui progresse le plus vite au Canada. Le Bureau de la concurrence en a fait le thème du Mois de la prévention de la fraude en 2025. J'ai travaillé onze ans dans l'identification et les cartes d'identité biométriques : c'est un domaine que je connais de l'intérieur, et il y a beaucoup de données publiques à son sujet.

Le projet doit aussi servir de base à un projet de modèles prédictifs. Le sujet a donc été choisi pour avoir :

- une **cible claire** à prédire (atteinte à l'identité ou non, victime avec perte ou non);
- **beaucoup d'exemples** (350 000 signalements);
- de l'**historique** (2011 à 2025 côté police, 2021 à 2025 côté signalements);
- une **source en direct** pour le flux Kafka (le catalogue des fuites de données).

## 2. Besoins en données

| Besoin | Pourquoi | Source retenue |
|---|---|---|
| Chaque signalement de fraude, avec sa catégorie, sa méthode, l'âge de la victime, la province et la perte | Entraîner les modèles | Fichier CSV du Centre antifraude du Canada |
| Le nombre d'infractions d'identité déclarées par la police, par région, sur plusieurs années | Mettre les signalements en contexte et comparer le Québec au Canada | API de Statistique Canada |
| Les fuites de données récentes et les types de renseignements exposés | Tester si les fuites font monter les signalements d'identité | API du catalogue Have I Been Pwned |
| Le catalogue des stratagèmes connus et les alertes récentes | Relier les catégories du fichier aux fraudes décrites par les autorités | Scraping du site du Centre antifraude |

### Sources évaluées puis écartées

- **Données du SPVM (actes criminels)** : pas de catégorie liée à l'identité.
- **JSON caché derrière les sites (onglet Réseau du navigateur)** : écarté par principe. On utilise seulement des API publiées ou des pages autorisées par le `robots.txt`.

## 3. Notation du processus

Le processus est décrit avec un diagramme de flux (Mermaid), versionné dans `docs/diagrammes/workflow.mmd` :

![Workflow](figures/00_workflow.png)

### Les étapes, dans l'ordre

| # | Étape | Entrée | Sortie | Module |
|---|---|---|---|---|
| 1 | Trouver la ressource CSV la plus récente | API CKAN du portail ouvert | URL du CSV | `collecte/fichier_cafc.py` |
| 2 | Télécharger le fichier | URL | `data/brut/*.csv` (75 Mo) | `collecte/fichier_cafc.py` |
| 3 | Interroger StatCan | Coordonnées du tableau | Table longue (660 valeurs) | `collecte/api_statcan.py` |
| 4 | Lire le catalogue des fuites | API | Table des fuites | `collecte/api_fuites.py` |
| 5 | Vérifier le `robots.txt` puis scraper | Pages HTML | Fiches A-Z, nouvelles | `collecte/scraping_cafc.py` |
| 6 | Nettoyer et enrichir | Tables brutes | DataFrames propres | `nettoyage.py` |
| 7 | Enregistrer | DataFrames | `data/traite/*.parquet` | `pipeline.py` |
| 8 | Diffuser en flux | Parquet | Topics Kafka | `streaming/producteur.py` |
| 9 | Noter en direct | Topics | Alertes, lots JSON Lines | `streaming/consommateur.py` |
| 10 | Déposer et cataloguer | Parquet, lots | S3, Glue, Athena | `aws/` |
| 11 | Entraîner et évaluer | Parquet | Métriques, figures, modèle | `ml/entrainer.py` |

## 4. Modèle de données

Les objets métier sont dans `src/fraude/modeles.py` :

- `Signalement` (dataclass) : identifiant, date, canal, province, catégorie, méthode, genre, langue, tranche d'âge, type de plainte, nombre de victimes, perte. Propriétés calculées : `est_victime`, `a_perdu_de_l_argent`.
- `FuiteDonnees` (dataclass) : nom, dates, comptes exposés, types de données. Propriété `expose_identite`, vraie si la fuite contient des données qui servent au vol d'identité (date de naissance, pièce d'identité, passeport, adresse, compte bancaire, carte de crédit, questions de sécurité).
- `StatistiquePolice` (dataclass) : année, géographie, infraction, statistique, valeur.
- `FicheFraude` et `Nouvelle` (namedtuples, comme le `MeteoInfo` de la pratique de scraping).

### Variables dérivées au nettoyage

| Variable | Définition |
|---|---|
| `atteinte_identite` | Catégorie parmi : fraude à l'identité, renseignements personnels, hameçonnage, harponnage |
| `est_victime` | Type de plainte = « Victim » |
| `a_perte` | Perte > 0 $ |
| `annee`, `mois`, `jour_semaine`, `semaine` | Tirées de la date de réception |

### Problèmes trouvés dans le fichier brut et corrections

| Problème | Correction |
|---|---|
| Montants en texte (« $1,234.56 ») | Conversion en nombre, 0 si illisible |
| Tranches d'âge précédées d'une apostrophe (« '30 - 39 ») | Apostrophe retirée, format « 30-39 » |
| Cinq façons de dire « inconnu » (Not Available, Unknown, Not Specified...) | Une seule valeur : « Inconnu » |
| États américains mêlés aux provinces | Regroupés sous « Hors Canada » |
| Colonnes bilingues en double | On garde la version anglaise de chaque paire, renommée en français |

## 5. Choix techniques

| Besoin | Choix | Raison |
|---|---|---|
| Requêtes HTTP | `requests` + `Retry` | Reprises automatiques sur les erreurs 429 et 5xx |
| Analyse HTML | BeautifulSoup | Vu en cours, suffisant pour des pages statiques |
| Stockage intermédiaire | Parquet | Typé, compact, lu directement par Athena |
| Flux | Kafka en mode KRaft dans Docker | Pas de Zookeeper à gérer, même principe que vu en cours |
| Modèles | scikit-learn | Pipelines reproductibles, validation simple |
| Cloud | S3, Glue, Athena (boto3) | Le parcours vu en laboratoire |
| Automatisation | GitHub Actions + CML | Collecte et réentraînement chaque semaine, rapport publié automatiquement |

## 6. Plan de validation des modèles

- **Validation temporelle** : apprentissage sur les signalements reçus avant le 1er juillet 2024, test sur ceux d'après. Un découpage au hasard donnerait des résultats trop optimistes, puisque le modèle verrait le futur.
- **Pas de fuite de données** : le montant perdu et le nombre de victimes ne servent jamais de variables. Le modèle de triage ne voit pas la catégorie, puisque c'est ce qu'il prédit. Un test automatique vérifie ces règles (`tests/test_ml.py`).
- **Référence naïve obligatoire** : chaque modèle est comparé à une prédiction simple (classe la plus fréquente, ou « même chose que la semaine dernière »).
- **Mesures adaptées** : exactitude équilibrée, précision, rappel, F1 et AUC pour la classification. MAE, RMSE et MAPE pour la prévision. Silhouette pour le regroupement.
- **Importance des variables** par permutation, pour expliquer ce que le modèle utilise.

## 7. Respect des sites et éthique

- Lecture du `robots.txt` avant chaque page scrapée. Une réponse illisible fait arrêter le scraper.
- Deux secondes minimum entre deux requêtes vers le même site, et un user-agent qui dit qui on est.
- Une copie brute de chaque réponse, pour ne pas rappeler un site sans raison.
- Aucune donnée personnelle : signalements anonymisés à la source, et seulement le catalogue des fuites, jamais une recherche par adresse courriel.
- Aucun identifiant AWS dans le code.
