import io
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

DATA = Path(__file__).parent / "data"


def jpeg(color=(120, 80, 40), size=(640, 480), gps=None, xmp=None, src=None, name="img.jpg"):
    img = Image.open(src).convert("RGB") if src else Image.new("RGB", size, color)
    exif = Image.Exif()
    if gps:
        lat, lon = gps
        dms = lambda v: (int(abs(v)), int(abs(v) * 60 % 60), round(abs(v) * 3600 % 60, 4))
        exif.get_ifd(0x8825).update({1: "S" if lat < 0 else "N", 2: dms(lat), 3: "W" if lon < 0 else "E", 4: dms(lon)})
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    data = buf.getvalue()
    if xmp:  # Les DJI stockent l'XMP en clair dans le JPEG ; on l'insère en commentaire COM
        com = f'<x:xmpmeta {xmp}/>'.encode()
        seg = b"\xff\xfe" + (len(com) + 2).to_bytes(2, "big") + com
        data = data[:2] + seg + data[2:]
    return SimpleUploadedFile(name, data, content_type="image/jpeg")
