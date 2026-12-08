"""Télécharge les données open source utilisées pour entraîner et évaluer Counts_for_me.

python ml/download_data.py --out data            # tout (≈ 3,5 Go)
python ml/download_data.py --out data --only aerial,videos

Sources (licences libres) :
- aerial   : LibreYOLO/aerial-cows (Roboflow-100, CC-BY-4.0) — images de vidéos DJI haute altitude, YOLO
- uav      : Arvin26/cattle-detection — photos DJI 10/15/20 m, annotations LabelMe (sous-ensemble stratifié)
- videos   : vidéos de drone de bovins sur Wikimedia Commons (CC-BY / CC-BY-SA)
- opencows : OpenCows2020 (Université de Bristol) — identités individuelles de bovins vus du dessus (ré-id)
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import argparse
import collections
import os
import random
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
UA = {"User-Agent": "CountsForMeResearch/0.1 (open-source livestock counting prototype)"}
VIDEOS = [  # (fichier, titre Commons)
    ("tamale_ghana.webm", "File:(Drone Aerial) Herd Of Cows In Rural Tamale.webm"),
    ("sado_japan.webm", "File:Grazing Cattle in Sado Island, Japan - Aerial Video.webm"),
    ("wakanui_feedlot.webm", "File:ANZCO Wakanui feedlot drone footage.webm"),
    ("cows_reacting_to_drone.webm", "File:Cows reacting to a drone.webm"),
]


def get(url, dst, tries=6):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r, open(dst, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            return True
        except Exception as e:
            wait = 10 * 2 ** k
            print(f"  {Path(dst).name}: {e} → nouvel essai dans {wait}s")
            time.sleep(wait)
    return False


def aerial(out):
    from huggingface_hub import snapshot_download
    snapshot_download("LibreYOLO/aerial-cows", repo_type="dataset", local_dir=out / "aerial-cows", max_workers=8)


def uav(out, per_group=15):
    from huggingface_hub import HfApi, hf_hub_download
    files = HfApi().list_repo_files("Arvin26/cattle-detection", repo_type="dataset")
    imgs = sorted(f for f in files if f.startswith("images and labels/") and f.endswith(".JPG"))
    groups = collections.defaultdict(list)
    for f in imgs:  # groupe = date + altitude
        n = Path(f).name.split("_")
        groups[n[0] + n[1] if len(n) > 2 else "autre"].append(f)
    random.seed(0)
    pick = [f for g in sorted(groups.values()) for f in random.sample(g, min(per_group, len(g)))]
    dst = out / "uav"
    dst.mkdir(parents=True, exist_ok=True)

    def one(f):
        for ext in (".JPG", ".json"):
            name = f[:-4] + ext
            if not (dst / Path(name).name).exists():
                p = hf_hub_download("Arvin26/cattle-detection", name, repo_type="dataset", local_dir=out / "_uav_cache")
                os.replace(p, dst / Path(name).name)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, pick))
    print(f"  {len(pick)} images UAV")


def videos(out):
    d = out / "videos"
    d.mkdir(parents=True, exist_ok=True)
    for name, title in VIDEOS:
        if (d / name).exists() and (d / name).stat().st_size > 100000:
            continue
        q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "imageinfo",
                                    "iiprop": "url|extmetadata", "format": "json"})
        meta = d / (name + ".json")
        if not get("https://commons.wikimedia.org/w/api.php?" + q, meta):
            continue
        import json
        info = list(json.load(open(meta))["query"]["pages"].values())[0]["imageinfo"][0]
        meta.unlink()
        lic = info["extmetadata"].get("LicenseShortName", {}).get("value", "?")
        print(f"  {name} ({lic})")
        get(info["url"].split("?")[0], d / name)
        (d / (name + ".source.txt")).write_text(f"{title}\n{info['descriptionurl']}\nLicence : {lic}\n")
        time.sleep(5)  # Wikimedia limite le débit (HTTP 429)


def opencows(out):
    from wildlife_datasets import datasets
    datasets.OpenCows2020.get_data(str(out / "OpenCows2020"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--only", default="aerial,uav,videos,opencows")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    for step in a.only.split(","):
        print("→", step)
        try:
            globals()[step](out)
        except Exception as e:
            print(f"  ÉCHEC {step}: {e}")
