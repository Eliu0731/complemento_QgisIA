# qgis_claude_agent v0.6.8 — Georreferenciar mapas escaneados y fotos aéreas

Fecha: 2026-12-09. Parche: `aplicar_parche_georef.py` (0.6.7 -> 0.6.8). Copia de seguridad en `_backup_v0.6.7_pre_georef`.

Petición: que el complemento georreferencie **mapas escaneados o fotos aéreas** usando puntos de control cuyas coordenadas da el usuario.

## Qué se añadió
- Herramienta `georreferenciar` (local, no usa la red; funciona con las herramientas de red desactivadas; bloqueada en modo solo lectura).
- Módulo `georef.py` (cálculo puro con numpy + GDAL inyectado) y su manejador en `webtools.py`.
- Una línea de reglas en el prompt del agente: pedir las coordenadas al usuario (nunca inventarlas ni deducirlas de la imagen), hacer `check` antes de `apply` y enseñar el error.

## Cómo funciona
1. **Puntos de control**: `[{nombre, px, py, x, y}]` o `[{px, py, lon, lat}]`. `px`/`py` son píxeles desde la esquina **superior izquierda** (y hacia abajo). Las coordenadas aceptan decimales (`18.2083`, `18,2083`), grados-minutos-segundos (`18°12'30"N`, `70d12m30sW`) y hemisferios N/S/E/W/O. El `crs` de los puntos es obligatorio con x/y (no se adivina); con lon/lat es EPSG:4326.
2. **Ajuste** (siempre en metros: si los puntos son lat/lon o el CRS no es métrico se pasan a la zona UTM que corresponda): `helmert` (similitud), `afin`, `poly2`, `poly3`, `tps` (spline) o `auto`, que compara los métodos por validación cruzada y prefiere el más simple salvo que otro mejore el error un 25 % o más.
3. **`action='check'`** (por defecto, no escribe nada): error por punto, RMSE en metros y en píxeles, validación cruzada «dejar uno fuera», tamaño de píxel, giro y cizalla, calidad (excelente < 1 px, buena 1-3, aceptable 3-10, mala > 10) y avisos.
4. **`action='apply'`**: escribe un GeoTIFF nuevo en la carpeta de datos del plugin (o en `output`, con permiso del usuario y sin sobrescribir) y lo carga en el grupo «Claude». Si el ajuste es malo (> 10 px de error de validación) no escribe salvo `forzar=true`.
   - Escaneo norte-arriba sin giro y mismo CRS: solo se añade la georreferencia (`gdal.Translate`), **sin remuestrear**.
   - Resto de casos: `gdal.Warp` a una rejilla norte-arriba con canal alfa (el fondo queda transparente). La similitud se pasa a GDAL con las cuatro esquinas ya ajustadas, porque GDAL no tiene ese modelo.
   - Imágenes de paleta: remuestreo `near`. Límite de 400 megapíxeles.
   - `omitir=['P3']` repite el ajuste sin un punto sospechoso; `target_crs` cambia el CRS de salida.

## Avisos automáticos
Con el mínimo de puntos (el ajuste sale exacto y no se puede comprobar), pocos puntos, spline (error 0 por construcción), coordenadas o ejes intercambiados (orientación invertida), píxel muy distinto en X e Y, puntos que cubren menos del 25 % de la imagen, y puntos sospechosos (validación cruzada > 3 veces la mediana y > 2 píxeles).

## Verificación
- `tests/test_georef.py`: coordenadas, validación de puntos, ajuste con datos sintéticos (exacto sin ruido, ruido, punto mal puesto de 60 m, deformación cuadrática, anisotropía, degenerados), `plan` con CRS simulado, operaciones de GDAL simuladas y la herramienta completa por `ToolBox`.
- **GDAL real** (QGIS 3.44 del usuario, imagen sintética con marcadores de color y georreferencia conocida): similitud con giro de 10°, afín norte-arriba sin remuestreo, salida en EPSG:4326, poly2 y spline con deformación, entrada lat/lon → UTM 19N, paleta y apertura de la salida en QGIS. En todos los casos cada marcador cae en el píxel esperado.

## Límites conocidos
- Los puntos los da el usuario: la herramienta **no** detecta rasgos en la imagen ni coloca puntos sola, y no tiene una interfaz para pincharlos (los píxeles se leen con cualquier visor de imágenes que muestre la posición del cursor).
- No se ha probado a través del chat con un modelo real; sí el ajuste y la escritura con GDAL.
- No corrige distorsión de lente ni relieve (ortorrectificación): una foto aérea oblicua o sobre terreno montañoso necesita más puntos y un método flexible, y aun así no será una ortofoto.
- El RMSE de la similitud/afín con el número mínimo de puntos no es una medida de precisión (sale ~0); mira la validación cruzada.
