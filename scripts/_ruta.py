import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# La consola de Windows usa por defecto la codificacion cp1252, que no tiene los caracteres
# de las tablas que imprime RF-DETR (lineas, flechas, etc.) y hace fallar el programa.
# Se fuerza UTF-8 y, si algun caracter igual no se puede mostrar, se reemplaza en vez de fallar.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
