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

## Implementación propia: `IPP.py` (parcial)

Se implementó una primera versión de `IPP.py` (commits `5c51f8a` y `c37be72`):

- Estructura GOP con `-G`, bloques `-M` y rango de búsqueda `-S`.
- I-frames codificados como en III (mismo pipeline 2D).
- P-frames: ME/MC por bloques sobre la luma, búsqueda completa y MVs con
  precisión configurable (`--mv_precision 1|2`; por defecto media precisión).
- Predicción en bucle cerrado: el encoder reconstruye con el mismo residuo que
  usará el decoder.
- Residuo con signo codificado con el pipeline 2D (offset 128).
- MVs comprimidos con zlib en `<encoded>_NNNN_mv.z`, contabilizados en la tasa.
- Modo skip opcional (`--skip_threshold`): si el error medio de predicción de
  un bloque no supera el umbral, no se codifica su residuo y el mapa de modos
  se guarda en `<encoded>_NNNN_modes.z` (solo si hay algún bloque skip).
- RDO de QSS por frame (`--rdo_qss`): se prueban varios QSS alrededor del
  adaptativo, se codifica cada candidato de verdad, se miden sus bits y su
  RMSE, y se elige el de menor `J = R + D`.
- Codificación por bloques (`--block_rdo`): para cada bloque de un P-frame se
  calculan candidatos I, P y skip con DCT + cuantización + zlib, y se elige el
  de menor `J` usando los **bits reales** del bloque. Se guardan modos, MVs,
  QSS y un único stream zlib por frame con los coeficientes (`int8` cuando
  caben).
- Estructura IBP (`--ibp`): cada GOP tiene un I, un P al final y B en medio.
  Las B se predicen de forma bidireccional (I y P) con dos campos de MVs y
  predicción media; se decodifican en orden I, P, B y se muestran en orden
  natural.
- MCTF (`--mctf`): Haar lifting con compensación de movimiento por pares.
  Primero se codifica el high-pass `H = B - MC(A)`; el low-pass se actualiza
  con el **H ya cuantizado** (`L = A + MC(H_rec)/2`) y la inversa usa `L_rec` y
  `H_rec`, de modo que encoder y decoder usan las mismas referencias
  (drift-free).
- `-G 1` reproduce `III.py` exactamente (251 837 bytes, mismo Rate/RMSE).

Resultados con 8 frames de `mobile` (352x288, QSS base 32):

| Configuración | bpp | RMSE | J |
|---|---|---|---|
| III | 2.4851 | 14.4220 | 16.9071 |
| IPP MV=0 | 1.9515 | 14.6694 | 16.6210 |
| IPP M=16, S=8, QSS fijo, MV entero | 1.5036 | 14.1144 | 15.6180 |
| IPP M=8, S=8, QSS fijo, MV entero | 1.4847 | 13.9358 | 15.4205 |
| IPP M=16, S=8, QSS adaptativo, MV entero | 1.3929 | 14.6739 | 16.0668 |
| IPP M=16, S=8, QSS adaptativo, MV 1/2 píxel | 1.1340 | 14.8762 | 16.0102 |
| IPP + skip 0 (solo exactos) | 1.1340 | 14.8762 | 16.0102 |
| IPP + skip 4 | 1.1357 | 14.8766 | 16.0123 |
| IPP + skip 8 | 1.1214 | 15.0645 | 16.1859 |
| IPP + RDO QSS (`--rdo_qss`) | 1.5579 | 12.5016 | 14.0595 |
| IPP + block RDO (`--block_rdo`) | 3.4070 | 8.9869 | 12.3939 |
| IPP + block RDO + RDO QSS | 5.3470 | 6.4782 | 11.8252 |
| IPP IBP `-G 4` | 1.3009 | 14.9904 | 16.2913 |
| IPP IP `-G 4` | 1.3396 | 14.6842 | 16.0238 |
| IPP IBP `-G 5` | 1.2870 | 15.1650 | 16.4520 |
| IPP IP `-G 5` | 1.3264 | 14.7619 | 16.0883 |
| IPP MCTF | 1.6298 | 15.7307 | 17.3605 |

Curvas RD (IPP con `-G 8 -M 16 -S 8`, QSS adaptativo y MV a 1/2 píxel):

| QSS | III bpp / RMSE | IPP bpp / RMSE |
|---|---|---|
| 32 | 2.4851 / 14.4220 | 1.1340 / 14.8762 |
| 48 | 1.7323 / 35.6937 | 0.6456 / 19.8157 |
| 64 | 1.2848 / 48.4872 | 0.4163 / 24.0614 |

IPP domina a III en los tres puntos válidos: menos tasa y menos distorsión.

Validaciones:

- `-G 1` == III: mismos bytes y mismo Rate/RMSE.
- Bucle cerrado: encoder recon == decoder (maxdiff 0) en los 8 frames.
- Secuencia estática (8 copias del mismo frame): 0.3770 bpp totales y
  RMSE 14.17; los P-frames salen casi a tasa cero.

Notas:

- La predicción de MVs por mediana + zlib empeoró el side info
  (1704 -> 1909 bytes con M=16), así que se descartó.
- QSS 16 produce índices fuera de `uint8` en la 2D-DCT actual y corrompe la
  imagen; para las curvas RD válidas se usaron QSS >= 32.
- Mejorar la predicción con ME subpíxel (`--mv_precision 2`) reduce la tasa un
  18.6 % (1.3929 -> 1.1340 bpp) a cambio de +0.20 de RMSE, con bucle cerrado
  verificado.
- El modo skip no mejora J en `mobile`: un umbral que ahorra bits (8) sube el
  RMSE más de lo que baja la tasa. Su utilidad está en contenido casi estático
  (bloques sin error de predicción), donde evita codificar residuo nulo.
- El RDO de QSS baja `J` de 16.01 a 14.06, pero a costa de subir la tasa a
  1.56 bpp y usar QSS más finos (26-28): optimiza `J = R + D` con lambda = 1,
  no la tasa. Para un objetivo de tasa habría que fijar `-q` o ajustar lambda.
- El block-RDO obtiene el mejor `J` (12.39), pero a tasa alta (3.41 bpp): elige
  ~360-380 bloques P y 14-34 I por frame. Usa zlib por bloque/frame; sustituirlo
  por codificación aritmética debería bajar la tasa. Combinado con búsqueda de
  QSS (`--block_rdo --rdo_qss`) baja `J` a 11.83 (5.35 bpp, RMSE 6.48), usando
  QSS más finos.
- El esquema MCTF está implementado y mantiene el bucle cerrado; en `mobile`
  da 1.6298/15.7307, peor que el IP simple, porque el lifting introduce
  blur/movimiento en el low-pass y las MVs bidireccionales cuestan bits. Aun
  así, sirve para demostrar el punto 4: el encoder usa el `H` cuantizado para
  actualizar el low-pass, las mismas referencias que el decoder.
- El bloque To-Do de la sesión 5 queda cubierto: GOP/ME/MC, subpíxel,
  frame-level, bucle cerrado, modos I/P/B con bits reales (block RDO), skip,
  RDO de QSS, IBP y MCTF.
  La tarea 4 de perceptual (QSS según la entropía local del movimiento) ya está
  implementada sobre este `IPP.py` (ver informe de la sesión 7).

## To-Do de la sesión y estado

Los 5 puntos de la página se refieren a `IPP_DCT`/`MCTF`:

1. Elegir el tipo de bloque (I/P/B) con los bits reales tras cuantizar
   (no con la varianza). Requiere codificar bloques de forma independiente
   (aritmético recomendado).
2. ME subpíxel.
3. Procesar a nivel de frame (no cargar todo el vídeo en memoria).
4. En MCTF, usar en el codificador las mismas referencias que el decodificador.
5. Codec "IBP..." con más de una referencia.

Estado: el To-Do original apunta a `IPP_DCT`/`MCTF`, ya retirados del
repositorio. Siguiendo `TODO.md` se ha implementado `IPP.py` con GOP, ME/MC,
subpíxel, bucle cerrado, residuo con signo, skip, RDO de QSS, block RDO
(I/P/skip con bits reales), IBP y MCTF. Se cumplen las validaciones básicas
(G=1 == III, secuencia estática y curvas RD mejores que III) y el punto 4
(referencias cuantizadas en el encoder y el decoder) queda cubierto por el
MCTF drift-free.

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
