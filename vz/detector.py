"""Envoltorio del modelo RF-DETR (Apache 2.0) para inferencia por lotes.

Acepta tanto un checkpoint de entrenamiento (.pth) como un modelo exportado (.onnx).
Para ONNX con GPU instalar `onnxruntime-gpu`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, Sequence

import numpy as np


class Detector(Protocol):
    nombre: str

    def predecir(self, imagenes: Sequence[np.ndarray], umbral: float) -> list[tuple[np.ndarray, np.ndarray]]:
        """Para cada imagen HxWx3 uint8 RGB devuelve (cajas xyxy en px, confianzas)."""
        ...


class DetectorRFDETR:
    def __init__(self, modelo: str | Path, device: str = "auto"):
        try:
            from rfdetr import RFDETRInference
        except ImportError as e:  # pragma: no cover
            raise ImportError("Falta rfdetr. Instalar con: pip install \"rfdetr[onnx]\"") from e
        self.ruta = Path(modelo)
        if not self.ruta.exists():
            raise FileNotFoundError(f"No existe el modelo {self.ruta}")
        self.nombre = f"RF-DETR ({self.ruta.name})"
        self._pred = RFDETRInference(str(self.ruta), device=device)

    def predecir(self, imagenes, umbral):
        res = self._pred.predict(list(imagenes), threshold=umbral)
        if not isinstance(res, (list, tuple)):
            res = [res]
        salida = []
        for det in res:
            if det is None or len(det) == 0:
                salida.append((np.zeros((0, 4), np.float32), np.zeros(0, np.float32)))
                continue
            conf = det.confidence if det.confidence is not None else np.ones(len(det), np.float32)
            salida.append((np.asarray(det.xyxy, np.float32), np.asarray(conf, np.float32)))
        return salida


class DetectorExG:
    """Detector de referencia SIN IA: indice de verdor ExG + componentes conexas.

    Sirve para probar el flujo completo antes de tener un modelo entrenado y como
    linea base. No separa plantas en contacto (para eso esta el modelo).
    """

    nombre = "ExG + componentes (linea base)"

    def __init__(self, umbral_exg: float = 0.10, area_min_px: int = 6):
        self.umbral_exg = umbral_exg
        self.area_min_px = area_min_px

    def predecir(self, imagenes, umbral):
        from scipy import ndimage

        salida = []
        for img in imagenes:
            f = img.astype(np.float32) / 255.0
            s = f.sum(axis=2) + 1e-6
            r, g, b = f[..., 0] / s, f[..., 1] / s, f[..., 2] / s
            exg = 2 * g - r - b
            veg = exg > self.umbral_exg
            lab, n = ndimage.label(veg)
            cajas, confs = [], []
            for i, sl in enumerate(ndimage.find_objects(lab), start=1):
                if sl is None:
                    continue
                area = int((lab[sl] == i).sum())
                if area < self.area_min_px:
                    continue
                y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
                conf = float(np.clip(exg[sl][lab[sl] == i].mean() * 3, 0, 1))
                if conf < umbral:
                    continue
                cajas.append([x0, y0, x1, y1])
                confs.append(conf)
            salida.append((np.array(cajas, np.float32).reshape(-1, 4), np.array(confs, np.float32)))
        return salida


def cargar_detector(modelo: str | None, device: str = "auto") -> Detector:
    if modelo is None or modelo.lower() == "exg":
        return DetectorExG()
    return DetectorRFDETR(modelo, device=device)
