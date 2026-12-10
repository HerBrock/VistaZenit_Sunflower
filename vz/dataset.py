"""Preparacion de datos de entrenamiento: GeoTIFF + capa de puntos -> dataset COCO para RF-DETR.

Los puntos pueden venir de:
  * el metodo actual (poligonos de vegetacion ∩ grilla teorica de siembra) -> pseudo-etiquetas;
  * marcacion manual en QGIS (verdad de campo, preferible para validar).

Cada punto se convierte en una caja cuadrada fija (`caja_m`) centrada en la planta.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from PIL import Image
from scipy import ndimage
from shapely.geometry import box
from shapely.prepared import prep

from .geo import leer_poligono, leer_puntos
from .raster import EscaladoRGB, generar_tiles, leer_tile_rgb


def exg(img: np.ndarray) -> np.ndarray:
    f = img.astype(np.float32)
    s = f.sum(axis=2) + 1e-6
    return (2 * f[..., 1] - f[..., 0] - f[..., 2]) / s


def refinar_puntos(img: np.ndarray, pts: np.ndarray, radio_px: float, umbral_exg: float = 0.08):
    """Desplaza cada punto al centroide de la vegetacion (ExG) mas cercana dentro de `radio_px`.

    Corrige el desfase entre la grilla teorica y la planta real. Devuelve (puntos, validos):
    un punto sin vegetacion alrededor se marca como no valido (probable falla de siembra).
    """
    veg = exg(img) > umbral_exg
    lab, _ = ndimage.label(veg)
    h, w = veg.shape
    r = int(np.ceil(radio_px))
    nuevos = pts.copy()
    validos = np.zeros(len(pts), bool)
    for i, (x, y) in enumerate(pts):
        x0, x1 = max(0, int(x) - r), min(w, int(x) + r + 1)
        y0, y1 = max(0, int(y) - r), min(h, int(y) + r + 1)
        sub = veg[y0:y1, x0:x1]
        if not sub.any():
            continue
        yy, xx = np.nonzero(sub)
        xx = xx + x0 + 0.5
        yy = yy + y0 + 0.5
        d2 = (xx - x) ** 2 + (yy - y) ** 2
        dentro = d2 <= radio_px ** 2
        if not dentro.any():
            continue
        # Pixel verde mas cercano -> su mancha -> centroide de la parte de la mancha dentro del radio
        k = np.argmin(np.where(dentro, d2, np.inf))
        etiqueta = lab[int(yy[k] - 0.5), int(xx[k] - 0.5)]
        sel = dentro & (lab[(yy - 0.5).astype(int), (xx - 0.5).astype(int)] == etiqueta)
        nuevos[i] = [xx[sel].mean(), yy[sel].mean()]
        validos[i] = True
    return nuevos, validos


def _split(col_off: int, row_off: int, tile: int, bloque: int, val: float, test: float, semilla: int) -> str:
    """Particion espacial por bloques de tiles (evita que train y valid sean tiles vecinos casi iguales)."""
    bx, by = col_off // (tile * bloque), row_off // (tile * bloque)
    h = int(hashlib.md5(f"{semilla}-{bx}-{by}".encode()).hexdigest(), 16) % 10000 / 10000
    if h < test:
        return "test"
    if h < test + val:
        return "valid"
    return "train"


def preparar_dataset(
    raster: str,
    puntos: str,
    area: str,
    salida: str,
    tile: int = 192,
    solape: int = 0,
    caja_m: float = 0.20,
    refinar: bool = False,
    radio_refinar_m: float = 0.08,
    val: float = 0.15,
    test: float = 0.15,
    bloque: int = 4,
    semilla: int = 0,
    bandas=(1, 2, 3),
    prefijo: str = "",
    log=print,
    min_dentro: float = 0.4,
) -> dict:
    out = Path(salida)
    cocos = {}
    for s in ("train", "valid", "test"):
        (out / s).mkdir(parents=True, exist_ok=True)
        ann_path = out / s / "_annotations.coco.json"
        if ann_path.exists():  # permite acumular varios lotes/ortomosaicos en el mismo dataset
            cocos[s] = json.loads(ann_path.read_text(encoding="utf-8"))
        else:
            cocos[s] = {
                "info": {"description": "Vista Zenit - girasol emergente"},
                "images": [], "annotations": [],
                "categories": [{"id": 1, "name": "girasol", "supercategory": "planta"}],
            }

    stats = {"tiles": 0, "plantas": 0, "descartadas_refinar": 0, "max_por_tile": 0,
             "por_split": {"train": 0, "valid": 0, "test": 0}}
    with rasterio.open(raster) as ds:
        res = abs(ds.transform.a)
        caja_px = caja_m / res
        geom = leer_poligono(area, ds.crs)
        geom_p = prep(geom)
        gdf = leer_puntos(puntos, ds.crs)
        gdf = gdf[gdf.within(geom)]
        xy = np.c_[gdf.geometry.x.values, gdf.geometry.y.values]
        inv = ~ds.transform
        cols, rows = inv * (xy[:, 0], xy[:, 1]) if len(xy) else (np.array([]), np.array([]))
        cols, rows = np.asarray(cols), np.asarray(rows)
        log(f"{len(cols)} puntos dentro del area etiquetada. GSD {res*100:.1f} cm/px -> caja {caja_px:.1f} px")

        escalado = EscaladoRGB(ds, bandas)
        tiles = generar_tiles(ds.width, ds.height, tile, solape, ds.transform, geom)
        stem = prefijo or Path(raster).stem
        # Si este ortomosaico ya estaba en el dataset, se reemplazan sus datos (no se duplican)
        for s, coco in cocos.items():
            viejas = {im["id"] for im in coco["images"] if im["file_name"].startswith(f"{stem}_c")}
            if viejas:
                for im in coco["images"]:
                    if im["id"] in viejas:
                        (out / s / im["file_name"]).unlink(missing_ok=True)
                coco["images"] = [im for im in coco["images"] if im["id"] not in viejas]
                coco["annotations"] = [a for a in coco["annotations"] if a["image_id"] not in viejas]
                log(f"'{stem}' ya estaba en el dataset ({s}): se reemplaza.")

        prox_img = {s: max((x["id"] for x in c["images"]), default=0) + 1 for s, c in cocos.items()}
        prox_ann = {s: max((x["id"] for x in c["annotations"]), default=0) + 1 for s, c in cocos.items()}
        for t in tiles:
            x0, y0 = ds.transform * (t.col_off, t.row_off)
            x1, y1 = ds.transform * (t.col_off + tile, t.row_off + tile)
            caja = box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            if not geom_p.intersects(caja):
                continue
            completo = geom_p.contains(caja)
            if not completo and geom.intersection(caja).area / caja.area < min_dentro:
                continue
            img, mask = leer_tile_rgb(ds, t, bandas, escalado)
            if completo:
                dentro = np.ones_like(mask)
            else:
                # Fuera del poligono no sabemos si "no hay punto" significa "no hay planta":
                # esa parte del bloque se pinta de negro para que el modelo no aprenda de ella.
                dentro = geometry_mask([geom], out_shape=mask.shape, invert=True,
                                       transform=ds.window_transform(t.window))
                img[~dentro] = 0
            if (mask & dentro).sum() < 0.95 * dentro.sum():
                continue
            m = (cols >= t.col_off) & (cols < t.col_off + tile) & (rows >= t.row_off) & (rows < t.row_off + tile)
            pts = np.c_[cols[m] - t.col_off, rows[m] - t.row_off]
            if refinar and len(pts):
                pts, ok = refinar_puntos(img, pts, radio_refinar_m / res)
                stats["descartadas_refinar"] += int((~ok).sum())
                pts = pts[ok]

            split = _split(t.col_off, t.row_off, tile, bloque, val, test, semilla)
            coco = cocos[split]
            nombre = f"{stem}_c{t.col_off}_r{t.row_off}.png"
            Image.fromarray(img).save(out / split / nombre)
            img_id = prox_img[split]
            prox_img[split] += 1
            coco["images"].append({"id": img_id, "file_name": nombre, "width": tile, "height": tile})
            n = 0
            for px, py in pts:
                bx0, by0 = max(0.0, px - caja_px / 2), max(0.0, py - caja_px / 2)
                bx1, by1 = min(tile, px + caja_px / 2), min(tile, py + caja_px / 2)
                if (bx1 - bx0) * (by1 - by0) < 0.4 * caja_px ** 2:
                    continue  # planta cortada por el borde del tile
                coco["annotations"].append({
                    "id": prox_ann[split], "image_id": img_id, "category_id": 1,
                    "bbox": [round(bx0, 2), round(by0, 2), round(bx1 - bx0, 2), round(by1 - by0, 2)],
                    "area": round((bx1 - bx0) * (by1 - by0), 2), "iscrowd": 0,
                })
                prox_ann[split] += 1
                n += 1
            stats["tiles"] += 1
            stats["plantas"] += n
            stats["max_por_tile"] = max(stats["max_por_tile"], n)
            stats["por_split"][split] += 1

    # Con areas chicas el reparto por zonas puede dejar valid/test vacios: se mueven
    # algunas imagenes de train para que el entrenamiento pueda validar.
    for s in ("valid", "test"):
        if not cocos[s]["images"] and len(cocos["train"]["images"]) >= 5:
            n_mover = max(1, len(cocos["train"]["images"]) // 10)
            for im in cocos["train"]["images"][-n_mover:]:
                (out / "train" / im["file_name"]).replace(out / s / im["file_name"])
                anns = [a for a in cocos["train"]["annotations"] if a["image_id"] == im["id"]]
                cocos[s]["images"].append(im)
                cocos[s]["annotations"].extend(anns)
                stats["por_split"]["train"] -= 1
                stats["por_split"][s] += 1
            ids = {im["id"] for im in cocos["train"]["images"][-n_mover:]}
            cocos["train"]["images"] = cocos["train"]["images"][:-n_mover]
            cocos["train"]["annotations"] = [a for a in cocos["train"]["annotations"] if a["image_id"] not in ids]

    for s, coco in cocos.items():
        with open(out / s / "_annotations.coco.json", "w", encoding="utf-8") as f:
            json.dump(coco, f)
    log(json.dumps(stats, indent=2))
    if stats["max_por_tile"] > 250:
        log("ATENCION: hay tiles con mas de 250 plantas. RF-DETR devuelve como maximo 300 objetos "
            "por imagen; reduzca --tile (p.ej. 160) para no perder plantas.")
    for s in ("valid", "test"):
        if not cocos[s]["images"]:
            log(f"ATENCION: el split '{s}' quedo vacio. Use un area mas grande.")
    return stats
