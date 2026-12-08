# Conception UML 2

Sept diagrammes décrivent le projet. Chaque diagramme existe en deux versions : le fichier `.mmd` (Mermaid), que GitHub affiche directement ci-dessous, et une image `.png` pour la présentation et le rapport.

Pour régénérer les images : `mmdc -i 02_classes.mmd -o 02_classes.png -c config.json -b white -s 2` (Mermaid CLI).

| Diagramme | Type UML 2 | Ce qu'il montre |
|---|---|---|
| [Cas d'utilisation](#1-cas-dutilisation) | Comportement | Qui utilise le système et pour quoi |
| [Classes](#2-classes) | Structure | Les objets du domaine (`modeles.py`) et le traitement Kafka |
| [Séquence](#3-séquence) | Interaction | Ce qui se passe quand on lance `python main.py` |
| [Activité](#4-activité) | Comportement | Les 8 étapes de `main.py` et ses décisions |
| [Composants](#5-composants) | Structure | Les modules Python et leurs interfaces externes |
| [Déploiement](#6-déploiement) | Structure | Où tourne chaque partie : poste Windows, GitHub, AWS |
| [États](#7-états) | Comportement | Le parcours d'un message dans le consumer Kafka |

Mermaid n'a pas de syntaxe native pour les cas d'utilisation, les composants, le déploiement et l'activité. Ces quatre diagrammes reprennent la notation UML avec des stéréotypes (`«include»`, `«composant»`, `«nœud»`, `«artefact»`) sur un graphe Mermaid.

## 1. Cas d'utilisation

```mermaid
%% UML 2 - Diagramme de cas d'utilisation (acteurs à gauche et à droite, système au centre)
flowchart LR
    DEV(["👤 Développeur<br/>(Rabi)"])
    PROF(["👤 Professeur<br/>(lecteur des livrables)"])
    GH(["⚙️ GitHub Actions<br/>(acteur système)"])
    subgraph SYS["Système : Observatoire de la fraude et du vol d'identité"]
        UC1(["Collecter les données<br/>(fichier, API, scraping)"])
        UC2(["Nettoyer et analyser<br/>(DataFrames, SQL)"])
        UC3(["Diffuser les signalements<br/>en continu (Kafka)"])
        UC4(["Charger dans le nuage<br/>(S3, Glue, Athena)"])
        UC5(["Lancer toute la chaîne<br/>(python main.py)"])
        UC6(["Publier une version<br/>(étiquette v1.0.0)"])
        UC7(["Consulter le rapport,<br/>les artefacts et la Release"])
    end
    DEV --- UC5
    DEV --- UC6
    UC5 -. "«include»" .-> UC1
    UC5 -. "«include»" .-> UC2
    UC5 -. "«include»" .-> UC3
    UC5 -. "«include»" .-> UC4
    GH --- UC5
    GH --- UC6
    PROF --- UC7
    DEV --- UC7
```

## 2. Classes

`Signalement`, `FuiteDonnees` et `StatistiquePolice` sont des dataclasses; `FicheFraude` et `Nouvelle` sont des namedtuples (contenu vu en cours). Le producer publie des messages JSON; `Signalement.depuis_message()` sert au consumer pour valider chacun d'eux.

```mermaid
classDiagram
    direction TB
    class Signalement {
        <<dataclass>>
        +identifiant : int
        +date_recue : date
        +canal : str
        +province : str
        +categorie : str
        +methode : str
        +genre : str
        +langue : str
        +tranche_age : str
        +type_plainte : str
        +nb_victimes : int
        +perte : float
        +est_victime() bool
        +a_perdu_de_l_argent() bool
        +atteinte_identite() bool
        +depuis_message(message: dict)$ Signalement
    }
    class FuiteDonnees {
        <<dataclass>>
        +nom : str
        +date_fuite : date
        +date_ajout : date
        +comptes_exposes : int
        +types_donnees : tuple
        +verifiee : bool
        +expose_identite() bool
    }
    class StatistiquePolice {
        <<dataclass>>
        +annee : int
        +geographie : str
        +infraction : str
        +statistique : str
        +valeur : float
    }
    class FicheFraude {
        <<namedtuple>>
        +titre
        +lettre
        +url
    }
    class Nouvelle {
        <<namedtuple>>
        +titre
        +url
        +date_publication
    }
    class Traitement {
        +alertes : KafkaProducer
        +stats : Counter
        +par_province : Counter
        +par_categorie : Counter
        +lot : list
        +recevoir(message: dict)
        +vider()
        +bilan(duree: float) dict
    }
    class pipeline {
        <<module>>
        +executer(echantillon, hors_ligne) dict
    }
    class producer {
        <<module>>
        +executer(serveur, limite) dict
    }
    class consumer {
        <<module>>
        +ignorer_arriere(serveur)
        +executer(serveur, max_messages) dict
    }
    pipeline ..> FuiteDonnees : crée
    pipeline ..> StatistiquePolice : crée
    pipeline ..> FicheFraude : crée
    pipeline ..> Nouvelle : crée
    producer ..> consumer : messages JSON via Kafka
    consumer *-- Traitement : utilise
    Traitement ..> Signalement : valide
```

## 3. Séquence

Les fragments `alt` montrent les deux branches : Kafka et AWS disponibles, ou étape sautée avec un avertissement.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Développeur
    participant Main as main.py
    participant Pipe as pipeline
    participant Src as Sources web<br/>(CKAN, StatCan, HIBP, site CAFC)
    participant SQL as SQLite
    participant K as Kafka (Docker)
    participant S3 as AWS S3
    participant Glue as AWS Glue
    participant Ath as AWS Athena
    Dev->>Main: python main.py
    Main->>Pipe: executer()
    Pipe->>Src: fichier CSV, 2 API, scraping
    Src-->>Pipe: données brutes
    Pipe-->>Main: bilan + tables Parquet
    Main->>SQL: 6 requêtes
    SQL-->>Main: résultats
    alt Kafka joignable sur localhost:9092
        Main->>K: producer : 5 000 signalements
        K-->>Main: consumer : bilan + alertes
    else Kafka arrêté
        Main-->>Dev: WARN, étape sautée
    end
    alt identifiants du lab valides
        Main->>S3: buckets -input / -output, données
        Main->>Glue: job c71-etl-job, puis crawler
        Glue->>S3: curated/signalements_glue/
        Main->>Ath: 9 requêtes SQL
        Ath->>S3: CSV dans le bucket -output
        Main->>S3: relecture du CSV
    else pas d'identifiants
        Main-->>Dev: WARN, étapes AWS sautées
    end
    Main-->>Dev: tableaux, report.md, sortie.txt
```

## 4. Activité

```mermaid
%% UML 2 - Diagramme d'activité de main.py
flowchart TD
    D((●)) --> A1[1. Collecte : fichier, API, scraping]
    A1 --> Q1{Source manquante ?}
    Q1 -- oui --> E1[Ligne ERR, la chaîne continue]
    Q1 -- non --> A2
    E1 --> A2[2. Graphiques]
    A2 --> A3[3. Requêtes SQL locales]
    A3 --> Q2{Kafka joignable ?}
    Q2 -- oui --> A4[4. Producer puis consumer]
    Q2 -- non --> W1[WARN : étape sautée]
    A4 --> Q3
    W1 --> Q3{Identifiants AWS valides ?}
    Q3 -- oui --> A5[5. S3] --> A6[6. Glue : job puis crawler] --> A7[7. Athena et relecture du CSV]
    Q3 -- non --> W2[WARN : étapes 5 à 7 sautées]
    A7 --> A8
    W2 --> A8[8. Rapport, sortie.txt, tableaux]
    A8 --> Q4{Erreur ?}
    Q4 -- oui --> F1((◉ code 1))
    Q4 -- non --> F0((◉ code 0))
```

## 5. Composants

```mermaid
%% UML 2 - Diagramme de composants
flowchart LR
    subgraph APP["«composant» Application Python (src/fraude)"]
        COL["«composant»<br/>collecte<br/>http · fichier_cafc<br/>api_statcan · api_fuites<br/>scraping_cafc"]
        NET["«composant»<br/>nettoyage · modeles"]
        PIPE["«composant»<br/>pipeline"]
        ANA["«composant»<br/>sql_local · visualisation<br/>rapport_cml · affichage"]
        STR["«composant»<br/>streaming<br/>producer · consumer"]
        SVC["«composant»<br/>services"]
    end
    AWSC["«composant»<br/>aws/<br/>envoyer_s3 · glue_catalogue<br/>athena_executer · glue_job_etl"]
    MAIN["«composant»<br/>main.py"]
    MAIN --> PIPE & ANA & STR & SVC & AWSC
    PIPE --> COL & NET
    COL -- "HTTP" --> WEB[("«interface»<br/>Sites et API publics")]
    STR -- "port 9092" --> KAFKA[("«interface»<br/>Broker Kafka")]
    AWSC -- "boto3" --> AWS[("«interface»<br/>S3 · Glue · Athena")]
```

## 6. Déploiement

```mermaid
%% UML 2 - Diagramme de déploiement
flowchart TB
    subgraph PC["«nœud» Poste Windows (Rabi)"]
        PY["«artefact»<br/>Python 3.12+ et .venv<br/>main.py"]
        subgraph DOCK["«environnement» Docker Desktop"]
            KAF["«conteneur»<br/>kafka (apache/kafka:3.9.1)"]
            PRC["«conteneur»<br/>producer / consumer"]
        end
        GHD["«artefact»<br/>GitHub Desktop"]
    end
    subgraph GH["«nœud» GitHub.com"]
        REPO[("«dépôt»<br/>observatoire-fraude-identite")]
        subgraph RUN["«environnement» Machine Ubuntu de GitHub Actions"]
            WF["«artefact»<br/>ci.yaml · cml.yaml · release.yaml"]
            KAF2["«conteneur»<br/>kafka"]
        end
        REL[("«artefact»<br/>Artefacts et Releases")]
    end
    subgraph AWS["«nœud» AWS Academy (us-east-1)"]
        S3[("S3<br/>-input / -output")]
        GL["Glue<br/>c71-etl-job · c71-s3-crawler"]
        ATH["Athena"]
        S3 --> GL --> ATH
    end
    PY -- "localhost:9092" --> KAF
    PY -- "HTTPS (boto3) : S3, Glue, Athena" --> S3
    GHD -- "git push / pull" --> REPO
    REPO -- "événement push / étiquette" --> WF
    WF --> KAF2
    WF --> REL
```

## 7. États

Un message lu par `consumer.py` est validé, compté, transformé en alerte s'il touche l'identité, puis écrit dans un lot JSONL.

```mermaid
stateDiagram-v2
    direction TB
    [*] --> Recu : message Kafka
    Recu --> Rejete : champ manquant ou invalide
    Recu --> Valide : Signalement.depuis_message()
    Valide --> Compte : statistiques par province et catégorie
    Compte --> Alerte : atteinte_identite()
    Compte --> EnLot : autre fraude
    Alerte --> EnLot : publié dans fraude.alertes
    EnLot --> Ecrit : lot plein (500) ou fin du flux
    Ecrit --> [*] : data/flux/*.jsonl
    Rejete --> [*] : compté dans « rejetes »
```
