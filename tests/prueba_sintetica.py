"""Prueba de punta a punta con un ortomosaico sintetico (sin GPU ni modelo).

Genera hileras de 'plantas' verdes sobre suelo, corre el pipeline con el detector ExG,
prepara un dataset COCO y evalua contra la verdad conocida.
  python tests/prueba_sintetica.py [carpeta_temporal]
"""
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import geopandas as gpd  # noqa: E402
from shapely.geometry import Point, box  # noqa: E402

from vz.dataset import preparar_dataset  # noqa: E402
from vz.detector import DetectorExG  # noqa: E402
from vz.evaluacion import evaluar  # noqa: E402
from vz.pipeline import Parametros, procesar  # noqa: E402

tmp = Path(sys.argv[1] if len(sys.argv) > 1 else "prueba_tmp")
tmp.mkdir(exist_ok=True)
rng = np.random.default_rng(1)
W = H = 1500
gsd = 0.03
x0, y0 = 500000.0, 6200000.0
tr = from_origin(x0, y0, gsd, gsd)
img = np.zeros((3, H, W), np.uint8)
img[0], img[1], img[2] = 150, 115, 85  # suelo
img = (img + rng.integers(-10, 10, img.shape)).clip(0, 255).astype(np.uint8)
yy, xx = np.mgrid[0:H, 0:W]
verdad = []
for fila in np.arange(0.4, H * gsd, 0.70):          # surcos a 70 cm
    for col in np.arange(0.3, W * gsd, 0.25):       # plantas a 25 cm
        if rng.random() < 0.08:
            continue                                # fallas de siembra
        cx = (col + rng.normal(0, 0.03)) / gsd
        cy = (fila + rng.normal(0, 0.02)) / gsd
        r = rng.uniform(2.0, 3.5)
        x_lo, x_hi = int(max(0, cx - 5)), int(min(W, cx + 6))
        y_lo, y_hi = int(max(0, cy - 5)), int(min(H, cy + 6))
        if x_hi <= x_lo or y_hi <= y_lo:
            continue
        sub = (xx[y_lo:y_hi, x_lo:x_hi] - cx) ** 2 + (yy[y_lo:y_hi, x_lo:x_hi] - cy) ** 2 < r * r
        for b, v in enumerate((70, 150, 50)):
            img[b, y_lo:y_hi, x_lo:x_hi][sub] = v
        verdad.append(Point(*(tr * (cx + 0.5, cy + 0.5))))  # centro del pixel
# franja nodata a la derecha
img[:, :, 1400:] = 0
verdad = [p for p in verdad if (~tr * (p.x, p.y))[0] < 1400]

ras = tmp / "orto.tif"
with rasterio.open(ras, "w", driver="GTiff", width=W, height=H, count=3, dtype="uint8",
                   crs="EPSG:32720", transform=tr, nodata=0, tiled=True) as ds:
    ds.write(img)
ref = gpd.GeoDataFrame(geometry=verdad, crs="EPSG:32720")
ref.to_file(tmp / "verdad.gpkg")
ref.to_crs("EPSG:4326").to_file(tmp / "verdad_4326.shp")   # probar otra proyeccion
sup = gpd.GeoDataFrame(geometry=[box(x0 + 3, y0 - 40, x0 + 38, y0 - 3)], crs="EPSG:32720")
sup.to_crs("EPSG:4326").to_file(tmp / "superficie.shp")
print(f"Plantas reales: {len(verdad)}")

p = Parametros(raster=str(ras), modelo="exg", salida=str(tmp / "res"), tile=192, solape=48,
               umbral=0.1, superficie=str(tmp / "superficie.shp"))
r = procesar(p, DetectorExG(), reanudar=False)
# reanudacion: debe leer el progreso y dar el mismo resultado
r2 = procesar(p, DetectorExG(), reanudar=True)
assert r2["plantas_total"] == r["plantas_total"], (r2["plantas_total"], r["plantas_total"])

filas = evaluar(tmp / "res" / "plantas.gpkg", tmp / "verdad_4326.shp", radio_m=0.10, umbrales=[0.1])
print(json.dumps(filas[0], indent=1))
# ExG no separa plantas en contacto (recall < 1): justamente lo que debe resolver el modelo
assert filas[0]["recall"] > 0.9 and filas[0]["precision"] > 0.95

n_in = sum(sup.geometry.iloc[0].contains(g) for g in verdad)
print(f"Densidad real en superficie: {n_in / sup.area.iloc[0] * 1e4:.0f} pl/ha | calculada: {r['densidad_pl_ha']}")

st = preparar_dataset(str(ras), str(tmp / "verdad.gpkg"),
                      str(tmp / "superficie.shp"), str(tmp / "ds"), tile=192, refinar=True, bloque=1)
coco = json.loads((tmp / "ds" / "train" / "_annotations.coco.json").read_text())
assert len(coco["annotations"]) > 0
print("OK")
