# 🛡️ Observatoire de la fraude et du vol d'identité

**Rapport de collecte** · 21 décembre 2026 à 19 h 50 UTC · GitHub Actions · v1.1.0

> ✅ **Collecte complète** : 7 sources sur 7.

## En bref

| Indicateur | Valeur |
|---|---:|
| Signalements au Centre antifraude | **350 361** |
| Atteintes à l'identité | **145 151** · 41,4 % |
| Victimes · tentatives | 227 411 · 114 810 |
| Pertes déclarées par les victimes | **2 687 420 244 $** |
| Signalements venant du Québec | 71 813 |
| Fuites de données exposant l'identité | 476 sur 1 004 |

## À retenir

- La part des atteintes à l'identité passe de **45,3 %** en 2021 à **38,4 %** en 2025 (jusqu'au 29/09).
- Le Québec compte **71 813** signalements, soit 20,5 % de l'ensemble des signalements.
- **38,2 %** des victimes ont perdu de l'argent; les pertes déclarées atteignent 2 687 420 244 $.
- Dans Kafka, 5 000 signalements ont été rejoués : 1 995 alertes d'identité, 0 message rejeté.

## Évolution par année

| Année | Signalements | | Atteintes à l'identité | Part |
|---|---:|---|---:|---:|
| 2021 | 107 796 | `████████████` | 48 780 | 45,3 % |
| 2022 | 93 091 | `██████████░░` | 40 236 | 43,2 % |
| 2023 | 64 016 | `███████░░░░░` | 24 813 | 38,8 % |
| 2024 | 51 728 | `██████░░░░░░` | 18 379 | 35,5 % |
| 2025 | 33 730 | `████░░░░░░░░` | 12 943 | 38,4 % |

_2025 : année partielle, données jusqu'au 2025-09-29._

![Signalements reçus par mois](https://raw.githubusercontent.com/ForceTranquille/observatoire-fraude-identite/main/docs/figures/01_signalements_mensuels.png)

## État de la chaîne

| Étape | État | Détail |
|---|:---:|---|
| Collecte (fichiers CSV et JSON, API, scraping) | ✅ | 7 sources |
| Nettoyage et DataFrames | ✅ | Tables Parquet dans `donnees/processed/` |
| SQL local et graphiques | ✅ | `rapports/resultats_sql.md`, `docs/figures/` |
| PostgreSQL (transactions par carte) | ✅ | 3 000 transactions, 492 fraudes (échantillon de démonstration) |
| MongoDB (fuites en documents) | ✅ | 1 004 documents, 163 types de données |
| EDA, prétraitement, jeu X1..XN et y (80/20) | ✅ | 350 361 lignes, 19 variables, 280 289 / 70 072 · `donnees/fournisseur/` |
| Modèle f (T4) | ✅ | gradient boosting : AUC 0.9332, F1 0.8399 sur les 20 % de test · `rapports/modele.md` |
| Kafka | ✅ | 5 000 messages lus, 0 rejeté, 1 995 alertes |
| AWS (S3, Glue, Athena) | ➖ | Non lancé pendant cette exécution (lab du cours) |

<details>
<summary><b>Sources et fichiers produits</b></summary>

| Source | Collecte | Volume | Période | Provenance |
|---|---|---:|---|---|
| Centre antifraude du Canada | Fichier CSV | 350 361 signalements | 2021-01-02 au 2025-09-29 | Téléchargé en direct |
| Statistique Canada (35-10-0177) | API | 660 valeurs | 2011 à 2025 | API interrogée en direct |
| Catalogue des fuites (Have I Been Pwned) | API | 1 004 fuites | — | API interrogée en direct |
| Statistique Canada (17-10-0009-01) | Fichier JSON | 13 provinces et territoires | au 2025-07-01 | Fichier JSON du dépôt |
| Transactions par carte (ULB, ODbL) | Base PostgreSQL | 3 000 transactions | septembre 2013 | Échantillon de démonstration |
| Catalogue des fuites | Base MongoDB | 1 004 documents | — | Enregistré puis relu par agrégation |
| Site du Centre antifraude | Scraping | 82 fiches, 57 nouvelles | — | Site lu en direct |

**Fichiers** : `donnees/processed/*.parquet` · `rapports/resultats_sql.md` · `rapports/bilan_collecte.json` · `docs/figures/` · `sortie.txt`. L'artefact de l'exécution les contient tous (onglet Actions).

</details>

---
<sub>Données publiques : Centre antifraude du Canada (signalements anonymisés), Statistique Canada, catalogue Have I Been Pwned, transactions anonymisées de l'ULB (licence ODbL). Aucune donnée personnelle n'est collectée. Projet 420-C71-BB, Collège de Bois-de-Boulogne.</sub>
