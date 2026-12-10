# Sesión 5 - Temporal Transforms

## Objetivo

Estudiar la predicción temporal (compensación de movimiento, GOP, tipos de
frame, RDO) y medir la redundancia temporal en una secuencia real.

## Teoría cubierta

- Correlación temporal entre frames consecutivos.
- Motion Compensation (MC): predecir el frame actual a partir de un frame de
  referencia ya disponible en el decodificador.
- Motion Estimation (ME): estimar el campo de movimiento; normalmente solo en
  el codificador, que transmite los vectores.
- GOP (Group Of Pictures): primer frame I y siguientes P; los I cortan la
  propagación de errores y permiten acceso aleatorio.
- Bloques I / P / B / skip y selección por RDO.
- Predicción en bucle cerrado: el codificador debe usar las mismas referencias
  reconstruidas que el decodificador para evitar el drift.
- Residuo con signo y su cuantización.

## Estado de los recursos del curso

La página de la sesión 5 enlaza a `IPP_DCT.ipynb` y `MCTF.ipynb` y pide
modificarlos. En el repositorio actual:

- `IPP_DCT.py` fue **retirado** en el commit `8b248c1`
  ("Retirar IPP_DCT.py del repositorio y añadir add_noise.py") porque no seguía
  la interfaz del proyecto y tenía fallos conocidos.
- `MCTF.ipynb` **no existe** en el repositorio.
- El trabajo pendiente de vídeo está descrito ahora en `TODO.md`:
  una propuesta completa de `IPP.py` (codec de vídeo con MC y RDO).

Por tanto, el To-Do original de la página no es ejecutable tal cual sobre el
`main` actual; el informe recoge la línea base medible y el estado real.

## Línea base: III (sin predicción temporal)

Secuencia: primeros 32 frames de
`mobile_352x288x30x420x300.mp4` (352x288, RGB), extraídos con PyAV.
Pipeline por defecto (2D-DCT, YCoCg, deadzone, QSS 32, TIFF).

| Códec | Frames | bits/píxel | RMSE | J = R + D |
|---|---|---|---|---|
| III | 32 | 2.4992 | 14.4515 | 16.9508 |

Este resultado coincide con el que cita `TODO.md` (2.50 bpp y RMSE 14.45):
III codifica cada frame como una imagen independiente y no explota la
correlación temporal.

## Medida de la redundancia temporal

Sobre los mismos 32 frames (gris), entre pares consecutivos:

| Magnitud | Valor |
|---|---|
| H(frame) | 7.638 bits/píxel |
| H(residuo) | 6.119 bits/píxel |
| H(residuo cuantizado, QSS 32) | 1.517 bits/píxel |
| MAD del residuo | 15.51 niveles de gris |
| Reducción de entropía (residuo sin cuantizar) | 19.9 % |

Interpretación: restar el frame anterior ya reduce la entropía ~20 %, pero el
residuo sigue teniendo alta entropía porque contiene el ruido y los detalles
de alta frecuencia. Al cuantizarlo, la entropía cae a ~1.5 bits/píxel, que es
donde está la ganancia real de un codec híbrido.

## Experimento: diferencia de frames + PNG

Se guardó `frame_0` y los residuos `frame_t - frame_{t-1}` con offset 128 y se
comparó el tamaño PNG total:

| Codificación | Bytes |
|---|---|
| 32 frames PNG | 6 761 390 |
| frame 0 + 31 residuos PNG | 6 732 081 |
| Reducción | 0.4 % |
| Residuos recortados (fuera de [-128,127]) | 0.682 % |

Conclusión: la diferencia temporal "ingenua" sin cuantización apenas comprime
mejor con PNG, porque PNG ya explota la redundancia espacial y el residuo es
ruidoso. La predicción temporal solo compensa cuando el residuo se cuantiza
(compresión con pérdida), como en un codec híbrido.

## To-Do de la sesión y estado

Los 5 puntos de la página se refieren a `IPP_DCT`/`MCTF`:

1. Elegir el tipo de bloque (I/P/B) con los bits reales tras cuantizar
   (no con la varianza). Requiere codificar bloques de forma independiente
   (aritmético recomendado).
2. ME subpíxel.
3. Procesar a nivel de frame (no cargar todo el vídeo en memoria).
4. En MCTF, usar en el codificador las mismas referencias que el decodificador.
5. Codec "IBP..." con más de una referencia.

Estado: no aplicables directamente porque el código al que se refieren ya no
está en el repositorio. El camino actual es el de `TODO.md` (`IPP.py`), que
incluye GOP, ME/MC por bloques, bucle cerrado, residuo con signo, RDO y
señalización de MVs/modos. La validación exigida es:

- `IPP.py -G 1` debe coincidir con `III.py`.
- Una secuencia estática debe dar P-frames casi a tasa cero.
- Las curvas RD de IPP deben superar a las de III.

## Comandos usados

```bash
# Extraer frames del vídeo con PyAV
python - <<'PY'
import av
from PIL import Image
c = av.open(r"C:/tmp/mobile.mp4")
for i, frame in enumerate(c.decode(video=0)):
    if i >= 32: break
    Image.fromarray(frame.to_ndarray(format="rgb24")).save(rf"C:/tmp/original_{i:04d}.png")
PY

cd /c/Users/aavil/Repositorios/VCF/src
python III.py encode -N 32
python III.py decode -N 32
```
