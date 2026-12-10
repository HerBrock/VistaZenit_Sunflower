"""Vista Zenit - Fase 1: deteccion de plantas de girasol emergente en ortomosaicos."""
import os
from pathlib import Path

__version__ = "0.2.0"

RAIZ = Path(__file__).resolve().parents[1]
# Los pesos base de RF-DETR se guardan dentro de la carpeta de la aplicacion
# (pesos_base/), asi se descargan una sola vez y se encuentran siempre en el mismo lugar.
os.environ.setdefault("RF_HOME", str(RAIZ / "pesos_base"))
