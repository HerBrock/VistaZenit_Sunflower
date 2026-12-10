"""Evaluacion punto a punto: compara detecciones contra una capa de referencia.

Una deteccion es acierto (TP) si queda a menos de `radio_m` de una planta de referencia
no emparejada (emparejamiento 1 a 1, de menor a mayor distancia).
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from .geo import crs_metrico, leer_poligono, leer_puntos


def emparejar(pred: np.ndarray, ref: np.ndarray, radio: float):
    """Devuelve (indices_pred, indices_ref, distancias) de los pares emparejados."""
    if len(pred) == 0 or len(ref) == 0:
        return np.array([], int), np.array([], int), np.array([])
    sdm = cKDTree(pred).sparse_distance_matrix(cKDTree(ref), radio, output_type="ndarray")
    if len(sdm) == 0:
        return np.array([], int), np.array([], int), np.array([])
    orden = np.argsort(sdm["v"], kind="stable")
    usado_p = np.zeros(len(pred), bool)
    usado_r = np.zeros(len(ref), bool)
    ip, ir, dd = [], [], []
    for k in orden:
        i, j = sdm["i"][k], sdm["j"][k]
        if usado_p[i] or usado_r[j]:
            continue
        usado_p[i] = usado_r[j] = True
        ip.append(i); ir.append(j); dd.append(sdm["v"][k])
    return np.array(ip), np.array(ir), np.array(dd)


def metricas(pred_xy, pred_conf, ref_xy, radio, umbral, dist_cercania):
    sel = pred_conf >= umbral
    p = pred_xy[sel]
    ip, ir, dd = emparejar(p, ref_xy, radio)
    tp = len(ip)
    fp = len(p) - tp
    fn = len(ref_xy) - tp
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    # Individualizacion: recall sobre plantas de referencia con una vecina muy cerca
    rec_cerca = None
    n_cerca = 0
    if len(ref_xy) > 1:
        dnn, _ = cKDTree(ref_xy).query(ref_xy, k=2)
        cerca = dnn[:, 1] < dist_cercania
        n_cerca = int(cerca.sum())
        if n_cerca:
            emp = np.zeros(len(ref_xy), bool)
            emp[ir] = True
            rec_cerca = float(emp[cerca].mean())
    return {
        "umbral": round(float(umbral), 3),
        "pred": int(len(p)), "ref": int(len(ref_xy)),
        "TP": tp, "FP": fp, "FN": fn,
        "precision": round(prec, 4), "recall": round(rec, 4), "F1": round(f1, 4),
        "error_conteo_pct": round((len(p) - len(ref_xy)) / len(ref_xy) * 100, 2) if len(ref_xy) else None,
        "err_ubic_media_cm": round(float(dd.mean()) * 100, 2) if tp else None,
        "err_ubic_mediana_cm": round(float(np.median(dd)) * 100, 2) if tp else None,
        "err_ubic_p90_cm": round(float(np.percentile(dd, 90)) * 100, 2) if tp else None,
        "plantas_cercanas_ref": n_cerca,
        "recall_plantas_cercanas": None if rec_cerca is None else round(rec_cerca, 4),
    }


def evaluar(pred_path, ref_path, area_path=None, radio_m=0.10, umbrales=None,
            campo_conf="CONF", dist_cercania_m=0.15):
    ref = leer_puntos(ref_path)
    crs = crs_metrico(ref)
    ref = ref.to_crs(crs)
    pred = leer_puntos(pred_path, crs)
    if area_path:
        area = leer_poligono(area_path, crs)
        ref = ref[ref.within(area)]
        pred = pred[pred.within(area)]
    conf = pred[campo_conf].to_numpy(float) if campo_conf in pred.columns else np.ones(len(pred))
    pxy = np.c_[pred.geometry.x, pred.geometry.y]
    rxy = np.c_[ref.geometry.x, ref.geometry.y]
    if umbrales is None:
        umbrales = [0.0] if campo_conf not in pred.columns else np.round(np.arange(0.1, 0.95, 0.05), 2)
    return [metricas(pxy, conf, rxy, radio_m, u, dist_cercania_m) for u in umbrales]
