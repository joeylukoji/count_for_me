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
  class Cow { tag; name; breed; sex; birth_date; age_years; photo; id_status }
  class Mission { name; type; date; status; source }
  class Media { file; kind; lat; lon; altitude; yaw; pitch; taken_at; annotated }
  class Observation { bbox; confidence; track_id; duplicate; lat; lon; loc_confidence; suggested_cow; match_score; crop }
  class Alert { kind; message; resolved }
  User "1" --> "*" Farm
  Farm "1" --> "*" Cow
  Farm "1" --> "*" Mission
  Mission "1" --> "*" Media
  Media "1" --> "*" Observation
  Observation "*" --> "0..1" Cow : validé
  Observation "*" --> "0..1" Cow : suggéré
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

## 6. Choix d'implémentation
- **Authentification** : token DRF ; chaque utilisateur ne voit que ses exploitations (et tout ce qui en dépend).
- **Comptage** : YOLOv8 (COCO « cow », configurable via `CFM_CLASSES`). Vidéo : ByteTrack, 1 track = 1 animal.
  Photos multiples : une détection projetée à moins de 3 m d'une détection d'une autre photo est marquée `duplicate`.
- **Géolocalisation** : GPS EXIF + XMP DJI (`RelativeAltitude`, `GimbalYawDegree`, `GimbalPitchDegree`) ou CSV de télémétrie ;
  projection sténopé sur sol plat. Précision `estimee` / `approximative` (position du drone) / `inconnue`.
- **Identification** : signature couleur (histogramme HSV) comparée aux photos de référence → *suggestion* seulement ;
  l'identification n'est comptée qu'après validation manuelle (`/observations/{id}/assign/`).
- **Audit** : registre − observés validés → alertes « non observé — à vérifier » ; détections > registre → alerte d'incohérence.

## 7. Chaîne vidéo (comptage de toutes les vaches)
```mermaid
flowchart LR
  V[Vidéo DJI] --> F[Image 1 sur N, ≈10 i/s]
  F --> D[YOLO11 affiné sur bovins vus de drone + tuiles SAHI]
  F --> G[Mouvement caméra GMC]
  D --> T[BoT-SORT : pistes]
  G --> T
  T --> H[Filtre : piste ≥ 3 images]
  H --> M[Recollage des pistes : disjointes dans le temps, proches dans la mosaïque, même apparence MegaDescriptor]
  M --> A[Animaux uniques + meilleures vues]
  A --> R[Ré-id : affectation hongroise animaux ↔ registre, seuil calibré]
  R --> O[Observations + suggestions à valider]
```
Outils open source : Ultralytics YOLO11 / BoT-SORT, SAHI, MegaDescriptor (WildlifeDatasets, via timm),
jeux LibreYOLO/aerial-cows (Roboflow-100), Arvin26/cattle-detection, OpenCows2020. Voir `ml/README.md`.
