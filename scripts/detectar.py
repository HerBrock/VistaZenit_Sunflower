"""Detecta plantas en un ortomosaico y genera la capa de puntos.

Ejemplo:
  python scripts/detectar.py --raster lote.tif --modelo modelos/girasol_v1.onnx --salida resultados/lote1
  python scripts/detectar.py --raster lote.tif --modelo exg --salida prueba   (sin IA, para probar el flujo)
"""
import argparse

import _ruta  # noqa: F401
from vz.detector import cargar_detector
from vz.pipeline import Parametros, procesar


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raster", required=True, help="GeoTIFF del ortomosaico")
    ap.add_argument("--modelo", required=True, help="checkpoint .pth, modelo .onnx o 'exg' (linea base sin IA)")
    ap.add_argument("--salida", required=True, help="carpeta de resultados")
    ap.add_argument("--tile", type=int, default=192, help="tamano de bloque en px (igual que en entrenamiento)")
    ap.add_argument("--solape", type=int, default=48, help="solape entre bloques en px")
    ap.add_argument("--umbral", type=float, default=0.30, help="confianza minima (bajo = menos plantas omitidas)")
    ap.add_argument("--umbral-revision", type=float, default=0.50, help="por debajo se marca REVISAR=1")
    ap.add_argument("--lote", type=int, default=8, help="bloques por pasada en GPU")
    ap.add_argument("--dist-min", type=float, default=0.06, help="m; dos detecciones mas cerca se fusionan")
    ap.add_argument("--bandas", default="1,2,3", help="bandas R,G,B (p.ej. 3,2,1 en multiespectral)")
    ap.add_argument("--area", help="poligono de procesamiento (shp/gpkg); por defecto, todo el raster")
    ap.add_argument("--superficie", help="poligono de superficie efectiva para la densidad")
    ap.add_argument("--crs-salida", help="CRS de exportacion, p.ej. EPSG:32720 (por defecto el original)")
    ap.add_argument("--device", default="auto", help="auto | cuda | cpu")
    ap.add_argument("--nuevo", action="store_true", help="ignora el progreso guardado y empieza de cero")
    a = ap.parse_args()

    p = Parametros(
        raster=a.raster, modelo=a.modelo, salida=a.salida, tile=a.tile, solape=a.solape,
        umbral=a.umbral, umbral_revision=a.umbral_revision, lote=a.lote, dist_min_m=a.dist_min,
        bandas=[int(b) for b in a.bandas.split(",")], area=a.area, superficie=a.superficie,
        crs_salida=a.crs_salida,
    )
    procesar(p, cargar_detector(a.modelo, a.device), reanudar=not a.nuevo)


if __name__ == "__main__":
    main()
