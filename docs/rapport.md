# Rapport d'analyse

**Projet :** Observatoire de la fraude et du vol d'identité
**Auteur :** Rabi
**Données :** collecte du 6 décembre 2026

---

## 1. Ce qu'on a collecté

| Source | Volume | Période |
|---|---|---|
| Signalements du Centre antifraude | 350 361 lignes | 2 janvier 2021 au 29 septembre 2025 |
| Statistiques policières (StatCan) | 660 valeurs, 11 territoires | 2011 à 2025 |
| Catalogue des fuites de données | 1 000 fuites vérifiées, 13,2 milliards de comptes exposés | Fuites survenues de 2007 à 2026 |
| Site du Centre antifraude | 81 fiches de fraude, 57 nouvelles | Pages en ligne le 6 décembre 2026 |

Aucun doublon d'identifiant ni aucune date invalide n'a été trouvé dans le fichier du Centre antifraude.

## 2. Portrait des données

### Les signalements baissent, la part de l'identité reste élevée

![Signalements mensuels](figures/01_signalements_mensuels.png)

| Année | Signalements | Atteintes à l'identité | Part |
|---|---|---|---|
| 2021 | 107 796 | 48 780 | 45,3 % |
| 2022 | 93 091 | 40 236 | 43,2 % |
| 2023 | 64 016 | 24 813 | 38,8 % |
| 2024 | 51 728 | 18 379 | 35,5 % |
| 2025 (jusqu'en septembre) | 33 730 | 12 943 | 38,4 % |

Les signalements ont fondu de plus de moitié depuis 2021. Ça ne prouve pas qu'il y a moins de fraudes : les canaux de signalement ont beaucoup bougé (le site web représentait 65 % des signalements en 2021, 37 % en 2023 et 58 % en 2025), et beaucoup de victimes ne signalent jamais. La part des atteintes à l'identité, elle, reste autour de 40 %.

### Le Québec est surreprésenté

| Province | Atteintes à l'identité signalées |
|---|---|
| Ontario | 43 354 |
| **Québec** | **42 543** |
| Colombie-Britannique | 13 815 |
| Alberta | 10 968 |

Le Québec signale presque autant d'atteintes à l'identité que l'Ontario, qui a pourtant environ 75 % plus d'habitants. Les données de la police confirment la tendance :

![Police](figures/02_police_fraude_identite.png)

En 2025, la fraude à l'identité déclarée par la police atteint **60,5 cas pour 100 000 habitants au Québec** et **75,0 à Montréal**, contre 53,4 au Canada. Le sommet a été atteint en 2021 (82,5 au Québec), une période qui coïncide avec la pandémie et les demandes frauduleuses de prestations d'urgence.

### Qui est visé ?

Pour la fraude à l'identité, les 30 à 39 ans sont les plus touchés (16 383 signalements), suivis des 40 à 49 ans (13 482) et des 20 à 29 ans (11 287). C'est l'inverse de l'image habituelle de la fraude qui vise surtout les aînés : on vole l'identité de gens actifs, qui ont du crédit et des comptes.

### Les fuites de données

![Fuites](figures/03_fuites_par_annee.png)

474 des 1 000 fuites vérifiées exposent des données qui servent directement au vol d'identité (date de naissance, adresse, pièce d'identité, données bancaires).

## 3. Modèle 1 : triage des signalements

**Question :** dès la réception, ce signalement concerne-t-il une atteinte à l'identité ?

- Apprentissage : 283 266 signalements (avant juillet 2024). Test : 58 955 (après).
- Variables : canal de réception, province, méthode de sollicitation, genre, langue, tranche d'âge, victime ou tentative, mois, jour de la semaine.

![Comparaison](figures/04_triage_modeles.png)

| Modèle | Exactitude équilibrée | Précision | Rappel | F1 | AUC |
|---|---|---|---|---|---|
| Référence naïve | 0,500 | - | 0,000 | 0,000 | 0,500 |
| Régression logistique | 0,815 | 0,703 | 0,843 | 0,766 | 0,889 |
| **Gradient boosting** | **0,835** | **0,753** | 0,832 | **0,791** | **0,906** |

Matrice de confusion du gradient boosting sur la période de test : 18 328 atteintes à l'identité bien repérées, 3 698 manquées, 6 017 fausses alertes, 30 912 autres fraudes bien classées.

![Importance](figures/05_triage_importance.png)

**Lecture :** la méthode de sollicitation porte presque tout le signal. Une fraude d'identité arrive presque toujours avec une méthode « autre ou inconnue » : la victime découvre qu'un compte a été ouvert à son nom, sans savoir comment ses renseignements ont été pris. Le modèle s'en sert, ce qui est légitime à la réception, mais ça veut dire aussi qu'il dépend de la façon dont l'agent remplit ce champ.

## 4. Modèle 2 : perte d'argent chez les victimes

**Question :** cette victime a-t-elle perdu de l'argent ?

- Apprentissage : 186 423 victimes. Test : 40 988. 45 % des victimes de la période de test ont perdu de l'argent.

| Modèle | Exactitude équilibrée | Précision | Rappel | F1 | AUC |
|---|---|---|---|---|---|
| Référence naïve | 0,500 | - | 0,000 | 0,000 | 0,500 |
| Régression logistique | 0,893 | 0,829 | 0,948 | 0,884 | 0,951 |
| **Gradient boosting** | **0,895** | **0,830** | **0,950** | **0,886** | **0,955** |

**Mise en garde :** la catégorie de fraude explique l'essentiel. En creusant, on voit que le Centre antifraude n'inscrit **aucun montant** pour les fraudes d'identité, les renseignements personnels ni l'hameçonnage (0 $ sur 138 837 signalements). Le modèle apprend donc en partie une règle d'enregistrement, pas seulement un comportement de fraudeur. Pour un vrai projet prédictif, il faudrait refaire ce modèle sur les seules catégories où des pertes sont enregistrées.

## 5. Modèle 3 : prévision hebdomadaire

**Question :** combien de signalements d'identité la semaine prochaine ? Les fuites de données récentes aident-elles ?

- 170 semaines d'apprentissage, 65 semaines de test.
- Variables : signalements des 1, 2, 3, 4 et 8 semaines précédentes, moyennes sur 4 et 12 semaines, saison (sinus et cosinus de la semaine de l'année). Pour la deuxième version : comptes exposés dans des fuites d'identité au cours des 1 à 4 et 5 à 8 semaines précédentes.

| Modèle | MAE | RMSE | MAPE |
|---|---|---|---|
| Semaine précédente | 53,7 | 65,4 | 16,4 % |
| Moyenne des 4 dernières semaines | 55,1 | 69,0 | 17,2 % |
| **Ridge sans les fuites** | **48,4** | **61,1** | **15,7 %** |
| Ridge avec les fuites | 57,3 | 71,1 | 18,5 % |

![Prévision](figures/08_prevision_hebdomadaire.png)

**Lecture :** le modèle Ridge bat la référence d'environ 10 %. Ajouter les fuites de données **dégrade** la prévision. À l'échelle de la semaine et du pays, les grosses fuites ne se traduisent pas en signalements mesurables : les renseignements volés sont souvent revendus et utilisés des mois plus tard, et la victime ne fait pas le lien. C'est un résultat négatif, mais il répond clairement à la question.

## 6. Modèle 4 : regroupement des types de fraude (K-means)

Chaque catégorie de fraude (22 catégories de 500 signalements ou plus) est décrite par ses méthodes de sollicitation, ses canaux, les âges visés, sa part de victimes, sa part avec perte et sa perte médiane. K-means a retenu **4 groupes** (meilleure silhouette : 0,21 avec k = 4).

![Groupes](figures/09_groupes_fraudes.png)

| Groupe | Catégories | Profil |
|---|---|---|
| 1 | Fraude à l'identité, renseignements personnels | Victimes dans 92 % des cas, aucune perte inscrite, méthode inconnue dans 84 % des cas |
| 2 | Extorsion, service, faux enquêteur bancaire, urgence (grands-parents), prix, fausse facturation, récupération d'argent, subvention... | Appels directs dans 61 % des cas, plus de la moitié sont des tentatives déjouées |
| 3 | Contrefaçon | Cas à part : 98 % de victimes, presque toutes avec perte |
| 4 | Hameçonnage, placements, marchandise, emploi, sentimentale, harponnage, prêt... | Arrivent par les réseaux sociaux (25 %), les textos (21 %), le courriel (19 %) et Internet (18 %) |

Le regroupement retrouve sans qu'on le lui dise la séparation entre les atteintes à l'identité et les autres fraudes. C'est une bonne validation de la cible du modèle de triage.

## 7. Flux Kafka

Le producteur rejoue les signalements dans l'ordre des dates et publie la dernière fuite du catalogue. Le consommateur charge le modèle de triage, note chaque signalement et publie une alerte dans `fraude.alertes` quand la probabilité dépasse 0,7. Le test automatique de GitHub Actions fait passer 2 000 signalements réels dans un vrai Kafka à chaque envoi. Résultat du premier passage :

| Mesure | Valeur |
|---|---|
| Signalements traités | 2 000 |
| Débit | 555 messages par seconde |
| Alertes publiées (probabilité ≥ 0,7) | 717 |
| Alertes qui étaient vraiment des atteintes à l'identité | 622 (87 %) |

## 8. Limites

- **Fraudes signalées, pas fraudes réelles** : la baisse depuis 2021 peut venir d'un changement dans les habitudes de signalement.
- **Méthode souvent inconnue** : 29 % des signalements ont une méthode « autre ou inconnue », et ce champ pèse lourd dans le triage.
- **Pertes non inscrites** pour l'identité : on ne peut pas mesurer le coût du vol d'identité avec ce fichier.
- **Mise à jour trimestrielle** : le « direct » du flux Kafka est un rejeu. Seul le catalogue des fuites est vraiment en temps réel.
- **Fuites mondiales** : le catalogue ne dit pas combien de comptes canadiens sont touchés.

## 9. Éthique

- Les données sont anonymisées à la source. Le projet ne contient aucune donnée personnelle et ne fait aucune recherche par adresse courriel.
- Le modèle de triage sert à diriger un dossier vers la bonne équipe, jamais à juger une personne.
- Les régions et les groupes d'âge qui signalent plus ne sont pas forcément plus visés : ils peuvent simplement être mieux informés. On ne tire pas de conclusion sur un groupe à partir de ces chiffres seuls.

## 10. Pour la suite (projet de modèles prédictifs)

1. Refaire le modèle de perte sur les seules catégories où les pertes sont inscrites, et prédire le **montant** (régression sur le logarithme de la perte).
2. Prévoir par **province** plutôt qu'à l'échelle du pays.
3. Laisser tourner la collecte hebdomadaire pour mesurer la **dérive** des modèles quand le Centre antifraude publiera ses prochains trimestres.
4. Tester d'autres modèles de série temporelle (SARIMA, Prophet) contre le Ridge.
