# Counts_for_me — audit de troupeau par drone + IA

Un vol de drone → l'IA compte et reconnaît les bovins → l'éleveur valide → un **certificat d'audit vérifiable**
(banque, assureur, acheteur) et un **tableau de bord de gestion** (valeur, charge du pâturage, croît, animaux à vérifier).

Architecture UML et modules : [docs/architecture.md](docs/architecture.md)

## Démarrage rapide (démo en 2 minutes)
```bash
cd backend && pip install -r requirements.txt && python manage.py migrate && python manage.py seed_demo && python manage.py runserver
```
```bash
cd frontend && npm install && npm run dev
```
Ouvrir http://localhost:5173 — identifiant **demo**, mot de passe **demo1234** (exploitation de 52 bovins près de
Lubumbashi, 4 recensements mensuels photographiés en grille, avec orthophoto, 2 certificats). Ou `docker compose up` pour l'API + PostGIS + données de démo, puis le front comme ci-dessus.

## Parcours éleveur
1. **Exploitation** : position, superficie, capacité de charge (UBT/ha), prix par catégorie.
2. **Registre** : saisie ou import CSV ; âge, catégorie et UBT calculés ; statut (actif, vendu, mort, perdu) daté.
3. **Mission** : import des photos/vidéos du drone (ou envoi par l'application Android DJI) + télémétrie facultative.
4. **Analyse IA** : comptage sans doublon avec **intervalle de confiance** (« 52, entre 50 et 54 »), géolocalisation,
   suggestion d'identité ; les détections douteuses sont en tête de liste (« Pas un bovin » pour les écarter).
   Les photos du vol sont **numérisées sur la carte** : orthophoto assemblée et emprise de chaque photo.
5. **Certificat** : empreinte SHA-256 + QR code ; page publique `/verify/<empreinte>` qui détecte toute altération.
6. **Tableau de bord** : effectif, UBT, valeur, charge, indice de confiance (A–D), tendance des recensements,
   composition, animaux à vérifier (prioritaires si manqués plusieurs fois), mouvements 12 mois, alertes à traiter.

Règle métier : un animal non vu n'est jamais déclaré perdu ou volé — il est « non observé, à vérifier ».

## Structure
| Dossier | Responsabilité |
|---|---|
| `backend/accounts` | inscription, jeton d'authentification, intégration Halisi (vérification opérateur) |
| `backend/farms` | exploitations, registre des bovins, import/export CSV |
| `backend/missions` | missions, médias, observations, alertes ; services `analysis`, `audit`, `telemetry` ; `seed_demo` |
| `backend/analytics` | `calculators.py` (calculs métier purs), tableau de bord, carte |
| `backend/reports` | rapport imprimable, certificat (SHA-256, QR), vérification publique |
| `backend/vision` | IA sans Django : détection YOLO + SAHI + TTA/WBF, suivi vidéo BoT-SORT, dédoublonnage un-à-un entre photos, fiabilité du comptage (calibration, intervalle), ré-id MegaDescriptor, projection au sol |
| `backend/cartography` | orthomosaïque sans Django : redressement des photos, recalage SIFT, assemblage géoréférencé |
| `backend/common` | filtrage par propriétaire, utilitaires de test |
| `frontend/src` | `api/` client typé · `components/` UI et graphiques · `pages/` · `context/` exploitation courante |
| `ml/` | données open source, entraînement et évaluation du détecteur — voir [ml/README.md](ml/README.md) |
| `android/` | squelette DJI MSDK V5 |

## Configuration
| Variable | Rôle |
|---|---|
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` | PostgreSQL (SQLite sinon) |
| `PUBLIC_WEB_URL` | URL du front utilisée dans les QR codes de certificat |
| `CFM_WEIGHTS`, `CFM_CLASSES`, `CFM_CONF`, `CFM_SLICE`, `CFM_TTA` | détecteur (par défaut `backend/models/cattle.pt` et sa calibration `cattle.json`, sinon YOLO COCO « cow ») — voir [ml/README.md](ml/README.md) |
| `CFM_REID` | `hsv` pour forcer la ré-id couleur (sans téléchargement de MegaDescriptor) |
| `HALISI_BASE_URL`, `HALISI_API_KEY` | API Halisi |

Télémétrie CSV : `file,lat,lon,altitude,yaw,pitch` (altitude = hauteur relative au décollage, en mètres).
Registre CSV : `tag,name,breed,sex,birth_date,age_years,weight_kg,status,exit_date` (séparateur `,` ou `;`).

## Tests
```bash
cd backend && python manage.py test        # 71 tests : calculs métier, API, audit, certificat, CSV, démo, cartographie, projection, dédoublonnage, intervalle de comptage, fusion WBF, ré-id, suivi vidéo, YOLO réel si yolov8n.pt présent
```
```bash
cd frontend && npm run build               # vérification TypeScript + build
```
```bash
# E2E navigateur du parcours complet (API sur :8000 lancée avec CFM_CLASSES=17 car l'image de test montre des chevaux, front sur :5173)
node e2e/demo.cjs backend/common/testdata/herd.jpg
```

Tester la cartographie sur de vraies photos de drone (jeu ouvert BSD, DJI Phantom 3, 18 photos à 40 m) :
```bash
git clone --depth 1 https://github.com/pierotofy/drone_dataset_brighton_beach /tmp/bb
```
puis importer `/tmp/bb/images/*.JPG` dans une mission et lancer l'analyse.
