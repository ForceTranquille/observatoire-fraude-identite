# Rapport

**Projet :** Observatoire de la fraude et du vol d'identité
**Auteur :** Rabi
**Données :** collecte du 6 décembre 2026

---

## 1. Ce qu'on a collecté

| Source | Type | Volume | Période |
|---|---|---|---|
| Signalements du Centre antifraude | Fichier CSV (75 Mo) | 350 361 lignes | 2 janvier 2021 au 29 septembre 2025 |
| Statistiques policières (StatCan) | API | 660 valeurs, 11 territoires | 2011 à 2025 |
| Catalogue des fuites de données | API | 1 000 fuites vérifiées, 13,2 milliards de comptes exposés | Fuites survenues de 2007 à 2026 |
| Site du Centre antifraude | Scraping | 81 fiches de fraude, 57 nouvelles | Pages en ligne le 6 décembre 2026 |
| Population par province (StatCan, 17-10-0009-01) | Fichier JSON | 13 provinces et territoires, 41 608 982 habitants | 1er juillet 2025 |
| Transactions par carte (ULB, ODbL) | Base PostgreSQL | 284 807 transactions, dont 492 fraudes | Septembre 2013 |
| Catalogue des fuites, en documents | Base MongoDB | 1 002 documents, 163 types de données | Même catalogue que l'API |

Le fichier du Centre antifraude ne contenait ni doublon d'identifiant ni date invalide. La collecte complète a aussi été relancée dans GitHub Actions, directement aux sources, et a donné exactement les mêmes chiffres.

## 2. Les signalements baissent, la part de l'identité reste élevée

![Signalements mensuels](figures/01_signalements_mensuels.png)

| Année | Signalements | Atteintes à l'identité | Part |
|---|---|---|---|
| 2021 | 107 796 | 48 780 | 45,3 % |
| 2022 | 93 091 | 40 236 | 43,2 % |
| 2023 | 64 016 | 24 813 | 38,8 % |
| 2024 | 51 728 | 18 379 | 35,5 % |
| 2025 (janvier à septembre) | 33 730 | 12 943 | 38,4 % |

Le nombre de signalements a fondu de plus de moitié entre 2021 et 2024. Ça ne prouve pas qu'il y a moins de fraudes. Les canaux de signalement ont beaucoup bougé (le site web représentait 65 % des signalements en 2021, 37 % en 2023 et 58 % en 2025), et beaucoup de victimes ne signalent jamais rien. La part des atteintes à l'identité, elle, reste autour de 40 %.

## 3. Le Québec est surreprésenté

![Par province](figures/04_identite_par_province.png)

Le Québec signale presque autant d'atteintes à l'identité que l'Ontario (42 543 contre 43 354), alors que l'Ontario compte environ 75 % plus d'habitants. Les données de la police vont dans le même sens :

![Police](figures/02_police_fraude_identite.png)

En 2025, la fraude à l'identité déclarée par la police atteint 60,5 cas pour 100 000 habitants au Québec et 75,0 à Montréal, contre 53,4 au Canada. Le sommet a été atteint en 2021 (82,5 au Québec), une période qui coïncide avec la pandémie et les demandes frauduleuses de prestations d'urgence.

## 4. Qui est visé ?

![Âges](figures/05_identite_par_age.png)

Pour la fraude à l'identité, les 30 à 39 ans sont les plus touchés (16 383 signalements), devant les 40 à 49 ans (13 482) et les 20 à 29 ans (11 287). C'est l'inverse de l'image habituelle d'une fraude qui viserait surtout les aînés : on vole l'identité de gens actifs, qui ont du crédit et des comptes.

La méthode de sollicitation est « autre ou inconnue » dans 93 % des fraudes à l'identité : la victime découvre qu'un compte a été ouvert à son nom sans savoir comment ses renseignements ont été pris.

## 5. Les pertes

Les victimes ont déclaré 2,69 milliards $ de pertes. Les placements frauduleux arrivent loin devant (1,38 milliard $), suivis des fraudes sentimentales (293 M$) et du harponnage (282 M$).

Le Centre antifraude n'inscrit aucun montant pour la fraude à l'identité, les renseignements personnels et l'hameçonnage : 0 $ sur 138 837 signalements. Le fichier permet donc de mesurer la fréquence du vol d'identité, pas son coût.

## 6. Les fuites de données

![Fuites](figures/03_fuites_par_annee.png)

474 des 1 000 fuites vérifiées exposent des données qui servent directement au vol d'identité : date de naissance, adresse, pièce d'identité ou données bancaires. Le catalogue ne dit pas combien de comptes canadiens sont touchés.

## 7. Requêtes SQL

Les mêmes analyses tournent dans SQLite (`python -m io_d.mod_bd`, résultats dans `rapports/resultats_sql.md`) et dans Athena (`aws/athena_requetes.sql`). Par exemple, la recherche sur un intervalle de dates, comme dans la série d'exercices de scraping, donne 1 857 atteintes à l'identité signalées en mars 2025.

## 8. Kafka

`producer.py` rejoue les signalements dans l'ordre des dates et publie la dernière fuite du catalogue. `consumer.py` s'abonne aux topics, valide chaque message, tient des compteurs par province et par catégorie, publie une alerte dans `fraude.alertes` pour chaque atteinte à l'identité et écrit les messages en lots JSON Lines, prêts pour S3. Le test automatique de GitHub Actions fait passer 2 000 vrais signalements dans un vrai Kafka à chaque envoi de code. Résultat du passage du 7 décembre 2026 :

| Mesure | Valeur |
|---|---|
| Signalements consommés | 2 000 |
| Messages rejetés | 0 |
| Débit | 536 messages par seconde |
| Alertes d'identité publiées dans `fraude.alertes` | 835 |
| Victimes / signalements avec perte | 1 325 / 529 |

## 9. AWS

`aws/mod_s3.py` crée les deux buckets (`observatoire-fraude-identite-input` et `-output`), puis envoie les copies brutes dans `raw/`, les tables Parquet dans `curated/` et les lots Kafka dans `flux/`. Chaque table est remplacée à chaque envoi, pour éviter qu'Athena compte des lignes en double. `aws/mod_glue.py` crée la base `c71_glue_db`, le job `c71-etl-job`, le crawler `c71-s3-crawler` et le workflow `c71-glue-workflow` : chaque lundi, un déclencheur lance le job, puis un second lance le crawler quand le job a réussi. `aws/mod_athena.py` exécute les neuf requêtes (la dernière compare la table du job Glue, `signalements_glue`, à celle de pandas) et écrit les résultats dans le bucket de sortie.

## 10. Du jeu tabulaire au modèle

Toutes les sources ont été jointes sur chaque signalement, ce qui donne une table de 350 361 lignes, 19 variables X1 … X19 et une cible y (1 si c'est une atteinte à l'identité, 41,4 % des cas). Le fournisseur de données la livre en CSV et en JSON, découpée en 280 289 lignes d'entraînement et 70 072 de test.

Sur le test, le meilleur modèle (gradient boosting) atteint une AUC de 0,933, contre 0,907 pour une régression logistique. Deux biais de saisie limitent la portée de ce score :
- le Centre n'inscrit presque jamais de perte pour une fraude d'identité, donc la perte a été écartée du modèle ;
- le moyen utilisé est souvent « Inconnu » pour ces fraudes. Sans cette variable, l'AUC tombe à 0,756.

Les détails sont dans [`preparation_modele.md`](preparation_modele.md).

Dans PostgreSQL, les 284 807 transactions par carte montrent un taux de fraude de 0,173 %, qui monte à 1,7 % la 3e heure de la journée. Dans MongoDB, les adresses courriel et les mots de passe sont les données les plus souvent exposées par les fuites.

## 11. Limites

- **Fraudes signalées, pas fraudes réelles** : la baisse depuis 2021 peut venir d'un changement dans les habitudes de signalement.
- **Méthode souvent inconnue** : 34 % des signalements n'ont pas de méthode connue.
- **Pertes non inscrites** pour l'identité : impossible d'en mesurer le coût avec ce fichier.
- **Mise à jour trimestrielle** : le flux Kafka rejoue l'historique. Seul le catalogue des fuites est vraiment en temps réel.
- **Fuites mondiales** : on ne sait pas quelle part touche des Canadiens.

## 12. Éthique

- Les données sont anonymisées à la source. Le projet ne contient aucune donnée personnelle et ne fait aucune recherche par adresse courriel.
- Une région ou un groupe d'âge qui signale plus n'est pas forcément plus visé : il peut simplement être mieux informé. On ne tire pas de conclusion sur un groupe à partir de ces chiffres seuls.
