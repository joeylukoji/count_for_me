"""Chargement des jeux de test : YOLO (aerial-cows) et LabelMe (Arvin26 cattle-detection UAV)."""
import glob
import json
import os

from PIL import Image


def yolo_split(root, split):
    for img in sorted(glob.glob(f"{root}/{split}/images/*.jpg")):
        w, h = Image.open(img).size
        lab = os.path.join(root, split, "labels", os.path.splitext(os.path.basename(img))[0] + ".txt")
        boxes = []
        for line in open(lab) if os.path.exists(lab) else []:
            p = line.split()
            if len(p) == 5:
                _, x, y, bw, bh = map(float, p)
                boxes.append([(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
        yield img, boxes


def labelme(path_json):
    d = json.load(open(path_json))
    return [[min(p[0][0], p[1][0]), min(p[0][1], p[1][1]), max(p[0][0], p[1][0]), max(p[0][1], p[1][1])]
            for p in (s["points"] for s in d["shapes"] if s.get("shape_type") == "rectangle")]


def arvin(root, dates=None):
    for js in sorted(glob.glob(f"{root}/*.json")):
        name = os.path.basename(js)
        if dates and name.split("_")[0] not in dates:
            continue
        img = js[:-5] + ".JPG"
        if os.path.exists(img) and os.path.getsize(img) > 100000:
            yield img, labelme(js)
