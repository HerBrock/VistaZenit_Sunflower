"""Pipeline de deteccion: ortomosaico -> bloques -> modelo -> puntos georreferenciados."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from scipy.spatial import cKDTree
from shapely import points as shp_points

from . import __version__
from .detector import Detector
from .export import exportar_puntos
from .geo import leer_poligono, superficie_m2
from .raster import EscaladoRGB, generar_tiles, iterar_tiles


@dataclass
class Parametros:
    raster: str
    modelo: str
    salida: str
    tile: int = 192
    solape: int = 48
    umbral: float = 0.30
    umbral_revision: float = 0.50
    lote: int = 8
    dist_min_m: float = 0.06
    bandas: list[int] = field(default_factory=lambda: [1, 2, 3])
    area: str | None = None
    superficie: str | None = None
    crs_salida: str | None = None

    def huella(self) -> str:
        """Identifica los parametros que afectan a las detecciones crudas (para reanudar)."""
        clave = {k: getattr(self, k) for k in ("raster", "modelo", "tile", "solape", "umbral", "bandas", "area")}
        return hashlib.sha1(json.dumps(clave, sort_keys=True).encode()).hexdigest()[:12]


def _nms_puntos(xy: np.ndarray, conf: np.ndarray, radio: float) -> np.ndarray:
    """Supresion de duplicados por distancia: conserva el punto de mayor confianza.

    Devuelve un indice booleano de puntos conservados.
    """
    keep = np.ones(len(xy), bool)
    if len(xy) < 2 or radio <= 0:
        return keep
    pares = cKDTree(xy).query_pairs(radio, output_type="ndarray")
    if len(pares) == 0:
        return keep
    vecinos: dict[int, list[int]] = {}
    for a, b in pares:
        vecinos.setdefault(int(a), []).append(int(b))
        vecinos.setdefault(int(b), []).append(int(a))
    for i in sorted(vecinos, key=lambda k: -conf[k]):
        if keep[i]:
            for j in vecinos[i]:
                if conf[j] <= conf[i]:
                    keep[j] = False
    return keep


def procesar(p: Parametros, detector: Detector, reanudar: bool = True, log=print) -> dict:
    t0 = time.time()
    salida = Path(p.salida)
    salida.mkdir(parents=True, exist_ok=True)
    prog_path = salida / "_progreso.jsonl"

    with rasterio.open(p.raster) as ds:
        if ds.crs is None:
            raise ValueError("El ortomosaico no tiene CRS: no se puede georreferenciar la salida.")
        if max(p.bandas) > ds.count:
            raise ValueError(f"El raster tiene {ds.count} bandas; se pidieron {p.bandas}.")
        res_x = abs(ds.transform.a)
        area = leer_poligono(p.area, ds.crs) if p.area else None
        tiles = generar_tiles(ds.width, ds.height, p.tile, p.solape, ds.transform, area)
        log(f"Raster {ds.width}x{ds.height} px, {ds.count} bandas, CRS {ds.crs.to_string()}, "
            f"{len(tiles)} bloques de {p.tile}px (solape {p.solape}px).")

        # --- Reanudacion ---
        hecho: set[int] = set()
        cols, rows, confs = [], [], []
        huella = p.huella()
        if reanudar and prog_path.exists():
            with open(prog_path, encoding="utf-8") as f:
                lineas = f.read().splitlines()
            cab = json.loads(lineas[0]) if lineas else {}
            if cab.get("huella") == huella:
                for ln in lineas[1:]:
                    try:
                        r = json.loads(ln)
                    except json.JSONDecodeError:
                        break  # ultima linea cortada por una interrupcion
                    hecho.add(r["t"])
                    for c, rw, cf in r["d"]:
                        cols.append(c); rows.append(rw); confs.append(cf)
                log(f"Reanudando: {len(hecho)} bloques ya procesados.")
            else:
                log("Los parametros cambiaron: se empieza de cero.")
                prog_path.unlink()
        if not prog_path.exists():
            with open(prog_path, "w", encoding="utf-8") as f:
                f.write(json.dumps({"huella": huella, "parametros": asdict(p)}) + "\n")

        # --- Inferencia por lotes ---
        pendientes = [t for t in tiles if t.idx not in hecho]
        escalado = EscaladoRGB(ds, p.bandas)
        lote_t, lote_img = [], []
        n_proc = 0
        prog = open(prog_path, "a", encoding="utf-8")

        def vaciar():
            nonlocal n_proc
            if not lote_t:
                return
            resultados = detector.predecir(lote_img, p.umbral) if lote_img else []
            it = iter(resultados)
            for t, img in zip(lote_t, lote_img_full):
                dets = []
                if img is not None:
                    cajas, cf = next(it)
                    cx = (cajas[:, 0] + cajas[:, 2]) / 2 + t.col_off
                    cy = (cajas[:, 1] + cajas[:, 3]) / 2 + t.row_off
                    cmin, rmin, cmax, rmax = t.core
                    m = (cx >= cmin) & (cx < cmax) & (cy >= rmin) & (cy < rmax)
                    dets = [[round(float(a), 2), round(float(b), 2), round(float(c), 4)]
                            for a, b, c in zip(cx[m], cy[m], cf[m])]
                    for a, b, c in dets:
                        cols.append(a); rows.append(b); confs.append(c)
                prog.write(json.dumps({"t": t.idx, "d": dets}) + "\n")
            prog.flush()
            n_proc += len(lote_t)
            lote_t.clear(); lote_img.clear(); lote_img_full.clear()

        lote_img_full: list = []
        ultimo_log = time.time()
        try:
            for t, img in iterar_tiles(ds, pendientes, p.bandas, escalado):
                lote_t.append(t)
                lote_img_full.append(img)
                if img is not None:
                    lote_img.append(img)
                if len(lote_img) >= p.lote or len(lote_t) >= p.lote * 4:
                    vaciar()
                if time.time() - ultimo_log > 10:
                    ultimo_log = time.time()
                    total = len(hecho) + n_proc
                    vel = n_proc / max(1e-6, time.time() - t0)
                    resta = (len(tiles) - total) / max(vel, 1e-6)
                    log(f"  {total}/{len(tiles)} bloques, {len(confs)} detecciones, "
                        f"~{resta/60:.1f} min restantes")
            vaciar()
        finally:
            prog.close()

        # --- Unificacion: eliminar duplicados residuales en bordes / dentro del bloque ---
        cols_a = np.asarray(cols, np.float64)
        rows_a = np.asarray(rows, np.float64)
        conf_a = np.asarray(confs, np.float32)
        keep = _nms_puntos(np.c_[cols_a, rows_a], conf_a, p.dist_min_m / res_x)
        cols_a, rows_a, conf_a = cols_a[keep], rows_a[keep], conf_a[keep]
        xs, ys = ds.transform * (cols_a, rows_a)
        crs = ds.crs

    gdf = gpd.GeoDataFrame(
        {"CONF": np.round(conf_a, 4), "REVISAR": (conf_a < p.umbral_revision).astype(np.int16)},
        geometry=shp_points(np.c_[xs, ys]) if len(conf_a) else [],
        crs=crs,
    )
    if area is not None:
        gdf = gdf[gdf.within(area)]
    gdf = gdf.sort_values("CONF", ascending=False).reset_index(drop=True)
    gdf.insert(0, "ID", np.arange(1, len(gdf) + 1, dtype=np.int64))

    resumen = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "version_app": __version__,
        "ortomosaico": str(p.raster),
        "modelo": detector.nombre,
        "crs_original": crs.to_string(),
        "plantas_total": int(len(gdf)),
        "plantas_a_revisar": int(gdf["REVISAR"].sum()) if len(gdf) else 0,
        "parametros": asdict(p),
        "duracion_s": round(time.time() - t0, 1),
    }
    if p.superficie:
        sup = leer_poligono(p.superficie, crs)
        s_m2 = superficie_m2(sup, crs)
        n_in = int(gdf.within(sup).sum())
        resumen.update({
            "superficie_efectiva_m2": round(s_m2, 2),
            "superficie_efectiva_ha": round(s_m2 / 10000, 4),
            "plantas_en_superficie": n_in,
            "densidad_pl_ha": round(n_in / s_m2 * 10000, 1) if s_m2 > 0 else None,
        })

    archivos = exportar_puntos(gdf, salida, p.crs_salida)
    resumen["archivos"] = [str(a) for a in archivos]
    with open(salida / "resumen.json", "w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=2)
    log(f"Listo: {resumen['plantas_total']} plantas "
        f"({resumen['plantas_a_revisar']} a revisar) en {resumen['duracion_s']} s.")
    if "densidad_pl_ha" in resumen:
        log(f"Superficie efectiva {resumen['superficie_efectiva_ha']} ha -> "
            f"{resumen['densidad_pl_ha']} pl/ha")
    return resumen
