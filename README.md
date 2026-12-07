# Counts_for_me — MVP

Architecture UML : [docs/architecture.md](docs/architecture.md)

- `backend/` Django + DRF (exploitations, bovins, missions, médias, observations, alertes, audit, rapport, module Halisi isolé)
- `backend/core/ai.py` YOLOv8 (classe COCO « cow ») + ByteTrack pour les vidéos + projection au sol
- `frontend/` React + TS + Leaflet (Tableau de bord, Missions, Carte, Registre)
- `android/` squelette DJI MSDK V5

```bash
cd backend && pip install -r requirements.txt && python manage.py migrate && python manage.py runserver
```
```bash
cd frontend && npm install && npm run dev
```
Ou : `docker compose up` pour l'API + PostGIS.
