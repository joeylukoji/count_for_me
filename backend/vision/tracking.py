"""Comptage et suivi des bovins dans une vidéo de drone.

Chaîne :
1. Détection image par image avec detection.detect (modèle affiné + tuiles SAHI pour les vidéos 4K haute altitude).
2. Suivi multi-objets BoT-SORT (Ultralytics) avec compensation du mouvement de caméra (GMC, flot optique) :
   le drone bouge, les vaches presque pas.
3. Filtrage : une piste vue sur moins de MIN_HITS images est un faux positif probable.
4. Recollage des pistes fragmentées (vache perdue puis retrouvée : occlusion, sortie/retour dans le champ) :
   deux pistes disjointes dans le temps, proches en coordonnées « mosaïque » (repère de la 1re image,
   via le mouvement caméra cumulé) et d'apparence semblable (MegaDescriptor) = un seul animal.
5. Pour chaque animal : meilleure vue, plusieurs vues pour la ré-identification, position dans l'image et
   probabilité d'être un vrai bovin (counting.track_certainty, sur ses meilleures images).
"""
import os
from dataclasses import dataclass, field

import numpy as np

from . import counting, detection, reid

TARGET_FPS = float(os.getenv("CFM_TRACK_FPS", "10"))  # images analysées par seconde
MIN_HITS = int(os.getenv("CFM_MIN_HITS", "3"))
MAX_VIEWS = 6
LOST_SECONDS = float(os.getenv("CFM_LOST_SECONDS", "3"))  # durée pendant laquelle une piste perdue peut être reprise
MERGE_SIM = float(os.getenv("CFM_MERGE_SIM", "0.6"))  # similarité d'apparence min. (MegaDescriptor)
MERGE_DIST = float(os.getenv("CFM_MERGE_DIST", "2.0"))  # distance max. en « tailles de vache » dans la mosaïque


@dataclass
class Track:
    id: int
    first: int = 0
    last: int = 0
    hits: int = 0
    best_conf: float = 0.0
    best_bbox: list = None
    best_frame: int = 0
    confs: list = field(default_factory=list)
    views: list = field(default_factory=list)  # [(score, crop)]
    world: list = field(default_factory=list)  # centres dans le repère de la 1re image
    size: list = field(default_factory=list)

    def add(self, i, bbox, conf, frame, M):
        x1, y1, x2, y2 = bbox
        self.first = self.first if self.hits else i
        self.last, self.hits = i, self.hits + 1
        self.confs.append(conf)
        if conf > self.best_conf:
            self.best_conf, self.best_bbox, self.best_frame = conf, list(map(float, bbox)), i
        c = M @ np.array([(x1 + x2) / 2, (y1 + y2) / 2, 1.0])
        self.world.append(c[:2]); self.size.append(max(x2 - x1, y2 - y1))
        crop = frame[max(int(y1), 0):int(y2), max(int(x1), 0):int(x2)]
        if crop.size:
            score = conf * (x2 - x1) * (y2 - y1)
            self.views.append((score, crop.copy()))
            if len(self.views) > MAX_VIEWS:  # garde les meilleures vues
                self.views.sort(key=lambda v: -v[0]); self.views.pop()


def _tracker(fps):
    from ultralytics.trackers.bot_sort import BOTSORT
    from ultralytics.utils import IterableSimpleNamespace, YAML
    from ultralytics.utils.checks import check_yaml
    cfg = YAML.load(check_yaml("botsort.yaml"))
    cfg.update(track_high_thresh=0.3, track_low_thresh=0.1, new_track_thresh=0.35, match_thresh=0.8,
               track_buffer=max(1, int(LOST_SECONDS * fps)), gmc_method="sparseOptFlow", with_reid=False)
    return BOTSORT(IterableSimpleNamespace(**cfg))


def _boxes(dets, shape):
    from ultralytics.engine.results import Boxes
    data = np.array([[*d["bbox"], d["conf"], 0] for d in dets], np.float32).reshape(-1, 6)
    return Boxes(data, shape[:2])


def _merge(tracks, use_appearance=True):
    """Union des pistes fragmentées. Renvoie une liste de groupes de pistes (un groupe = un animal)."""
    groups = [[t] for t in tracks]
    if len(tracks) < 2:
        return groups
    feats = {}
    if use_appearance:
        for t in tracks:
            e = reid.embed([v[1] for v in t.views])
            feats[t.id] = reid.prototype(e) if len(e) else None
    span = lambda g: (min(t.first for t in g), max(t.last for t in g))
    overlap = lambda g, h: any(not (a.last < b.first or b.last < a.first) for a in g for b in h)
    changed = True
    while changed:
        changed, best = False, None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                g, h = groups[i], groups[j]
                if overlap(g, h):  # visibles en même temps → deux animaux distincts
                    continue
                a, b = (g, h) if span(g)[1] < span(h)[0] else (h, g)
                ta = max(a, key=lambda t: t.last); tb = min(b, key=lambda t: t.first)
                d = np.linalg.norm(ta.world[-1] - tb.world[0]) / max(np.median(ta.size + tb.size), 1)
                if d > MERGE_DIST:
                    continue
                sim = 1.0
                if use_appearance and feats.get(ta.id) is not None and feats.get(tb.id) is not None:
                    sim = float(feats[ta.id] @ feats[tb.id])
                    if sim < MERGE_SIM:
                        continue
                score = sim - 0.1 * d
                if best is None or score > best[0]:
                    best = (score, i, j)
        if best:
            _, i, j = best
            groups[i] += groups.pop(j)
            changed = True
    return groups


def track_video(path, out_path=None, max_frames=None, detector=None, use_appearance=True, vis_video=None):
    """Renvoie (animaux, (w, h), stats). animal = {track, bbox, conf, hits, first, last, views, frame_idx, certainty}."""
    import cv2
    from ultralytics.trackers.utils.gmc import GMC
    detector = detector or (lambda f: detection.detect(f, kind="video"))
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("Vidéo illisible (codec non pris en charge ?)")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    stride = max(1, int(round(fps / TARGET_FPS)))
    tracker, gmc = _tracker(fps / stride), GMC(method="sparseOptFlow")
    M = np.eye(3)  # repère image courante → repère de la 1re image
    tracks, i, n, size, peak, writer = {}, -1, 0, (0, 0), (0, None), None
    while True:
        ok = cap.grab()
        if not ok:
            break
        i += 1
        if i % stride:
            continue
        _, frame = cap.retrieve()
        n += 1
        if max_frames and n > max_frames:
            break
        size = (frame.shape[1], frame.shape[0])
        A = gmc.apply(frame)  # transformation affine image précédente → image courante
        M = M @ np.linalg.inv(np.vstack([A, [0, 0, 1]]))
        dets = detector(frame)
        out = tracker.update(_boxes(dets, frame.shape).numpy(), frame) if dets else tracker.update(_boxes([], frame.shape).numpy(), frame)
        for row in out:
            x1, y1, x2, y2, tid, conf = row[:6]
            tracks.setdefault(int(tid), Track(int(tid))).add(i, (x1, y1, x2, y2), float(conf), frame, M)
        if (out_path and len(out) > peak[0]) or vis_video:
            vis = frame.copy()
            for row in out:
                x1, y1, x2, y2, tid = map(int, row[:5])
                cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 0, 255), 2)
                cv2.putText(vis, str(tid), (x1, max(y1 - 4, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            cv2.putText(vis, f"pistes: {len(tracks)}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
            if len(out) > peak[0]:  # image-clé : celle où le plus d'animaux sont visibles
                peak = (len(out), vis)
            if vis_video:
                writer = writer or cv2.VideoWriter(str(vis_video), cv2.VideoWriter_fourcc(*"mp4v"), fps / stride, size)
                writer.write(vis)
    cap.release()
    if writer:
        writer.release()
    if out_path and peak[1] is not None:
        from pathlib import Path
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), peak[1])
    kept = [t for t in tracks.values() if t.hits >= MIN_HITS]
    groups = _merge(kept, use_appearance)
    animals = []
    for g in groups:
        best = max(g, key=lambda t: t.best_conf)
        views = sorted((v for t in g for v in t.views), key=lambda v: -v[0])[:MAX_VIEWS]
        animals.append({"track": min(t.id for t in g), "bbox": best.best_bbox, "conf": best.best_conf,
                        "hits": sum(t.hits for t in g), "first": min(t.first for t in g),
                        "last": max(t.last for t in g), "views": [v[1] for v in views], "frame_idx": best.best_frame,
                        "certainty": counting.track_certainty([c for t in g for c in t.confs])})
    stats = {"frames": n, "fps": fps, "stride": stride, "raw_tracks": len(tracks), "kept_tracks": len(kept),
             "animals": len(animals)}
    return animals, size, stats
