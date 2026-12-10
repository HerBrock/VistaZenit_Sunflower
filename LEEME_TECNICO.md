# Vista Zenit – Fase 1: guía técnica

Para el uso por doble clic (instalar, verificar, detectar) ver [README.md](README.md).
Esta guía es para entrenar modelos y usar la línea de comandos.

Detección de plantas de girasol emergente en ortomosaicos GeoTIFF, un punto por planta.
Modelo: **RF-DETR Small** (Roboflow, licencia Apache 2.0, uso comercial libre). No usa Ultralytics.

```
vz/                 código (lectura por bloques, modelo, deduplicación, exportación, evaluación)
scripts/
  preparar_dataset.py   GeoTIFF + puntos  ->  dataset COCO (train/valid/test)
  entrenar.py           fine-tuning de RF-DETR Small en GPU
  exportar_onnx.py      checkpoint .pth  ->  modelo .onnx
  detectar.py           ortomosaico  ->  plantas.gpkg / .shp / .csv + resumen.json
  evaluar.py            detecciones vs conteo manual: precisión, recall, error de ubicación
tests/prueba_sintetica.py   prueba de punta a punta con un raster inventado
```

## 1. Instalación en Windows 11 (una sola vez)

1. Instalar **Python 3.12** de python.org (marcar *Add python.exe to PATH*).
2. Actualizar el driver NVIDIA (versión 560 o superior).
3. Abrir *PowerShell* en esta carpeta y ejecutar:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

La última línea debe mostrar `True NVIDIA GeForce GTX 1660 Ti`. Si PowerShell bloquea el
`Activate.ps1`, ejecutar antes `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Para verificar que todo funciona sin GPU ni modelo:

```powershell
python tests\prueba_sintetica.py prueba_tmp
```

Debe terminar con `OK`.

## 2. Probar el flujo hoy, sin modelo entrenado

`--modelo exg` usa un detector sin IA (índice de verdor + manchas). No separa plantas que se
tocan, pero sirve para ver el GeoPackage en QGIS y medir tiempos con un ortomosaico real:

```powershell
python scripts\detectar.py --raster D:\vuelos\lote1.tif --modelo exg --salida resultados\lote1_exg
```

## 3. Preparar datos de entrenamiento con tu método actual

Necesitás tres cosas en QGIS, en el mismo lote:

| Capa | Qué es |
|---|---|
| `puntos_grilla.shp` | los puntos que hoy sacás de polígonos de vegetación ∩ grilla de siembra |
| `zona_etiquetada.shp` | un polígono donde esos puntos están completos (como el rectángulo rojo de tu captura) |
| `conteo_manual.shp` | **aparte**: 3 a 5 parcelas chicas (p.ej. 10 × 10 m) donde marcás a mano cada planta, para evaluar |

El conteo manual no se usa para entrenar. Si evaluamos contra los puntos de la grilla solo
medimos cuánto se parece el modelo a la grilla, no cuánto acierta.

```powershell
python scripts\preparar_dataset.py --raster lote1.tif --puntos puntos_grilla.shp `
    --area zona_etiquetada.shp --salida datos\girasol --refinar
```

- `--refinar` mueve cada punto de la grilla al centro del verde real más cercano (hasta 8 cm)
  y descarta los puntos sin vegetación alrededor. Corrige el desfase grilla/hilera.
- Cada planta se convierte en una caja de 20 cm (`--caja 0.20`). Con GSD 3 cm son unos 7 px.
- Bloques de 192 px (5,8 m), unos 150–200 plantas por bloque. RF-DETR entrega como máximo
  300 objetos por imagen, así que no conviene agrandar mucho el bloque.
- Repetir el comando con otros lotes y la misma `--salida` para acumular datos.
- El reparto train/valid/test es por zonas (no al azar), para no validar con bloques vecinos.

## 4. Entrenar (en tu equipo, con la GTX 1660 Ti)

Forma simple: `4_ENTRENAR.bat` (usa `scripts/asistente_entrenamiento.py`), que arma el dataset
en `datos/entrenamiento/`, entrena en `modelos_entrenamiento/` y copia el mejor checkpoint a
`modelos/`. Los pesos base de RF-DETR se guardan en `pesos_base/` (variable `RF_HOME`) y los
descarga `1_INSTALAR.bat`.

Forma manual:

```powershell
python scripts\entrenar.py --datos datos\girasol --salida modelos\girasol_v1 --epocas 50
```

- La primera vez descarga los pesos pre-entrenados de RF-DETR (necesita internet).
- Lote 2 × acumulación 8. Si aparece *CUDA out of memory*: `--lote 1 --acum 16`.
- Si se corta: `--reanudar modelos\girasol_v1\last.ckpt`.
- El mejor modelo queda en `modelos\girasol_v1\checkpoint_best_total.pth`.
- Para ver las curvas: `tensorboard --logdir modelos\girasol_v1`.
- El tiempo depende de cuántos bloques salgan; con ~1.000 bloques calculo varias horas
  (estimación, no lo medí en una 1660 Ti).

## 5. Detectar en un ortomosaico completo

```powershell
python scripts\detectar.py --raster lote1.tif `
    --modelo modelos\girasol_v1\checkpoint_best_total.pth `
    --salida resultados\lote1 --superficie sup_efectiva.shp
```

- Lee el raster por ventanas: funciona con archivos de más de 13 GB sin cargarlos en RAM.
- Solape de 48 px entre bloques; cada detección pertenece a un solo bloque y luego se fusionan
  puntos a menos de 6 cm (`--dist-min`), así no hay duplicados en los bordes.
- Si se interrumpe, volver a correr el mismo comando: retoma donde quedó (`--nuevo` para empezar de cero).
- `--umbral 0.30` es bajo a propósito (priorizar no omitir plantas). Los puntos con CONF < 0,5
  salen con `REVISAR = 1`.
- `--area` limita el procesamiento a un polígono; `--crs-salida EPSG:xxxx` reproyecta la salida.
- Multiespectral: `--bandas 3,2,1` (o el orden R,G,B que corresponda).

Salidas en la carpeta: `plantas.gpkg`, `plantas.shp` (+ .shx .dbf .prj .cpg), `plantas.csv`
(ID, CONF, REVISAR, X, Y) y `resumen.json` (total, densidad pl/ha, superficie, parámetros).

Opcional, para inferir más rápido: `python scripts\exportar_onnx.py --checkpoint ...pth --salida modelos\onnx_v1`
y pasar el `.onnx` a `--modelo`. Para ONNX en GPU hace falta `pip install onnxruntime-gpu`.

## 6. Evaluar

```powershell
python scripts\evaluar.py --pred resultados\lote1\plantas.gpkg --ref conteo_manual.shp `
    --area parcelas_control.shp --radio 0.10 --csv resultados\lote1\evaluacion.csv
```

Muestra, para umbrales de 0,10 a 0,90: TP, FP, FN, precisión, recall, F1, error de conteo,
error de ubicación (cm) y `recall_plantas_cercanas` (recall sobre plantas con una vecina a
menos de 15 cm, mide la individualización). Elegí el umbral más alto que mantenga el recall
que necesitás.

Sirve también para medir tu método actual como línea base:
`--pred puntos_grilla.shp --ref conteo_manual.shp` (sin campo CONF, da una sola fila).

## Pendiente para las próximas etapas

- Pre-entrenamiento con UAVmulticrop (INRAE, CC BY 4.0): el conversor depende del formato de
  sus anotaciones y hay que reescalar sus imágenes a 3 cm/px; lo agrego cuando lo descargues.
- Marcar sectores con plantas no separables, interfaz, visor/edición, informe PDF (Fase 2+).
