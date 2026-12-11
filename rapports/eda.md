# Analyse exploratoire (EDA) du jeu tabulaire

- **350 361 signalements**, 16 colonnes
- Période : 2021-01-02 au 2025-09-29
- Doublons d'identifiant : 0
- **Cible y = 1 (atteinte à l'identité) : 41.4 %** des signalements. Les deux classes sont assez équilibrées.

## Valeurs manquantes ou « Inconnu »

| Colonne | Manquantes |
|---|---:|
| methode | 34.2 % |
| tranche_age | 29.9 % |
| genre | 26.4 % |
| langue | 25.7 % |
| population_province | 24.2 % |
| province | 23.5 % |
| type_plainte | 0.5 % |

## Lien entre les variables numériques et la cible

Corrélation de Pearson avec y (proche de 0 : peu de lien linéaire).

| Variable | Corrélation |
|---|---:|
| nb_victimes | 0.196 |
| population_province | 0.114 |
| taux_police_canada | 0.065 |
| perte | -0.047 |
| comptes_exposes_4_semaines | 0.038 |
| nouvelles_cafc_30_jours | -0.038 |

## Part de y = 1 selon province

| province | Signalements | y = 1 |
|---|---:|---:|
| Québec | 71 813 | 59.2 % |
| Île-du-Prince-Édouard | 904 | 42.7 % |
| Ontario | 102 210 | 42.4 % |
| Colombie-Britannique | 33 958 | 40.7 % |
| Alberta | 28 044 | 39.1 % |
| Nouvelle-Écosse | 5 684 | 37.4 % |
| Saskatchewan | 6 219 | 36.6 % |
| Nouveau-Brunswick | 4 668 | 36.6 % |

## Part de y = 1 selon tranche_age

| tranche_age | Signalements | y = 1 |
|---|---:|---:|
| 10-19 | 10 629 | 71.9 % |
| 30-39 | 45 888 | 53.3 % |
| 40-49 | 40 085 | 50.8 % |
| 20-29 | 37 165 | 48.1 % |
| 50-59 | 36 854 | 45.6 % |
| 60-69 | 40 389 | 40.2 % |
| 70-79 | 25 233 | 31.4 % |
| Inconnu | 104 676 | 30.0 % |

## Part de y = 1 selon genre

| genre | Signalements | y = 1 |
|---|---:|---:|
| Male | 126 435 | 46.0 % |
| Female | 131 035 | 42.4 % |
| Inconnu | 92 597 | 33.9 % |

## Part de y = 1 selon langue

| langue | Signalements | y = 1 |
|---|---:|---:|
| French | 66 303 | 62.4 % |
| English | 193 984 | 39.9 % |
| Inconnu | 90 074 | 29.4 % |

## Part de y = 1 selon canal

| canal | Signalements | y = 1 |
|---|---:|---:|
| Phone | 124 929 | 49.5 % |
| CAFC Website | 186 878 | 40.4 % |
| NCFRS | 15 541 | 34.6 % |
| Email | 22 372 | 10.5 % |
| Other | 552 | 3.6 % |

## Part de y = 1 selon methode

| methode | Signalements | y = 1 |
|---|---:|---:|
| Inconnu | 119 940 | 76.9 % |
| Text message | 28 227 | 71.1 % |
| Email | 39 304 | 40.9 % |
| Door to door/in person | 4 330 | 40.8 % |
| Mail | 3 444 | 27.6 % |
| Direct call | 81 723 | 13.3 % |
| Internet | 33 356 | 4.9 % |
| Internet-social network | 39 565 | 3.9 % |

## Part de y = 1 selon type_plainte

| type_plainte | Signalements | y = 1 |
|---|---:|---:|
| Victim | 227 411 | 48.5 % |
| Attempt | 114 810 | 29.9 % |
| Inconnu | 1 671 | 7.5 % |
| Other | 6 469 | 5.8 % |
