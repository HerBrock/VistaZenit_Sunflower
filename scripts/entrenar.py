"""Fine-tuning de RF-DETR Small sobre el dataset preparado.

Pensado para GTX 1660 Ti (6 GB): lote 2 con acumulacion 8 (= lote efectivo 16).
Si falta memoria (CUDA out of memory) baje --lote a 1 y suba --acum a 16.

Ejemplo:
  python scripts/entrenar.py --datos datos/girasol --salida modelos/girasol_v1 --epocas 50
"""
import argparse

import _ruta  # noqa: F401
import vz  # noqa: F401  (fija la carpeta de pesos base)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--datos", required=True, help="carpeta con train/ valid/ test/")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--epocas", type=int, default=50)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--lote", type=int, default=2)
    ap.add_argument("--acum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--resolucion", type=int, default=512, help="multiplo de 32; los tiles se reescalan a esto")
    ap.add_argument("--pesos", help="checkpoint previo para continuar (p.ej. el entrenado con UAVmulticrop)")
    ap.add_argument("--reanudar", help="checkpoint .ckpt/.pth para retomar un entrenamiento cortado")
    ap.add_argument("--device", default="auto", help="auto | cuda | cpu")
    a = ap.parse_args()

    import torch
    from rfdetr import RFDETRSmall

    if a.device == "auto":
        a.device = "cuda" if torch.cuda.is_available() else "cpu"
        if a.device == "cpu":
            print("AVISO: no se detecto placa NVIDIA; se entrena con el procesador (muy lento).")
    kw = {"pretrain_weights": a.pesos} if a.pesos else {}
    modelo = RFDETRSmall(**kw)
    extra = {"resume": a.reanudar} if a.reanudar else {}
    modelo.train(
        dataset_dir=a.datos,
        output_dir=a.salida,
        epochs=a.epocas,
        batch_size=a.lote,
        grad_accum_steps=a.acum,
        lr=a.lr,
        resolution=a.resolucion,
        device=a.device,
        num_workers=a.workers,
        notes={"proyecto": "Vista Zenit", "cultivo": "girasol emergente"},
        **extra,
    )
    print(f"Listo. El mejor modelo queda en {a.salida}/checkpoint_best_total.pth")


if __name__ == "__main__":
    main()
