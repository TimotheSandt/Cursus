"""Outils de l'atelier, lancés dans un processus jetable (voir `sandbox.py`).

Ce fichier tourne seul : `python -I runner.py`, sans le reste de l'application, sans
variables d'environnement, dans un dossier temporaire vide, avec des limites de mémoire et
de temps. Il lit sur l'entrée standard un objet JSON {tool, args, image (base64)} et écrit
sur la sortie standard {text, image (base64) ou null}. Il ne fait aucun accès réseau.

Les images viennent d'Internet : un fichier piégé ne touche que ce processus.
"""

import base64
import io
import json
import sys
from typing import Any

from PIL import ExifTags, Image, ImageEnhance, ImageFilter, ImageOps

# Garde-fou contre les « bombes de décompression ».
Image.MAX_IMAGE_PIXELS = 40_000_000
OUT_SIZE = 1024
MODES = ("contraste", "eclaircir", "assombrir", "gris", "nettete", "contours")


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def _jpeg(image: Image.Image) -> str:
    image.thumbnail((OUT_SIZE, OUT_SIZE))
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=88)
    return base64.b64encode(buffer.getvalue()).decode()


def _region(image: Image.Image, args: dict[str, Any]) -> Image.Image:
    """Zone en fractions de l'image (x, y, largeur, hauteur entre 0 et 1), agrandie."""
    x, y = float(args.get("x", 0)), float(args.get("y", 0))
    w, h = float(args.get("w", 1)), float(args.get("h", 1))
    x, y = min(max(x, 0.0), 0.95), min(max(y, 0.0), 0.95)
    w, h = min(max(w, 0.05), 1.0 - x), min(max(h, 0.05), 1.0 - y)
    box = (
        round(x * image.width),
        round(y * image.height),
        round((x + w) * image.width),
        round((y + h) * image.height),
    )
    part = image.crop(box)
    scale = OUT_SIZE / max(part.width, part.height, 1)
    if scale > 1:
        part = part.resize(
            (round(part.width * min(scale, 4)), round(part.height * min(scale, 4))),
            Image.Resampling.LANCZOS,
        )
    return part


def _gps(raw: Any) -> float | None:
    try:
        d, m, s = (float(v) for v in raw)
        return d + m / 60 + s / 3600
    except (TypeError, ValueError):
        return None


def info(data: bytes) -> dict[str, Any]:
    image = _open(data)
    lines = [f"Format {image.format}, {image.width} × {image.height} px, mode {image.mode}."]
    exif = image.getexif()
    readable = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.items()}
    for key in ("Make", "Model", "DateTime", "Software", "Artist", "ImageDescription"):
        if key in readable:
            lines.append(f"{key} : {str(readable[key])[:120]}")
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    if gps:
        lat, lon = _gps(gps.get(2)), _gps(gps.get(4))
        if lat is not None and lon is not None:
            lat = -lat if gps.get(1) == "S" else lat
            lon = -lon if gps.get(3) == "W" else lon
            lines.append(f"Position GPS : {lat:.5f}, {lon:.5f}")
    if len(lines) == 1:
        lines.append("Aucune métadonnée EXIF (souvent retirées par les sites).")
    return {"text": "\n".join(lines), "image": None}


def zoom(data: bytes, args: dict[str, Any]) -> dict[str, Any]:
    image = _open(data)
    part = _region(image, args)
    return {"text": f"Zone agrandie ({part.width} × {part.height} px).", "image": _jpeg(part)}


def enhance(data: bytes, args: dict[str, Any]) -> dict[str, Any]:
    image = _open(data).convert("RGB")
    part = _region(image, args)
    mode = args.get("mode")
    if mode == "contraste":
        part = ImageOps.autocontrast(part, cutoff=2)
    elif mode == "eclaircir":
        part = ImageEnhance.Brightness(part).enhance(1.8)
    elif mode == "assombrir":
        part = ImageEnhance.Brightness(part).enhance(0.6)
    elif mode == "gris":
        part = ImageOps.grayscale(part)
    elif mode == "nettete":
        part = part.filter(ImageFilter.UnsharpMask(radius=2, percent=180))
    elif mode == "contours":
        part = part.filter(ImageFilter.FIND_EDGES)
    else:
        raise ValueError(f"mode inconnu : {mode}")
    return {"text": f"Zone traitée ({mode}).", "image": _jpeg(part)}


def run(request: dict[str, Any]) -> dict[str, Any]:
    data = base64.b64decode(request["image"])
    tool, args = request["tool"], request.get("args") or {}
    if tool == "info":
        return info(data)
    if tool == "zoom":
        return zoom(data, args)
    if tool == "enhance":
        return enhance(data, args)
    raise ValueError(f"outil inconnu : {tool}")


def main() -> None:
    try:
        out = run(json.loads(sys.stdin.read()))
    except Exception as exc:  # tout échec revient comme texte à l'IA
        out = {"text": f"Échec de l'outil : {type(exc).__name__} : {str(exc)[:200]}", "image": None}
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main()
