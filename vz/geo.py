"""Utilidades geoespaciales: CRS, lectura de capas vectoriales, superficies."""
from __future__ import annotations

from pathlib import Path

import geopandas as gpd
from pyproj import CRS
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union


def crs_metrico(gdf_o_crs, geom_ref: gpd.GeoDataFrame | None = None) -> CRS:
    """Devuelve un CRS proyectado (metros) apto para medir distancias y superficies.

    Si el CRS ya es proyectado se usa tal cual; si es geografico (lat/lon) se
    estima la zona UTM correspondiente a la geometria.
    """
    crs = CRS.from_user_input(gdf_o_crs.crs if hasattr(gdf_o_crs, "crs") else gdf_o_crs)
    if crs.is_projected:
        return crs
    ref = geom_ref if geom_ref is not None else gdf_o_crs
    if not hasattr(ref, "estimate_utm_crs"):
        raise ValueError("Se necesita una geometria para estimar la zona UTM.")
    return ref.estimate_utm_crs()


def leer_poligono(path: str | Path, crs_destino) -> BaseGeometry:
    """Lee un Shapefile/GeoPackage/GeoJSON de poligonos, lo reproyecta y une en una sola geometria."""
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        raise ValueError(f"La capa {path} no tiene CRS definido (falta el .prj).")
    gdf = gdf.to_crs(crs_destino)
    geom = unary_union([g for g in gdf.geometry if g is not None and not g.is_empty])
    if geom.is_empty:
        raise ValueError(f"La capa {path} no contiene poligonos validos.")
    return geom.buffer(0)


def leer_puntos(path: str | Path, crs_destino=None) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(path)
    if gdf.crs is None:
        raise ValueError(f"La capa {path} no tiene CRS definido (falta el .prj).")
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
    # Multipuntos -> puntos
    gdf = gdf.explode(index_parts=False).reset_index(drop=True)
    gdf = gdf[gdf.geometry.geom_type == "Point"]
    if crs_destino is not None:
        gdf = gdf.to_crs(crs_destino)
    return gdf


def superficie_m2(geom: BaseGeometry, crs) -> float:
    """Superficie en m2 calculada en un CRS proyectado adecuado."""
    gs = gpd.GeoSeries([geom], crs=crs)
    return float(gs.to_crs(crs_metrico(gs)).area.iloc[0])
