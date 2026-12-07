# Counts_for_me — MVP

Architecture UML : [docs/architecture.md](docs/architecture.md)

- `backend/` Django + DRF (exploitations, bovins, missions, médias, observations, alertes, audit, rapport, module Halisi isolé)
- `backend/core/ai.py` détection YOLO (+ tuiles SAHI), projection au sol, métadonnées DJI
- `backend/core/video.py` comptage vidéo : BoT-SORT + compensation du mouvement du drone + recollage des pistes
- `backend/core/reid.py` ré-identification individuelle MegaDescriptor (repli couleur)
- `ml/` téléchargement des données open source, entraînement et évaluation — **voir [ml/README.md](ml/README.md)**
- `frontend/` React + TS + Leaflet (Tableau de bord, Missions, Carte, Registre)
- `android/` squelette DJI MSDK V5

```bash
cd backend && pip install -r requirements.txt && python manage.py migrate && python manage.py runserver
```
```bash
cd frontend && npm install && npm run dev
```
Ou : `docker compose up` pour l'API + PostGIS.

## Tests
```bash
cd backend && python manage.py test core        # 29 tests (API, audit, projection, métadonnées DJI, ré-id, suivi vidéo, YOLO réel si yolov8n.pt présent)
```
```bash
# E2E navigateur (API sur :8000 avec CFM_CLASSES=17 pour l'image de test, front sur :5173)
node e2e/demo.cjs backend/core/tests/data/herd.jpg
```
Télémétrie CSV : `file,lat,lon,altitude,yaw,pitch` (altitude = hauteur relative au décollage, en mètres).
