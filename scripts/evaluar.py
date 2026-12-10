"""Evalua detecciones contra una capa de referencia (conteo manual) emparejando punto a punto.

Imprime precision, recall, F1, error de conteo y error de ubicacion para varios umbrales
de confianza, y guarda la tabla en CSV. Sirve tambien para medir el metodo de la grilla.

Ejemplo:
  python scripts/evaluar.py --pred resultados/lote1/plantas.gpkg --ref conteo_manual.shp \
      --area parcela_control.shp --radio 0.10 --csv resultados/lote1/evaluacion.csv
"""
import argparse
import csv

import _ruta  # noqa: F401
from vz.evaluacion import evaluar


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pred", required=True, help="puntos detectados (con campo CONF)")
    ap.add_argument("--ref", required=True, help="puntos de referencia (verdad)")
    ap.add_argument("--area", help="poligono donde la referencia esta completa")
    ap.add_argument("--radio", type=float, default=0.10, help="m; distancia maxima para contar acierto")
    ap.add_argument("--campo-conf", default="CONF")
    ap.add_argument("--csv", help="guardar la tabla")
    a = ap.parse_args()

    filas = evaluar(a.pred, a.ref, a.area, a.radio, campo_conf=a.campo_conf)
    cols = ["umbral", "pred", "ref", "TP", "FP", "FN", "precision", "recall", "F1",
            "error_conteo_pct", "err_ubic_mediana_cm", "recall_plantas_cercanas"]
    print(" | ".join(f"{c:>10}" for c in cols))
    for f in filas:
        print(" | ".join(f"{str(f[c]):>10}" for c in cols))
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
            w.writeheader()
            w.writerows(filas)
        print(f"Tabla guardada en {a.csv}")


if __name__ == "__main__":
    main()
