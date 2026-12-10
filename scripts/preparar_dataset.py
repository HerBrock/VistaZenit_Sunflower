"""Genera un dataset COCO (train/valid/test) para RF-DETR a partir de un GeoTIFF y una capa de puntos.

Ejecutar una vez por ortomosaico con la misma --salida para acumular varios lotes.

Ejemplo (pseudo-etiquetas de la grilla, corrigiendo su posicion con el verde real):
  python scripts/preparar_dataset.py --raster lote.tif --puntos puntos_grilla.shp \
      --area zona_etiquetada.shp --salida datos/girasol --refinar
"""
import argparse

import _ruta  # noqa: F401
from vz.dataset import preparar_dataset


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raster", required=True)
    ap.add_argument("--puntos", required=True, help="capa de puntos-planta (shp/gpkg)")
    ap.add_argument("--area", required=True, help="poligono donde los puntos estan completos")
    ap.add_argument("--salida", required=True, help="carpeta del dataset")
    ap.add_argument("--tile", type=int, default=192)
    ap.add_argument("--solape", type=int, default=0)
    ap.add_argument("--caja", type=float, default=0.20, help="lado de la caja por planta, en metros")
    ap.add_argument("--refinar", action="store_true",
                    help="mueve cada punto al centro del verde cercano y descarta puntos sin vegetacion")
    ap.add_argument("--radio-refinar", type=float, default=0.08, help="m")
    ap.add_argument("--val", type=float, default=0.15)
    ap.add_argument("--test", type=float, default=0.15)
    ap.add_argument("--bloque", type=int, default=4, help="tiles por lado de cada bloque espacial del split")
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--bandas", default="1,2,3")
    a = ap.parse_args()
    preparar_dataset(a.raster, a.puntos, a.area, a.salida, a.tile, a.solape, a.caja, a.refinar,
                     a.radio_refinar, a.val, a.test, a.bloque, a.semilla,
                     [int(b) for b in a.bandas.split(",")])


if __name__ == "__main__":
    main()
