# Counts_for_me — Architecture globale (UML, Mermaid)

## 1. Cas d'utilisation
```mermaid
flowchart LR
  Eleveur((Éleveur/Opérateur))
  Drone((Drone DJI SDK))
  Halisi((API Halisi))
  subgraph Counts_for_me
    UC1[Gérer exploitation]
    UC2[Gérer registre bovins]
    UC3[Créer mission]
    UC4[Importer photos/vidéos]
    UC5[Connecter drone SDK]
    UC6[Analyser médias: détecter/compter]
    UC7[Identifier individus]
    UC8[Géolocaliser observations]
    UC9[Consulter carte]
    UC10[Audit registre vs observé]
    UC11[Consulter rapport/alertes]
    UC12[Vérifier identité opérateur]
  end
  Eleveur --> UC1 & UC2 & UC3 & UC4 & UC5 & UC9 & UC11
  UC5 --- Drone
  UC6 -.include.-> UC8
  UC6 -.extend.-> UC7
  UC10 -.include.-> UC6
  UC12 --- Halisi
  Eleveur --> UC12
```

## 2. Séquence — mission par import
```mermaid
sequenceDiagram
  actor U as Utilisateur
  participant W as Web React
  participant A as API Django
  participant IA as Module IA (YOLO+tracking)
  participant DB as PostgreSQL/PostGIS
  U->>W: Crée mission + importe médias
  W->>A: POST /missions, POST /media (multipart)
  A->>DB: enregistre Mission, Media (EXIF)
  U->>W: Lancer analyse
  W->>A: POST /missions/{id}/analyze
  A->>IA: detect(media)
  IA-->>A: boîtes + nb unique (track ids)
  A->>A: projection image→sol (GPS, alt, gimbal)
  A->>DB: Observations, Alertes, statut=terminée
  A-->>W: rapport d'audit
  W-->>U: comptage, carte, non observés
```

## 3. Activité — analyse d'une mission
```mermaid
flowchart TD
  S([Début]) --> M{Source?}
  M -->|SDK| SDK[Récupérer médias + télémétrie]
  M -->|Import| IMP[Upload JPG/PNG/MP4/MOV + GPS]
  SDK --> ST[Mission = en cours]
  IMP --> ST
  ST --> L[Pour chaque média]
  L --> D[Détection YOLO bovins]
  D --> V{Vidéo?}
  V -->|oui| T[Tracking multi-objets, dédoublonnage]
  V -->|non| G
  T --> G{GPS disponible?}
  G -->|oui| P[Projection au sol, confiance]
  G -->|non| PA[Position approximative / inconnue]
  P --> ID[Tentative identification]
  PA --> ID
  ID --> L2{Autres médias?}
  L2 -->|oui| L
  L2 -->|non| AU[Audit: registre vs observés]
  AU --> AL[Alertes 'À vérifier']
  AL --> R[Rapport] --> F([Mission terminée])
  D -.erreur.-> E([Mission en erreur])
```

## 4. Classes
```mermaid
classDiagram
  class User
  class Farm { name; owner; lat; lon; area_ha; boundary }
  class Cow { tag; name; breed; sex; birth_date; photo; id_status }
  class Mission { name; type; date; status; source }
  class Media { file; kind; lat; lon; altitude; gimbal_pitch; taken_at }
  class Observation { bbox; confidence; lat; lon; loc_confidence; track_id }
  class Alert { kind; message; resolved }
  User "1" --> "*" Farm
  Farm "1" --> "*" Cow
  Farm "1" --> "*" Mission
  Mission "1" --> "*" Media
  Media "1" --> "*" Observation
  Observation "*" --> "0..1" Cow
  Mission "1" --> "*" Alert
  Alert "*" --> "0..1" Cow
```

## 5. Déploiement
```mermaid
flowchart LR
  subgraph Terrain
    DR[Drone DJI Mini 3] -- radio --> RC[Radiocommande]
    RC -- USB --> AND[Android Kotlin + DJI MSDK V5]
  end
  subgraph Client
    BR[Navigateur: React + Leaflet]
  end
  subgraph Serveur [Docker host]
    API[Django + DRF] --> PG[(PostgreSQL + PostGIS)]
    API --> IA[Worker IA: YOLO + OpenCV]
    API --> FS[(Stockage médias)]
    API --> HAL[Module intégration Halisi]
  end
  AND -- HTTPS REST --> API
  BR -- HTTPS REST --> API
  BR -- tuiles --> OSM[OpenStreetMap]
  HAL -- HTTPS --> HALISI[API Halisi]
```

Notes : Halisi n'est utilisé que pour ce que sa documentation supporte (ex. vérification d'identité opérateur) — aucune biométrie bovine supposée. Un animal non détecté = « Non observé / À vérifier », jamais « volé ».
