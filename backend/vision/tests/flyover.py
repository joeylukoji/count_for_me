"""Survol de drone synthétique à vérité terrain connue : un champ texturé, des « vaches » fixes,
une caméra qui se déplace. Sert aux tests et à ml/eval_video.py."""
import cv2
import numpy as np

COLORS = [(30, 70, 140), (20, 20, 20), (230, 230, 230), (40, 90, 160), (60, 60, 60), (200, 200, 210),
          (25, 55, 110), (90, 120, 170)]


def make(path, n_cows=8, frames=150, view=(640, 360), world=(1600, 600), fps=30, seed=0, background=None):
    """Écrit une vidéo et renvoie la liste des vaches [(x, y, w, h, couleur)] en coordonnées monde."""
    rng = np.random.default_rng(seed)
    W, H = world
    if background is None:
        bg = rng.integers(60, 120, (H // 8, W // 8, 3), dtype=np.uint8)
        bg = cv2.resize(bg, (W, H), interpolation=cv2.INTER_CUBIC)
        bg[:, :, 1] = np.clip(bg[:, :, 1].astype(int) + 40, 0, 255)  # herbe
        bg = cv2.GaussianBlur(bg, (5, 5), 0)
    else:
        bg = cv2.resize(background, (W, H))
    cows = []
    while len(cows) < n_cows:
        x, y = int(rng.integers(60, W - 100)), int(rng.integers(60, H - 100))
        if all(abs(x - c[0]) > 70 or abs(y - c[1]) > 70 for c in cows):
            cows.append((x, y, int(rng.integers(36, 50)), int(rng.integers(22, 30)), COLORS[len(cows) % len(COLORS)]))
    for x, y, w, h, col in cows:
        cv2.ellipse(bg, (x + w // 2, y + h // 2), (w // 2, h // 2), 0, 0, 360, col, -1)
        cv2.circle(bg, (x + w, y + h // 2), h // 4, col, -1)  # tête
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, view)
    for t in range(frames):
        ox = int((W - view[0]) * t / (frames - 1))  # balayage gauche → droite
        oy = int((H - view[1]) * (0.5 + 0.5 * np.sin(t / frames * 2 * np.pi)) / 1)
        vw.write(bg[oy:oy + view[1], ox:ox + view[0]].copy())
    vw.release()
    return cows


def oracle_detector(cows, frames, view, world, stride, miss=None, false_pos=()):
    """Détecteur « parfait » rejouant la vérité terrain image par image (teste le suivi, pas YOLO).
    miss: {cow_index: (frame_debut, frame_fin)} pour simuler des occlusions / détections manquées."""
    W, H = world
    state = {"i": -stride}

    def detect(frame):
        state["i"] += stride
        t = state["i"]
        ox = int((W - view[0]) * t / (frames - 1))
        oy = int((H - view[1]) * (0.5 + 0.5 * np.sin(t / frames * 2 * np.pi)))
        out = []
        for k, (x, y, w, h, _) in enumerate(cows):
            if miss and k in miss and miss[k][0] <= t <= miss[k][1]:
                continue
            x1, y1, x2, y2 = x - ox, y - oy, x + w + h // 4 - ox, y + h - oy
            if x1 >= 0 and y1 >= 0 and x2 <= view[0] and y2 <= view[1]:
                out.append({"bbox": [x1, y1, x2, y2], "conf": 0.9})
        if t in false_pos:
            out.append({"bbox": [5, 5, 30, 25], "conf": 0.5})
        return out
    return detect


def visible_frames(cows, frames, view, world):
    """Pour chaque vache, liste des images où elle est entièrement dans le champ."""
    det = oracle_detector(cows, frames, view, world, 1)
    vis = {k: [] for k in range(len(cows))}
    for t in range(frames):
        boxes = [tuple(d["bbox"]) for d in det(None)]
        W, H = world
        ox = int((W - view[0]) * t / (frames - 1))
        oy = int((H - view[1]) * (0.5 + 0.5 * np.sin(t / frames * 2 * np.pi)))
        for k, (x, y, w, h, _) in enumerate(cows):
            if (x - ox, y - oy, x + w + h // 4 - ox, y + h - oy) in boxes:
                vis[k].append(t)
    return vis
