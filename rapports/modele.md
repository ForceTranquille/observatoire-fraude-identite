# Développement du modèle (T4)

Entraînement sur **280 289** signalements (80 %), évaluation sur **70 072** (20 %) jamais vus, avec 17 variables X.

| Modèle | Exactitude | Précision | Rappel | F1 | AUC ROC |
|---|---:|---:|---:|---:|---:|
| Référence (classe majoritaire) | 0,5857 | 0,0000 | 0,0000 | 0,0000 | 0,5000 |
| Régression logistique | 0,8481 | 0,8292 | 0,7975 | 0,8131 | 0,9073 |
| **Gradient boosting** | 0,8742 | 0,8881 | 0,7966 | 0,8399 | **0,9332** |

Modèle retenu : **Gradient boosting**, enregistré dans `modeles/modele_identite.joblib`.

La référence prédit toujours la classe la plus fréquente : son AUC de 0,5 est le niveau du hasard. Un modèle utile doit faire nettement mieux.

Variables écartées du modèle : log_perte, a_perte. Le Centre antifraude n'inscrit presque jamais de perte pour une fraude d'identité : la perte révèle la catégorie par la façon dont les signalements sont saisis (fuite d'information).

Le moyen utilisé par le fraudeur (`methode`) reste la variable la plus forte : l'hameçonnage se définit en partie par son moyen (courriel, texto), et la méthode est souvent inconnue pour une fraude d'identité. Le score dit donc surtout qu'on reconnaît bien ces profils de signalements.
