"""Application d'un fichier de télémétrie CSV (file,lat,lon,altitude[,yaw,pitch]) aux médias d'une mission."""
import csv
import io

FIELDS = ["lat", "lon", "altitude", "yaw", "pitch"]


def apply_telemetry(mission, text):
    rows = {r["file"].strip(): r for r in csv.DictReader(io.StringIO(text)) if r.get("file")}
    updated = 0
    for m in mission.media.all():
        name = m.file.name.split("/")[-1]
        row = rows.get(name) or next((v for k, v in rows.items() if name.startswith(k.rsplit(".", 1)[0])), None)
        if not row:
            continue
        for f in FIELDS:
            if row.get(f) not in (None, ""):
                setattr(m, f, float(row[f]))
        m.save()
        updated += 1
    return updated
