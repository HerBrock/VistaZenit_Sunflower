"""Lectura por ventanas (tiling) de ortomosaicos GeoTIFF de cualquier tamano.

Nunca se carga el raster completo en memoria: cada bloque se lee con
rasterio.windows. Esto permite procesar archivos de mas de 13 GB con 16 GB de RAM.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Sequence

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import Window
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry
from shapely.prepared import prep


@dataclass(frozen=True)
class Tile:
    idx: int
    col_off: int
    row_off: int
    size: int
    # Region "nucleo" (coordenadas de pixel del raster) que pertenece a este bloque.
    # Una deteccion se conserva solo si su centro cae dentro del nucleo, de modo que
    # las zonas de solape quedan repartidas sin duplicados entre bloques vecinos.
    core: tuple[float, float, float, float]  # (col_min, row_min, col_max, row_max)

    @property
    def window(self) -> Window:
        return Window(self.col_off, self.row_off, self.size, self.size)


def generar_tiles(
    width: int,
    height: int,
    tile: int,
    overlap: int,
    transform=None,
    area: BaseGeometry | None = None,
) -> list[Tile]:
    """Divide el raster en bloques cuadrados de `tile` px con `overlap` px de solape.

    Si se pasa `area` (en el CRS del raster) solo se generan los bloques que la intersectan.
    """
    if overlap >= tile:
        raise ValueError("El solape debe ser menor que el tamano de bloque.")
    step = tile - overlap
    half = overlap / 2.0

    col0, row0, col1, row1 = 0, 0, width, height
    area_p = None
    if area is not None:
        inv = ~transform
        xs, ys = [], []
        minx, miny, maxx, maxy = area.bounds
        for x, y in [(minx, miny), (minx, maxy), (maxx, miny), (maxx, maxy)]:
            c, r = inv * (x, y)
            xs.append(c)
            ys.append(r)
        col0 = max(0, int(np.floor(min(xs))))
        row0 = max(0, int(np.floor(min(ys))))
        col1 = min(width, int(np.ceil(max(xs))))
        row1 = min(height, int(np.ceil(max(ys))))
        area_p = prep(area)

    cols = list(range(col0, max(col0 + 1, col1 - overlap), step))
    rows = list(range(row0, max(row0 + 1, row1 - overlap), step))

    tiles: list[Tile] = []
    idx = 0
    for r in rows:
        for c in cols:
            # Nucleo: mitad del solape hacia cada lado; en los bordes del recorrido se extiende.
            cmin = c + half if c != cols[0] else -np.inf
            rmin = r + half if r != rows[0] else -np.inf
            cmax = c + tile - half if c != cols[-1] else np.inf
            rmax = r + tile - half if r != rows[-1] else np.inf
            if area_p is not None:
                x0, y0 = transform * (c, r)
                x1, y1 = transform * (c + tile, r + tile)
                if not area_p.intersects(box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))):
                    continue
            tiles.append(Tile(idx, c, r, tile, (cmin, rmin, cmax, rmax)))
            idx += 1
    return tiles


class EscaladoRGB:
    """Convierte bandas de cualquier tipo (uint8, uint16, float) a uint8 RGB.

    Para uint8 no se toca nada. Para otros tipos se calculan percentiles 2-98 por banda
    sobre una version reducida del raster (lectura con decimacion, barata).
    """

    def __init__(self, ds: rasterio.DatasetReader, bandas: Sequence[int]):
        self.bandas = list(bandas)
        self.dtype = np.dtype(ds.dtypes[self.bandas[0] - 1])
        self.lo = self.hi = None
        if self.dtype != np.uint8:
            escala = max(1, int(max(ds.width, ds.height) / 2048))
            out_shape = (len(self.bandas), max(1, ds.height // escala), max(1, ds.width // escala))
            arr = ds.read(self.bandas, out_shape=out_shape, resampling=Resampling.nearest, masked=True)
            self.lo = np.zeros(len(self.bandas), dtype=np.float32)
            self.hi = np.ones(len(self.bandas), dtype=np.float32)
            for i in range(len(self.bandas)):
                v = arr[i].compressed()
                if v.size:
                    self.lo[i], self.hi[i] = np.percentile(v, [2, 98])
                    if self.hi[i] <= self.lo[i]:
                        self.hi[i] = self.lo[i] + 1

    def __call__(self, arr: np.ndarray) -> np.ndarray:
        """arr: (bandas, H, W) -> (H, W, 3) uint8."""
        if self.dtype == np.uint8:
            out = arr
        else:
            a = arr.astype(np.float32)
            a = (a - self.lo[:, None, None]) / (self.hi - self.lo)[:, None, None]
            out = (np.clip(a, 0, 1) * 255).astype(np.uint8)
        return np.ascontiguousarray(np.transpose(out, (1, 2, 0)))


def leer_tile_rgb(
    ds: rasterio.DatasetReader, tile: Tile, bandas: Sequence[int], escalado: EscaladoRGB
) -> tuple[np.ndarray, np.ndarray]:
    """Lee un bloque. Devuelve (imagen HxWx3 uint8, mascara HxW bool de pixeles validos).

    Las lecturas fuera del raster se rellenan con 0 para que todos los bloques
    tengan el mismo tamano (misma escala para el modelo).
    """
    w = tile.window
    arr = ds.read(list(bandas), window=w, boundless=True, fill_value=0)
    mask = ds.read_masks(1, window=w, boundless=True) > 0
    img = escalado(arr)
    img[~mask] = 0
    return img, mask


def iterar_tiles(
    ds: rasterio.DatasetReader,
    tiles: Sequence[Tile],
    bandas: Sequence[int],
    escalado: EscaladoRGB,
    min_validos: float = 0.02,
) -> Iterator[tuple[Tile, np.ndarray]]:
    """Recorre los bloques saltando los que son casi todo nodata."""
    for t in tiles:
        img, mask = leer_tile_rgb(ds, t, bandas, escalado)
        if mask.mean() < min_validos:
            yield t, None
            continue
        yield t, img
