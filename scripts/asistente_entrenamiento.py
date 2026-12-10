"""Asistente de entrenamiento paso a paso (lo usa 4_ENTRENAR.bat).

1. Pide uno o varios lotes: ortomosaico .tif + capa de puntos-planta + poligono de la zona marcada.
2. Arma el dataset de entrenamiento en datos/entrenamiento/ (acumula lotes entre ejecuciones).
3. Entrena RF-DETR Small partiendo de los pesos base.
4. Deja el modelo nuevo en modelos/ (el anterior pasa a modelos/anteriores/), listo para 3_DETECTAR.bat.
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import _ruta  # noqa: F401
from vz import RAIZ
from vz.dataset import preparar_dataset

DATOS = RAIZ / "datos" / "entrenamiento"
ENTRENOS = RAIZ / "modelos_entrenamiento"
MODELOS = RAIZ / "modelos"
EN_CURSO = ENTRENOS / "EN_CURSO.txt"
MIN_TILES = 30
PLANTAS_RECOMENDADAS = 5000


def preguntar_archivo(texto: str, extensiones: tuple[str, ...], opcional=False) -> Path | None:
    while True:
        print(f"\n{texto}")
        r = input("> ").strip().strip('"').strip("'").strip()
        if not r:
            if opcional:
                return None
            print("   Tiene que indicar un archivo.")
            continue
        p = Path(r)
        if not p.exists():
            print(f"   No se encuentra el archivo: {p}")
            continue
        if p.suffix.lower() not in extensiones:
            print(f"   El archivo tiene que ser {' o '.join(extensiones)}")
            continue
        return p


def si_no(texto: str) -> bool:
    while True:
        r = input(f"\n{texto} (S/N) > ").strip().lower()
        if r in ("s", "si", "sí"):
            return True
        if r in ("n", "no"):
            return False


def resumen_dataset() -> dict:
    res = {}
    for s in ("train", "valid", "test"):
        f = DATOS / s / "_annotations.coco.json"
        if f.exists():
            c = json.loads(f.read_text(encoding="utf-8"))
            res[s] = (len(c["images"]), len(c["annotations"]))
        else:
            res[s] = (0, 0)
    lotes = set()
    for s in ("train", "valid", "test"):
        for p in (DATOS / s).glob("*.png") if (DATOS / s).exists() else []:
            lotes.add(p.name.rsplit("_c", 1)[0])
    res["lotes"] = sorted(lotes)
    return res


def mostrar_dataset():
    r = resumen_dataset()
    if not r["lotes"]:
        print("Todavia no hay datos de entrenamiento cargados.")
        return r
    print(f"Datos de entrenamiento cargados: {len(r['lotes'])} lote(s): {', '.join(r['lotes'])}")
    for s, nombre in (("train", "entrenamiento"), ("valid", "validacion"), ("test", "prueba")):
        print(f"   {nombre:>13}: {r[s][0]} bloques, {r[s][1]} plantas")
    return r


def agregar_lotes():
    while True:
        print("\n----------------------------------------------------------")
        print(" AGREGAR UN LOTE")
        print("----------------------------------------------------------")
        tif = preguntar_archivo("Arrastre aqui el ORTOMOSAICO (.tif) y presione Enter:", (".tif", ".tiff"))
        pts = preguntar_archivo("Arrastre aqui la capa de PUNTOS de plantas (.shp o .gpkg) y presione Enter:",
                                (".shp", ".gpkg", ".geojson"))
        area = preguntar_archivo("Arrastre aqui el POLIGONO de la zona donde los puntos estan completos "
                                 "(.shp o .gpkg) y presione Enter:", (".shp", ".gpkg", ".geojson"))
        print("\nPreparando los datos de este lote (puede tardar unos minutos)...")
        try:
            st = preparar_dataset(str(tif), str(pts), str(area), str(DATOS), refinar=True,
                                  solape=64, log=lambda m: None)
        except Exception as e:  # mensaje entendible para el usuario
            print(f"\nNO SE PUDO USAR ESTE LOTE: {e}")
            print("Revise que las tres capas sean del mismo lote y esten georreferenciadas.")
        else:
            if st["tiles"] == 0:
                print("\nNO SE OBTUVO NINGUN BLOQUE: el poligono es muy chico o no se superpone "
                      "con el ortomosaico. Debe medir al menos 6 x 6 metros.")
            else:
                print(f"\nLote agregado: {st['tiles']} bloques con {st['plantas']} plantas.")
                if st["descartadas_refinar"]:
                    print(f"   ({st['descartadas_refinar']} puntos descartados por no tener planta verde cerca)")
        if not si_no("¿Quiere agregar OTRO lote?"):
            return


def entrenar(salida: Path, reanudar: Path | None) -> bool:
    ENTRENOS.mkdir(parents=True, exist_ok=True)
    EN_CURSO.write_text(str(salida), encoding="utf-8")
    log_path = salida.parent / f"{salida.name}_registro.txt"
    for lote, acum in ((2, 8), (1, 16)):
        cmd = [sys.executable, str(RAIZ / "scripts" / "entrenar.py"), "--datos", str(DATOS),
               "--salida", str(salida), "--lote", str(lote), "--acum", str(acum)]
        if reanudar:
            cmd += ["--reanudar", str(reanudar)]
        sin_memoria = False
        with open(log_path, "a", encoding="utf-8") as log:
            env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8:replace")
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                    text=True, encoding="utf-8", errors="replace", bufsize=1)
            for linea in proc.stdout:
                sys.stdout.write(linea)
                log.write(linea)
                if "out of memory" in linea.lower():
                    sin_memoria = True
            proc.wait()
        if proc.returncode == 0:
            return True
        if sin_memoria and lote > 1:
            print("\nLa placa de video se quedo sin memoria. Se reintenta con una configuracion mas liviana...\n")
            reanudar = None
            continue
        print(f"\nEl entrenamiento termino con un error. El detalle quedo en: {log_path}")
        return False
    return False


def instalar_modelo(salida: Path) -> Path | None:
    mejor = salida / "checkpoint_best_total.pth"
    if not mejor.exists():
        print(f"No se encontro el modelo entrenado en {salida}")
        return None
    MODELOS.mkdir(exist_ok=True)
    anteriores = MODELOS / "anteriores"
    for viejo in list(MODELOS.glob("*.pth")) + list(MODELOS.glob("*.onnx")):
        anteriores.mkdir(exist_ok=True)
        viejo.replace(anteriores / viejo.name)
    destino = MODELOS / f"girasol_{salida.name.replace('girasol_', '')}.pth"
    shutil.copy2(mejor, destino)
    return destino


def main():
    print("==========================================================")
    print("   VISTA ZENIT - ENTRENAR UN MODELO NUEVO")
    print("==========================================================\n")

    # Entrenamiento interrumpido
    if EN_CURSO.exists():
        previo = Path(EN_CURSO.read_text(encoding="utf-8").strip())
        ckpt = previo / "last.ckpt"
        if ckpt.exists() and si_no("Hay un entrenamiento que quedo sin terminar. ¿Quiere CONTINUARLO?"):
            if entrenar(previo, ckpt):
                terminar(previo)
            return
        EN_CURSO.unlink(missing_ok=True)

    r = mostrar_dataset()
    if not r["lotes"] or si_no("¿Quiere agregar lotes nuevos a los datos de entrenamiento?"):
        agregar_lotes()
        print()
        r = mostrar_dataset()

    if r["train"][0] < MIN_TILES:
        print(f"\nHay muy pocos datos para entrenar ({r['train'][0]} bloques; minimo {MIN_TILES}).")
        print("Agregue mas lotes o polígonos mas grandes y vuelva a ejecutar 4_ENTRENAR.bat.")
        return
    if r["valid"][0] == 0:
        print("\nNo hay bloques de validacion. Agregue un poligono mas grande.")
        return

    plantas = r["train"][1] + r["valid"][1] + r["test"][1]
    if plantas < PLANTAS_RECOMENDADAS:
        print(f"\nATENCION: hay {plantas} plantas marcadas. Se recomiendan al menos {PLANTAS_RECOMENDADAS}.")
        print("Con pocas plantas el modelo puede entrenarse, pero va a acertar menos.")
        print("Conviene agregar mas lotes o poligonos mas grandes.")
        if not si_no("¿Quiere entrenar igual con estos datos?"):
            return

    print("\nEl entrenamiento puede tardar VARIAS HORAS. La computadora tiene que quedar")
    print("encendida y sin suspenderse. Si se corta, vuelva a abrir 4_ENTRENAR.bat y continua.")
    if not si_no("¿Empezar el entrenamiento ahora?"):
        return
    salida = ENTRENOS / f"girasol_{datetime.now():%Y%m%d_%H%M}"
    if entrenar(salida, None):
        terminar(salida)


def terminar(salida: Path):
    destino = instalar_modelo(salida)
    EN_CURSO.unlink(missing_ok=True)
    if destino:
        print("\n==========================================================")
        print("   ENTRENAMIENTO TERMINADO")
        print(f"   Modelo nuevo: {destino}")
        print("   3_DETECTAR.bat ya lo usa automaticamente.")
        print("==========================================================")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelado.")
