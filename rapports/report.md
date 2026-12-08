# Rapport de collecte : fraude et vol d'identité
_Généré le 2026-12-08 04:42 UTC par GitHub Actions._

## Sources

| Source | Type | Volume | Origine |
|---|---|---|---|
| Centre antifraude du Canada | Fichier CSV | 350 361 signalements (2021-01-02 au 2025-09-29) | telechargement |
| Statistique Canada | API | 660 valeurs (2011 à 2025) | api |
| Catalogue des fuites | API | 1001 fuites, dont 475 exposant l'identité | api |
| Site du Centre antifraude | Scraping | 81 fiches, 57 nouvelles | site |

## Chiffres clés

- Atteintes à l'identité : 145 151 (41.4% des signalements)
- Victimes : 227 411, tentatives : 114 810
- Pertes déclarées : 2.69 milliard $
- Signalements au Québec : 71 813

![Signalements mensuels](https://raw.githubusercontent.com/ForceTranquille/observatoire-fraude-identite/main/docs/figures/01_signalements_mensuels.png)

## Par année

| Année | Signalements | Atteintes à l'identité | Part |
|---|---|---|---|
| 2021 | 107 796 | 48 780 | 45.3% |
| 2022 | 93 091 | 40 236 | 43.2% |
| 2023 | 64 016 | 24 813 | 38.8% |
| 2024 | 51 728 | 18 379 | 35.5% |
| 2025 | 33 730 | 12 943 | 38.4% |

## Dernier passage Kafka

- 5000 signalements consommés, 1995 alertes identité, 0 rejetés
