# Vista Zenit – Detección de plantas de girasol

Este programa busca las plantas de girasol recién emergidas en un ortomosaico de dron
(archivo `.tif`) y marca un punto sobre cada una. Al final entrega la cantidad de plantas y,
si le indicás la superficie del lote, la densidad en plantas por hectárea.

> **Versión de prueba (Fase 1).** Todavía no tiene ventanas ni botones propios: se usa con
> tres archivos a los que se les hace doble clic. Para ver los resultados sobre el mapa se usa QGIS.

---

## Lo que necesitás

| | Requisito |
|---|---|
| Sistema | Windows 10 u 11 de 64 bits |
| Memoria | 16 GB de RAM (mínimo 8 GB) |
| Placa de video | NVIDIA, recomendada (por ejemplo una GTX 1660 Ti). Sin ella también funciona, pero mucho más lento |
| Espacio en disco | 10 GB libres para el programa, más el espacio de los ortomosaicos y los resultados |
| Internet | Solo para la instalación (descarga unos 4 GB) |
| QGIS | Para ver los resultados en el mapa. Es gratuito: <https://qgis.org/download/> |

---

## Instalación (una sola vez)

### Paso 1 – Descargar el programa

1. Hacé clic en este enlace y el programa se descarga solo:
   **<https://github.com/HerBrock/VistaZenit_Sunflower/archive/refs/heads/develop.zip>**
2. Andá a la carpeta **Descargas** y buscá el archivo `VistaZenit_Sunflower-develop.zip`.
3. Hacé clic derecho sobre el archivo, elegí **Extraer todo…** y después **Extraer**.
4. Se crea una carpeta `VistaZenit_Sunflower-develop` y, adentro, otra con el mismo nombre.
   Copiá esa carpeta interior a `C:\` y cambiale el nombre a **`VistaZenit`**.
   Te tiene que quedar así:

   ```
   C:\VistaZenit\
       1_INSTALAR.bat
       2_VERIFICAR.bat
       3_DETECTAR.bat
       README.md
       modelos\
       scripts\
       ...
   ```

   Conviene usar `C:\VistaZenit` y no el Escritorio, Documentos ni OneDrive: así se evitan
   problemas con rutas largas o con la sincronización.

### Paso 2 – Actualizar el driver de la placa de video (solo si tenés NVIDIA)

1. Entrá en <https://www.nvidia.com/es-la/drivers/>.
2. Elegí tu placa (por ejemplo *GeForce → GeForce 16 Series (Notebooks) → GTX 1660 Ti*) y Windows.
3. Descargá el driver, ejecutalo y aceptá las opciones que vienen marcadas.
4. Reiniciá la computadora.

Si no sabés qué placa tenés: clic derecho en el botón Inicio → **Administrador de dispositivos**
→ **Adaptadores de pantalla**.

### Paso 3 – Instalar

1. Abrí la carpeta `C:\VistaZenit`.
2. Hacé doble clic en **`1_INSTALAR.bat`**.
3. Si aparece un cartel azul que dice **"Windows protegió su PC"**, hacé clic en
   **Más información** y después en **Ejecutar de todas formas**. Aparece porque el archivo
   se descargó de internet.
4. Se abre una ventana negra que va mostrando el avance. Si no tenés Python, lo instala solo.
   **No la cierres** hasta que diga `INSTALACION TERMINADA` (tarda entre 15 y 40 minutos).
5. Al final muestra la placa de video que detectó. Si dice `NO DETECTADA` y tenés una NVIDIA,
   revisá el Paso 2.

**Si la ventana dice que no pudo instalar Python**, instalalo a mano:

1. Entrá en <https://www.python.org/downloads/release/python-3128/>, bajá hasta el final y
   descargá **Windows installer (64-bit)**.
2. Ejecutalo y, **antes de hacer clic en Install Now**, marcá la casilla de abajo que dice
   **"Add python.exe to PATH"**.
3. Cuando termine, volvé a hacer doble clic en `1_INSTALAR.bat`.

### Paso 4 – Verificar que todo funciona

Hacé doble clic en **`2_VERIFICAR.bat`**. Crea un ortomosaico de prueba, lo procesa y, si
está todo bien, muestra `TODO FUNCIONA CORRECTAMENTE`.

### Paso 5 – Colocar el modelo

El "modelo" es el archivo con la inteligencia artificial ya entrenada (termina en `.onnx` o
`.pth`). Te lo manda el equipo de Vista Zenit aparte, no viene en la descarga.

Copialo dentro de la carpeta `C:\VistaZenit\modelos\`. Dejá **un solo** modelo en esa carpeta.

Si todavía no tenés modelo, el programa funciona igual con un detector básico que sirve para
probar, pero no separa plantas que se tocan.

---

## Uso: detectar plantas en un ortomosaico

1. Hacé doble clic en **`3_DETECTAR.bat`**.
2. La ventana pide el ortomosaico: **arrastrá el archivo `.tif` desde el Explorador de
   archivos hasta la ventana negra** (se escribe la ruta sola) y presioná **Enter**.
3. Después pregunta por el polígono de superficie efectiva (`.shp` o `.gpkg`), que es el área
   cultivada sin caminos, cabeceras ni bajos. Si lo tenés, arrastralo y presioná Enter. Si no,
   presioná Enter directamente.
4. Esperá. Cada 10 segundos muestra cuántos bloques lleva y cuánto falta.
   Un ortomosaico grande puede tardar varias horas.
5. Al terminar se abre sola la carpeta con los resultados.

**Si se corta** (por un apagón o porque cerraste la ventana), volvé a abrir `3_DETECTAR.bat`
con el mismo archivo: sigue desde donde quedó.

### Resultados

Quedan en `C:\VistaZenit\resultados\<nombre del ortomosaico>\`:

| Archivo | Qué es |
|---|---|
| `plantas.gpkg` | Capa de puntos, un punto por planta. **Este es el que conviene abrir en QGIS** |
| `plantas.shp` (con `.shx`, `.dbf`, `.prj`, `.cpg`) | La misma capa en formato Shapefile. Hay que copiar los 5 archivos juntos |
| `plantas.csv` | Planilla con las coordenadas de cada planta. Se abre con Excel |
| `resumen.json` | Totales: cantidad de plantas, superficie, densidad (pl/ha) y parámetros usados. Se abre con el Bloc de notas |

Columnas de la capa:

- **ID**: número de la planta.
- **CONF**: seguridad del modelo, de 0 a 1. Cuanto más alto, más seguro.
- **REVISAR**: 1 si la seguridad es baja (menor a 0,5) y conviene mirar ese punto.

**Para verlos en QGIS:** abrí QGIS, arrastrá el ortomosaico `.tif` y después `plantas.gpkg`
a la ventana. Los puntos aparecen sobre la imagen. Para resaltar los dudosos: clic derecho en
la capa → **Propiedades** → **Simbología** → **Categorizado** → columna `REVISAR` →
**Clasificar**.

---

## Cuando llegue una versión nueva

1. Descargá y extraé el ZIP igual que en el Paso 1.
2. Copiá todo el contenido de la carpeta nueva dentro de `C:\VistaZenit`. Cuando Windows
   pregunte, elegí **Reemplazar los archivos en el destino**. Tus modelos y resultados no se borran.
3. Hacé doble clic en `1_INSTALAR.bat` (es rápido: solo agrega lo que falte) y después en
   `2_VERIFICAR.bat`.

---

## Problemas frecuentes

| Problema | Qué hacer |
|---|---|
| Doble clic en un `.bat` y la ventana se cierra enseguida | Revisá que la carpeta esté en `C:\VistaZenit` y que hayas extraído el ZIP (no se puede ejecutar desde adentro del ZIP) |
| "Windows protegió su PC" | **Más información** → **Ejecutar de todas formas** |
| `Primero haga doble clic en 1_INSTALAR.bat` | La instalación no terminó: volvé al Paso 3 |
| Mensaje con `CUDA out of memory` | Cerrá otros programas que usen la placa de video (juegos, editores de video) y volvé a intentar |
| La detección va muy lenta | Revisá el mensaje final de `1_INSTALAR.bat`: si dice `NO DETECTADA`, actualizá el driver (Paso 2) y volvé a ejecutar `1_INSTALAR.bat` |
| `El ortomosaico no tiene CRS` | El `.tif` no está georreferenciado: exportalo de nuevo desde el software de fotogrametría como GeoTIFF |
| Cualquier otro error | Sacá una captura de la ventana negra (tecla **Windows + Shift + S**) y enviala al equipo de Vista Zenit |

---

Información técnica (entrenamiento, parámetros, línea de comandos): ver
[LEEME_TECNICO.md](LEEME_TECNICO.md).
