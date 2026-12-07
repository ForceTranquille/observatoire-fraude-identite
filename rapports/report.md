# Rapport automatique : fraude et vol d'identité

_Généré le 2026-12-07 04:59 UTC par GitHub Actions._

## Collecte

- Signalements CAFC : **350 361** (2021-01-02 au 2025-09-29)

- Atteintes à l'identité : **145 151** (41.4%)

- Fuites de données vérifiées : 1000

- Statistiques policières : 660 valeurs

- Pages scrapées : 81 fiches, 57 nouvelles

## Triage : atteinte à l'identité ?

| Modèle | Exactitude équilibrée | Précision | Rappel | F1 | AUC |
|---|---|---|---|---|---|
| Référence naïve (classe la plus fréquente) | 0.500 | 0.000 | 0.000 | 0.000 | 0.500 |
| Régression logistique | 0.815 | 0.703 | 0.843 | 0.766 | 0.889 |
| Gradient boosting (arbres) | 0.835 | 0.753 | 0.832 | 0.790 | 0.906 |

![triage](../docs/figures/04_triage_modeles.png)

## Perte d'argent chez les victimes

| Modèle | Exactitude équilibrée | Précision | Rappel | F1 | AUC |
|---|---|---|---|---|---|
| Référence naïve (classe la plus fréquente) | 0.500 | 0.000 | 0.000 | 0.000 | 0.500 |
| Régression logistique | 0.893 | 0.829 | 0.948 | 0.884 | 0.951 |
| Gradient boosting (arbres) | 0.895 | 0.830 | 0.950 | 0.886 | 0.955 |

## Prévision hebdomadaire (erreur absolue moyenne, en signalements)

- semaine_precedente : MAE 53.68, RMSE 65.37
- moyenne_4_semaines : MAE 55.1, RMSE 68.96
- ridge_sans_fuites : MAE 48.41, RMSE 61.12
- ridge_avec_fuites : MAE 57.28, RMSE 71.14

![prevision](../docs/figures/08_prevision_hebdomadaire.png)

## Regroupement : 4 groupes de fraudes
