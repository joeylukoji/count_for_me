# Counts_for_me — Architecture globale (UML, Mermaid)

## 1. Cas d'utilisation
```mermaid
flowchart LR
  Eleveur((Éleveur/Opérateur))
  Drone((Drone DJI SDK))
  Halisi((API Halisi))
  Tiers((Banque / assureur / acheteur))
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
    UC13[Valider les identités suggérées]
    UC14[Certifier l'audit]
    UC15[Vérifier un certificat - public]
    UC16[Piloter le troupeau : valeur, charge, croît]
    UC17[Importer / exporter le registre CSV]
    UC18[Traiter les alertes]
  end
  Eleveur --> UC1 & UC2 & UC3 & UC4 & UC5 & UC9 & UC11 & UC13 & UC14 & UC16 & UC17 & UC18
  Tiers --> UC15
  UC14 -.include.-> UC10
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
  class Farm { name; owner; lat; lon; area_ha; boundary; capacity_ubt_ha; currency; prices }
  class Cow { tag; name; breed; sex; birth_date; age_years; weight_kg; photo; id_status; status; exit_date; age(); category() }
  class Mission { name; type; date; status; source; detected_count; certificate; certificate_hash; expected_cows() }
  class Media { file; kind; lat; lon; altitude; yaw; pitch; taken_at; annotated }
  class Observation { bbox; confidence; track_id; duplicate; lat; lon; loc_confidence; suggested_cow; match_score; crop }
  class Alert { kind; level; message; resolved }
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
- **Comptage** : YOLO (modèle affiné `backend/models/cattle.pt` s'il existe, sinon COCO « cow », configurable via `CFM_CLASSES`).
  Vidéo : BoT-SORT + recollage des pistes (section 7), 1 animal unique = 1 observation.
  Photos multiples : une détection projetée à moins de 3 m d'une détection d'une autre photo est marquée `duplicate`.
- **Géolocalisation** : GPS EXIF + XMP DJI (`RelativeAltitude`, `GimbalYawDegree`, `GimbalPitchDegree`) ou CSV de télémétrie ;
  projection sténopé sur sol plat. Précision `estimee` / `approximative` (position du drone) / `inconnue`.
- **Identification** : embeddings MegaDescriptor (repli : histogramme HSV) comparés aux photos de référence et aux vues déjà
  validées → *suggestion* seulement ; comptée après validation (une par une ou « Valider les N suggestions »).
- **Audit** : registre à la date du vol − observés validés → alertes « non observé — à vérifier » (niveau *serious* si
  manqué sur plusieurs missions consécutives) ; détections > registre → alerte d'incohérence.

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

## 8. Architecture modulaire du backend
Chaque application Django a une responsabilité unique ; la logique métier vit dans des fonctions pures ou des services,
les vues ne font qu'orchestrer.
```mermaid
flowchart TB
  subgraph HTTP [Couche API - DRF]
    ACC[accounts : inscription, jeton, Halisi]
    FAR[farms : exploitations, registre, CSV]
    MIS[missions : missions, médias, observations, alertes]
    ANA[analytics : tableau de bord, carte]
    REP[reports : rapport, certificat, vérification publique]
  end
  subgraph Services
    AUD[missions.services.audit]
    ANL[missions.services.analysis]
    TEL[missions.services.telemetry]
    CSV[farms.services.registry_csv]
    CAL[analytics.calculators - fonctions pures]
    CER[reports.certificate - SHA-256 + QR]
  end
  subgraph Carto [cartography - sans Django]
    ORT[orthomosaic : redressement, recalage SIFT, assemblage]
  end
  subgraph Vision [vision - IA, sans Django]
    DET[detection : YOLO + SAHI]
    TRK[tracking : BoT-SORT + recollage]
    REI[reid : MegaDescriptor]
    GEO[geo : métadonnées DJI + projection]
  end
  COM[common : permissions par propriétaire, utilitaires de test]
  MIS --> ANL & AUD & TEL & OPH[missions.services.orthophoto]
  OPH --> ORT
  ORT --> GEO
  ANL --> DET & TRK & REI & GEO
  AUD --> CAL
  ANA --> CAL & AUD
  REP --> AUD & CER
  FAR --> CSV & CAL
  HTTP --> COM
```

## 9. Calculs métier (`analytics/calculators.py`)
| Indicateur | Règle |
|---|---|
| Âge, catégorie | date de naissance (ou âge déclaré) → veau < 1 an, génisse/taurillon < 3 ans, vache/taureau |
| UBT (unité bétail tropical) | veau 0,3 · génisse/taurillon 0,7 · vache 1,0 · taureau 1,2 |
| Valeur du troupeau | Σ effectif par catégorie × prix de l'exploitation (défauts en USD modifiables) |
| Charge du pâturage | UBT ÷ (superficie × capacité UBT/ha) → *adaptée* ≤ 85 %, *proche* ≤ 100 %, *surpâturage* au-delà |
| Mouvements 12 mois | entrées, sorties par motif (vendu, mort, perdu), croît net %, mortalité %, pertes % |
| Indice de confiance d'un audit | 40 % concordance du comptage + 40 % identification + 20 % qualité de localisation → note A ≥ 85, B ≥ 70, C ≥ 50, D |
| Animal à vérifier | non observé au dernier vol ; *prioritaire* s'il manque sur ≥ 2 vols consécutifs (jamais « perdu » ou « volé ») |

## 10. Certificat d'audit vérifiable
```mermaid
sequenceDiagram
  actor E as Éleveur
  actor T as Tiers (banque, assureur)
  participant A as API
  E->>A: POST /missions/{id}/certify (mission terminée)
  A->>A: instantané JSON canonique (exploitation, comptage, indice, non observés)
  A->>A: empreinte SHA-256, stockée avec l'instantané
  A-->>E: rapport imprimable + QR code → /verify/{empreinte}
  T->>A: GET /public/certificates/{empreinte} (sans compte)
  A->>A: recalcule l'empreinte de l'instantané + compare avec l'état actuel
  A-->>T: authentique / altéré, données inchangées / modifiées
```

## 11. Cartographie : photos du drone numérisées sur la carte
```mermaid
flowchart LR
  P[Photos verticales + GPS + hauteur + nacelle] --> F[Emprise au sol de chaque photo : rayon caméra ∩ sol plat]
  F --> W[Redressement nord en haut : homographie des 4 coins]
  W --> S[Recalage entre photos voisines : points SIFT + RANSAC + moindres carrés, ancré au GPS]
  S --> M[Assemblage : pixel le plus proche du centre de sa photo]
  M --> O[Orthophoto WebP + bornes géographiques]
  O --> L[Leaflet : fond de carte du vol, emprises, animaux détectés]
```
- Lancée automatiquement après l'analyse d'une mission (`missions/services/orthophoto.py`) ; un échec crée une
  alerte de vérification mais n'invalide jamais l'audit.
- Le recalage corrige la dérive du GPS grand public et les caps de nacelle faux (drone revenant en marche
  arrière : constaté sur le jeu ouvert *Brighton Beach*, DJI Phantom 3, 18 photos à 40 m).
- Limites assumées : sol supposé plat (pas de modèle numérique de terrain), arbres hauts légèrement décalés,
  précision absolue = celle du GPS du drone (quelques mètres). Suffisant pour situer le troupeau, pas pour du cadastre.
