# Entraînement et évaluation de la vision (à lancer sur ton PC)

Tout se lance depuis la racine du dépôt. Un GPU NVIDIA est fortement conseillé : environ 30 min d'entraînement
au lieu de plusieurs heures sur processeur.

## 0. Installation
```bash
python -m venv .venv
```
Puis activer l'environnement : `source .venv/bin/activate` (Linux / macOS) ou `.venv\Scripts\activate` (Windows).
```bash
pip install -r backend/requirements.txt -r ml/requirements.txt
```
GPU : installer d'abord PyTorch avec CUDA (commande donnée sur pytorch.org), puis la ligne ci-dessus.

## 1. Données open source (≈ 3,5 Go)
```bash
python ml/download_data.py --out data
```
| Jeu | Contenu | Usage |
|---|---|---|
| `data/aerial-cows` | LibreYOLO/aerial-cows (Roboflow-100, CC-BY-4.0) : 1 723 images de 6 vidéos DJI, vaches minuscules | entraînement + test |
| `data/uav` | Arvin26/cattle-detection : photos DJI à 10, 15 et 20 m avec GPS et métadonnées XMP, ≈ 10 vaches par image | entraînement + test (3 dates réservées au test) |
| `data/videos` | vraies vidéos de drone sur Wikimedia Commons, dont un troupeau à Tamale (Ghana) | contrôle visuel du suivi |
| `data/OpenCows2020` | identités individuelles de bovins vus du dessus | ré-identification |

Wikimedia limite le débit (HTTP 429) : le script réessaie tout seul. Si ça bloque, relancer plus tard avec `--only videos`.

## 2. Mesurer le point de départ
```bash
python ml/eval_detect.py --data uav --root data/uav --weights yolov8n.pt --classes 19
```
```bash
python ml/eval_detect.py --data aerial --root data/aerial-cows --weights yolov8n.pt --classes 19
```
Mesuré ici avec le modèle COCO d'origine : **rappel de 0 à 1 %**. Il ne reconnaît pas une vache vue du dessus.

## 3. Construire le jeu d'entraînement et affiner YOLO
```bash
python ml/prepare_data.py --data data --out data/cattle_yolo
```
```bash
python ml/train.py data/cattle_yolo/data.yaml --model yolo11s.pt --epochs 80 --imgsz 960
```
Sur processeur seul, utiliser plutôt `--model yolo11n.pt --time 3` (budget de 3 heures).
`--imgsz 960` (au lieu de 640) aide beaucoup pour les vaches de quelques pixels des vols à haute altitude.

Le meilleur modèle est copié dans `backend/models/cattle.pt` et **l'application l'utilise automatiquement**.

## 3 bis. Calibrer (indispensable pour un comptage fiable)
Un profil par type de média, car les conditions diffèrent (photos de vol à 10-40 m / vidéos plus hautes) :
```bash
python ml/calibrate.py --profile photo --include "uav_*"
```
```bash
python ml/calibrate.py --profile video --exclude "uav_*"
```
Sur les images de validation, le script mesure et écrit dans `backend/models/cattle.json` (lu automatiquement) :
- le **seuil de confiance** qui minimise l'erreur de comptage (et non un 0,25 arbitraire) ;
- s'il faut activer l'**augmentation au test** (TTA : image retournée/tournée, boîtes fusionnées par WBF) ;
- la **courbe de calibration** : probabilité réelle qu'une détection soit un bovin selon sa confiance ;
- le **rappel** : part des animaux trouvés, pour estimer ceux qui manquent.

Les tuiles SAHI sont désactivées par défaut (`slice: 0`) : sur une photo 4864 px prise à 10-20 m, découper en
tuiles montre les vaches bien plus grandes qu'à l'entraînement et le modèle détecte des morceaux de vache
(précision tombée à 0,40 au test). Ne les activer (`CFM_SLICE=640`) que pour des vols hauts où les vaches font
quelques pixels, et le vérifier avec `eval_detect.py --sahi 640`.

À refaire après chaque réentraînement (`train.py` efface l'ancienne calibration).
Contrôle fait ici : après une seule époque (2 min sur processeur), le rappel sur les dates de test passe
de 0 % à 98 %, mais la précision n'est que de 18 %. Il faut l'entraînement complet pour éliminer les fausses détections.

## 4. Évaluer la détection et le comptage
```bash
python ml/eval_detect.py --data uav --root data/uav
```
```bash
python ml/eval_detect.py --data aerial --root data/aerial-cows --sahi 320
```
```bash
python ml/eval_video.py flyover --uav data/uav --n 30 --naive
```
```bash
python ml/eval_video.py real --videos data/videos
```
```bash
python ml/eval_video.py frames --aerial data/aerial-cows
```
- `eval_detect` donne la précision, le rappel, l'erreur moyenne de comptage par image et le % d'images au compte exact.
  `--sahi 320` découpe l'image en tuiles ; à essayer pour les vaches de quelques pixels (haute altitude).
- `eval_video flyover` simule des survols de drone sur de vraies photos annotées jamais vues à l'entraînement,
  donc avec un nombre réel de vaches connu. Il compare le comptage de l'application au simple « maximum par image » (`--naive`).
- `eval_video real` et `frames` produisent dans `runs/videos/` des vidéos annotées (numéro de piste sur chaque vache) à vérifier à l'œil.

Tous les résultats s'ajoutent à `ml/results.jsonl`.

**Objectif « satisfaisant » proposé** : rappel ≥ 0,90 et précision ≥ 0,90 sur `uav`, erreur relative de comptage
≤ 5 % sur `flyover`. Si ce n'est pas atteint :
1. Prendre un modèle plus gros (`yolo11m.pt`) ou une taille d'image plus grande (`--imgsz 960`).
2. **Ajouter tes propres images**, c'est le plus efficace (races locales, altitude, angle, poussière) :
   ```bash
   python ml/extract_frames.py ma_video.MP4 --every 1 --out data/mes_images --prelabel
   ```
   Corriger ensuite les boîtes dans CVAT, Label Studio ou Roboflow (format YOLO), puis réentraîner :
   ```bash
   python ml/prepare_data.py --data data --out data/cattle_yolo --extra data/mes_images
   ```

## Résultats mesurés (8 décembre 2026, yolo11s, 960 px, RTX 4060 : 51 époques en 46 min)
Sur des images **jamais vues** à l'entraînement ni à la calibration :

| Test | Profil | Précision | Rappel | Erreur de comptage / image |
|---|---|---|---|---|
| UAV : 90 photos DJI 10-20 m, 3 dates réservées | photo (seuil 0,48, TTA) | 0,87 | 0,98 | 1,1 (≈ 10 vaches/image) |
| aerial-cows test : 299 images de vidéo haute altitude | video (seuil 0,18, TTA) | 0,81 | 0,64 | 3,9 |
| Référence : YOLO COCO d'origine | — | — | 0 à 0,01 | — |

La TTA + WBF améliore les deux profils en validation (photo : F1 0,93 → 0,94 ; vidéo : 0,75 → 0,79).
Point faible restant : les vaches minuscules des vols hauts. Pistes : `--imgsz 1280`, `yolo11m.pt`, et surtout
des images de vos propres vols annotées (`extract_frames.py`).

## Comment l'application fiabilise le comptage
| Étape | Outil open source | Ce que ça corrige |
|---|---|---|
| Détection | YOLO11 (Ultralytics) affiné sur des vues aériennes | COCO ne reconnaît pas une vache vue du dessus |
| Petits animaux | SAHI (tuiles chevauchantes + image entière) | vaches de quelques pixels sur une photo 4K réduite |
| Concordance | TTA + Weighted Boxes Fusion (`ensemble-boxes`) ; ensemble de modèles via `CFM_WEIGHTS=a.pt,b.pt` | ombres, pierres, termitières vues une seule fois ; vaches manquées dans une orientation |
| Vidéo | BoT-SORT + compensation du mouvement caméra, recollage des pistes, MegaDescriptor | même vache comptée plusieurs fois |
| Photos en grille | recalage SIFT des photos (cartographie), position par emprise recalée, appariement un-à-un (hongrois) entre photos | dérive GPS (doubles comptes) et vaches serrées fusionnées par un simple rayon |
| Incertitude | calibration isotone + loi de Poisson-binomiale + rappel mesuré | un nombre seul ne dit pas s'il est sûr : l'application donne « 52, entre 50 et 54 (95 %) » |
| Contrôle humain | détections douteuses en tête de liste, bouton « Pas un bovin » | l'éleveur ne vérifie que ce qui est incertain |

## 5. Ré-identification individuelle (MegaDescriptor)
```bash
python ml/eval_reid.py --opencows data/OpenCows2020
```
```bash
python ml/eval_reid.py --folder mes_vaches
```
```bash
python ml/eval_reid.py --folder mes_vaches --backend hsv
```
`mes_vaches/B-001/*.jpg`, `mes_vaches/B-002/*.jpg`, … : des recadrages de chaque animal.
La dernière commande compare avec la méthode de repli par couleur.

Le script indique le seuil qui donne 95 % de précision : le mettre dans `CFM_REID_THRESHOLD`.
⚠ Le score sur OpenCows2020 est optimiste, car MegaDescriptor a été entraîné sur ce jeu. La mesure qui compte
est celle sur tes animaux. Les robes unies (blanches, noires) sont bien plus difficiles que les Holstein tachetées.
L'application ne fait donc que *proposer* une identité, que l'éleveur valide.
Chaque validation ajoute la photo de l'animal à sa fiche, ce qui améliore les missions suivantes.

## Réglages (variables d'environnement du backend)
| Variable | Défaut | Rôle |
|---|---|---|
| `CFM_WEIGHTS` | `backend/models/cattle.pt` sinon `yolov8n.pt` | modèle de détection |
| `CFM_CONF` | calibré, sinon 0.25 | seuil de confiance des détections |
| `CFM_TTA` | calibré, sinon 0 | 1 = augmentation au test + fusion WBF (≈ 4× plus lent, plus fiable) |
| `CFM_IMGSZ` | calibré, sinon 640 | taille d'image donnée au réseau |
| `CFM_REVIEW_BELOW` | 0.7 | probabilité sous laquelle une détection est « à confirmer » |
| `CFM_DEDUP_M` | 2.0 | écart max. au sol (m) entre deux vues d'un même animal sur des photos différentes |
| `CFM_SLICE` | calibré (0) | taille des tuiles SAHI ; 0 = image entière |
| `CFM_TRACK_FPS` | 10 | images analysées par seconde de vidéo |
| `CFM_MIN_HITS` | 3 | nombre minimal d'images pour qu'une piste compte (anti faux positifs) |
| `CFM_LOST_SECONDS` | 3 | durée pendant laquelle une vache perdue peut être reprise par le suivi |
| `CFM_MERGE_SIM` / `CFM_MERGE_DIST` | 0.6 / 2.0 | recollage des pistes : similarité d'apparence / distance en tailles de vache |
| `CFM_REID` | auto | `auto` (MegaDescriptor) ou `hsv` (repli couleur, sans téléchargement) |
| `CFM_REID_THRESHOLD` | 0.55 | seuil de suggestion d'identité (à calibrer avec `eval_reid.py`) |
