"""Exportacion de la capa de puntos a GeoPackage, Shapefile y CSV."""
from __future__ import annotations

from pathlib import Path

import geopandas as gpd


def exportar_puntos(gdf: gpd.GeoDataFrame, carpeta: Path, crs_salida: str | None = None,
                    nombre: str = "plantas") -> list[Path]:
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    if crs_salida:
        gdf = gdf.to_crs(crs_salida)

    gpkg = carpeta / f"{nombre}.gpkg"
    shp = carpeta / f"{nombre}.shp"
    csv = carpeta / f"{nombre}.csv"

    gdf.to_file(gpkg, layer=nombre, driver="GPKG", engine="pyogrio")
    # Shapefile: nombres de campo <= 10 caracteres; genera .shp .shx .dbf .prj .cpg
    gdf.to_file(shp, driver="ESRI Shapefile", engine="pyogrio", encoding="UTF-8")

    tabla = gdf.drop(columns="geometry").copy()
    tabla["X"] = gdf.geometry.x.round(4 if gdf.crs and gdf.crs.is_projected else 9)
    tabla["Y"] = gdf.geometry.y.round(4 if gdf.crs and gdf.crs.is_projected else 9)
    tabla.to_csv(csv, index=False)
    return [gpkg, shp, csv]
