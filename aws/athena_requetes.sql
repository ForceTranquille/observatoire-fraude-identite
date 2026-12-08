-- Requêtes Athena sur la base Glue « c71_glue_db » (créée par aws/glue_catalogue.py).
-- Emplacement des résultats : s3://observatoire-fraude-identite-output/athena/

-- 1. Volume et part des atteintes à l'identité par année
SELECT annee,
       COUNT(*)                                             AS signalements,
       SUM(CASE WHEN atteinte_identite THEN 1 ELSE 0 END)   AS atteintes_identite,
       ROUND(AVG(CASE WHEN atteinte_identite THEN 1.0 ELSE 0 END) * 100, 1) AS pct_identite
FROM c71_glue_db.signalements
GROUP BY annee
ORDER BY annee;

-- 2. Provinces les plus touchées par les atteintes à l'identité
SELECT province, COUNT(*) AS atteintes_identite
FROM c71_glue_db.signalements
WHERE atteinte_identite AND province NOT IN ('Inconnu', 'Hors Canada')
GROUP BY province
ORDER BY atteintes_identite DESC;

-- 3. Pertes par catégorie (victimes seulement)
SELECT categorie,
       COUNT(*)                     AS victimes,
       ROUND(SUM(perte), 0)         AS pertes_totales,
       ROUND(APPROX_PERCENTILE(perte, 0.5), 0) AS perte_mediane
FROM c71_glue_db.signalements
WHERE est_victime AND a_perte
GROUP BY categorie
ORDER BY pertes_totales DESC
LIMIT 15;

-- 4. Groupes d'âge visés par la fraude à l'identité
SELECT tranche_age, COUNT(*) AS signalements
FROM c71_glue_db.signalements
WHERE categorie = 'Identity Fraud' AND tranche_age NOT IN ('Inconnu', 'Entreprise', 'Décédé')
GROUP BY tranche_age
ORDER BY tranche_age;

-- 5. Méthodes de sollicitation : tentatives vs victimes
SELECT methode,
       SUM(CASE WHEN type_plainte = 'Attempt' THEN 1 ELSE 0 END) AS tentatives,
       SUM(CASE WHEN type_plainte = 'Victim'  THEN 1 ELSE 0 END) AS victimes
FROM c71_glue_db.signalements
GROUP BY methode
ORDER BY victimes DESC;

-- 6. Signalements sur un intervalle de dates (comme dans la série de scraping)
SELECT date_recue, categorie, province, type_plainte
FROM c71_glue_db.signalements
WHERE date_recue BETWEEN '2025-03-01' AND '2025-03-31'
  AND atteinte_identite
ORDER BY date_recue;

-- 7. Fuites de données qui exposent des renseignements d'identité, par année
SELECT YEAR(CAST(date_ajout AS DATE)) AS annee,
       COUNT(*)                        AS fuites,
       SUM(comptes_exposes)            AS comptes_exposes
FROM c71_glue_db.fuites
WHERE expose_identite
GROUP BY 1
ORDER BY 1;

-- 8. Fraude à l'identité déclarée par la police : Québec vs Canada
SELECT annee, geographie, valeur AS taux_100k
FROM c71_glue_db.police_identite
WHERE infraction = 'Fraude à l''identité'
  AND statistique = 'taux_100k'
  AND geographie IN ('Canada', 'Québec', 'Montréal')
ORDER BY annee, geographie;

-- 9. Contrôle de l'ETL Glue : la table du job c71-etl-job (signalements_glue) contre celle de pandas
SELECT g.annee,
       g.signalements                         AS signalements_glue,
       p.signalements                         AS signalements_pandas,
       g.atteintes_identite                   AS atteintes_glue,
       p.atteintes_identite                   AS atteintes_pandas
FROM (SELECT annee, COUNT(*) AS signalements,
             SUM(CASE WHEN atteinte_identite THEN 1 ELSE 0 END) AS atteintes_identite
      FROM c71_glue_db.signalements_glue GROUP BY annee) g
LEFT JOIN (SELECT annee, COUNT(*) AS signalements,
                  SUM(CASE WHEN atteinte_identite THEN 1 ELSE 0 END) AS atteintes_identite
           FROM c71_glue_db.signalements GROUP BY annee) p
  ON g.annee = p.annee
ORDER BY g.annee;
