"""Exporta un checkpoint entrenado a ONNX para inferencia rapida (onnxruntime-gpu).

Ejemplo:
  python scripts/exportar_onnx.py --checkpoint modelos/girasol_v1/checkpoint_best_total.pth --salida modelos/onnx_v1
"""
import argparse

import _ruta  # noqa: F401
import vz  # noqa: F401  (fija la carpeta de pesos base)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--resolucion", type=int, default=512)
    ap.add_argument("--lote", type=int, default=8, help="lote fijo del modelo exportado")
    a = ap.parse_args()

    from rfdetr import RFDETRSmall

    modelo = RFDETRSmall(pretrain_weights=a.checkpoint)
    ruta = modelo.export(output_dir=a.salida, format="onnx", shape=(a.resolucion, a.resolucion),
                         batch_size=a.lote, dynamic_batch=True)
    print(f"Modelo ONNX: {ruta}")


if __name__ == "__main__":
    main()
