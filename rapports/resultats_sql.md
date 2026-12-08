# Résultats des requêtes SQL (SQLite local)

## part_identite_par_annee

```sql
SELECT annee, COUNT(*) AS signalements,
               SUM(atteinte_identite) AS atteintes_identite,
               ROUND(AVG(atteinte_identite) * 100, 1) AS pct_identite
        FROM signalements GROUP BY annee ORDER BY annee
```

|   annee |   signalements |   atteintes_identite |   pct_identite |
|--------:|---------------:|---------------------:|---------------:|
|    2021 |         107796 |                48780 |           45.3 |
|    2022 |          93091 |                40236 |           43.2 |
|    2023 |          64016 |                24813 |           38.8 |
|    2024 |          51728 |                18379 |           35.5 |
|    2025 |          33730 |                12943 |           38.4 |

## provinces_identite

```sql
SELECT province, COUNT(*) AS atteintes_identite
        FROM signalements
        WHERE atteinte_identite = 1 AND province NOT IN ('Inconnu', 'Hors Canada')
        GROUP BY province ORDER BY atteintes_identite DESC
```

| province                  |   atteintes_identite |
|:--------------------------|---------------------:|
| Ontario                   |                43354 |
| Québec                    |                42543 |
| Colombie-Britannique      |                13815 |
| Alberta                   |                10968 |
| Manitoba                  |                 3393 |
| Saskatchewan              |                 2279 |
| Nouvelle-Écosse           |                 2128 |
| Nouveau-Brunswick         |                 1708 |
| Terre-Neuve-et-Labrador   |                  716 |
| Île-du-Prince-Édouard     |                  386 |
| Yukon                     |                  122 |
| Territoires du Nord-Ouest |                   74 |
| Nunavut                   |                   45 |

## pertes_par_categorie

```sql
SELECT categorie, COUNT(*) AS victimes_avec_perte, ROUND(SUM(perte), 0) AS pertes_totales
        FROM signalements WHERE est_victime = 1 AND a_perte = 1
        GROUP BY categorie ORDER BY pertes_totales DESC LIMIT 10
```

| categorie         |   victimes_avec_perte |   pertes_totales |
|:------------------|----------------------:|-----------------:|
| Investments       |                 17132 |      1.38214e+09 |
| Romance           |                  4670 |      2.92695e+08 |
| Spear Phishing    |                  2737 |      2.81668e+08 |
| Job               |                  6406 |      1.43117e+08 |
| Service           |                  7767 |      9.03511e+07 |
| Extortion         |                  3089 |      8.62759e+07 |
| Inconnu           |                   946 |      6.19562e+07 |
| Bank Investigator |                  3216 |      6.01353e+07 |
| Other             |                   813 |      5.7626e+07  |
| Merchandise       |                 13576 |      5.04436e+07 |

## ages_fraude_identite

```sql
SELECT tranche_age, COUNT(*) AS signalements
        FROM signalements
        WHERE categorie = 'Identity Fraud' AND tranche_age NOT IN ('Inconnu', 'Entreprise', 'Décédé')
        GROUP BY tranche_age ORDER BY tranche_age
```

| tranche_age   |   signalements |
|:--------------|---------------:|
| 1-9           |             43 |
| 10-19         |           5821 |
| 100+          |             16 |
| 20-29         |          11287 |
| 30-39         |          16383 |
| 40-49         |          13482 |
| 50-59         |           9852 |
| 60-69         |           8454 |
| 70-79         |           2926 |
| 80-89         |            636 |
| 90-99         |             87 |

## methodes_sollicitation

```sql
SELECT methode,
               SUM(type_plainte = 'Attempt') AS tentatives,
               SUM(type_plainte = 'Victim') AS victimes
        FROM signalements GROUP BY methode ORDER BY victimes DESC
```

| methode                 |   tentatives |   victimes |
|:------------------------|-------------:|-----------:|
| Inconnu                 |         6262 |     108782 |
| Internet-social network |         7529 |      31682 |
| Direct call             |        49125 |      30966 |
| Internet                |         5248 |      27682 |
| Email                   |        24579 |      14344 |
| Text message            |        18972 |       9123 |
| Door to door/in person  |          490 |       3633 |
| Mail                    |         2361 |        983 |
| Video Call              |           49 |         90 |
| Television              |           20 |         62 |
| Print                   |           17 |         47 |
| Fax                     |          156 |         12 |
| Radio                   |            2 |          5 |

## intervalle_mars_2025

```sql
SELECT COUNT(*) AS atteintes_identite_mars_2025
        FROM signalements
        WHERE date_recue BETWEEN '2025-03-01' AND '2025-03-31' AND atteinte_identite = 1
```

|   atteintes_identite_mars_2025 |
|-------------------------------:|
|                           1857 |
