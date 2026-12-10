# Sesión 7 - Perceptual Coding

## Objetivo

Explotar la redundancia perceptual del sistema visual humano (HVS) para
reducir la tasa sin que aumente de forma perceptible la distorsión. La sesión
tiene 4 tareas con puntos: 5 + 5 + 3 + 10.

## Teoría cubierta

- Coste Lagrangiano `J = R + lambda * D` y umbral de distorsión perceptible
  (ToND).
- El ToND varía con la intensidad de luma (ley de Weber-Fechner) y con la
  frecuencia espacial (el HVS se comporta como un filtro paso-bajo).
- Enmascaramiento visual: el ruido de cuantización se nota menos en zonas
  texturadas, en diagonales y con movimiento.
- Loop filters (deblocking) para mejorar la calidad percibida.
- Redundancia de luma (no distinguimos más de ~64 niveles) y de croma (menos
  resolución espacial en color que en luminancia).

## Tareas implementadas

### Tarea 1 (5 pts): QSS distinto por subbanda de color

Se añadió la opción `--chroma_qss_scale` a `YCoCg.py` y `YCrCb.py`. Antes de
cuantizar, las componentes de croma se dividen por el factor y, al decodificar,
se multiplican por él. Para deadzone esto equivale a usar un paso de
cuantización `factor` veces mayor en el croma.

Resultados sobre `pajarillo_512x512.png` (QSS 32, deadzone):

| Códec | Factor croma | bits/píxel | RMSE |
|---|---|---|---|
| YCoCg | 1.0 | 1.16 | 26.29 |
| YCoCg | 2.0 | 1.12 | 27.45 |
| YCoCg | 4.0 | 1.08 | 31.14 |
| YCrCb | 1.0 | 1.36 | 36.62 |
| YCrCb | 2.0 | 1.26 | 52.81 |
| YCrCb | 4.0 | 1.22 | 65.55 |

YCoCg es mucho más robusto: con factor 2 baja la tasa con un aumento pequeño de
RMSE. En YCrCb el croma tiene mucho peso y la distorsión se dispara.

### Tarea 2 (5 pts): filtrado paso-bajo + submuestreo del croma

Se añadió la opción `--chroma_subsample` a `YCoCg.py` y `YCrCb.py`. El croma se
filtra con `cv2.INTER_AREA`, se reduce por el factor y se vuelve a interpolar
a la resolución original antes de codificar. El decodificador no necesita
cambios: reconstruye el croma ya suavizado.

Resultados con YCoCg:

| QSS | Submuestreo | bits/píxel | RMSE |
|---|---|---|---|
| 4 | 0 (off) | 4.64 | 3.85 |
| 4 | 2 | 4.50 | 3.90 |
| 4 | 4 | 4.34 | 4.04 |
| 32 | 0 (off) | 1.16 | 26.29 |
| 32 | 2 | 1.15 | 26.30 |
| 32 | 4 | 1.14 | 26.32 |

A QSS bajo (4) se ve la ganancia: -3 % de tasa con factor 2 y -6.5 % con factor
4, con un aumento de RMSE pequeño. A QSS 32 el croma ya está muy cuantizado y
el submuestreo apenas cambia nada.

Combinando ambas tareas (YCoCg, QSS 32, submuestreo 2 y QSS croma x2):
1.11 bpp y RMSE 27.46.

### Tarea 3 (3 pts): QSS mayor en las subbandas HH de la 2D-DWT

Se añadió `--hh_qss_scale` a `2D-DWT.py`. Las subbandas HH se dividen por el
factor antes de cuantizar y se multiplican al dequantizar, lo que equivale a
un QSS mayor en las diagonales (menos sensibles para el HVS).

Resultados sobre `pajarillo_512x512.png` (5 niveles, QSS 32):

| Factor HH | bits/píxel | RMSE |
|---|---|---|
| 1.0 | 0.58 | 7.46 |
| 2.0 | 0.52 | 8.06 |
| 4.0 | 0.50 | 8.49 |

Con factor 2 se ahorra ~10 % de tasa a cambio de +0.6 de RMSE. Es una ganancia
barata porque el HVS es menos sensible a las frecuencias diagonales.

### Tarea 4 (10 pts): QSS adaptado a la entropía local de los vectores de movimiento

Implementada en `IPP.py`:

- Para cada P-frame se calcula la entropía local media del campo de MVs
  (ventanas 3x3 de bloques), en bits.
- Se mapea a un factor de QSS `s = 0.5 + 1.5 * min(H / log2(9), 1)` y el QSS
  del residuo pasa a `round(base_QSS * s)`.
- El QSS de cada P-frame se señaliza en `<encoded>_NNNN_qss.txt` (cuenta en la
  tasa); los I-frames usan el QSS base.
- Mayor entropía de movimiento (textura/movimiento complejo) implica QSS mayor
  (más compresión), apoyándose en el enmascaramiento temporal.

Resultados con `-G 8 -M 16 -S 8`, 8 frames (QSS base 32):

| Configuración | bpp | RMSE |
|---|---|---|
| IPP QSS fijo 32 | 1.5036 | 14.1144 |
| IPP adaptativo (QSS 30-37) | 1.3929 | 14.6739 |
| IPP adaptativo + MV 1/2 píxel | 1.1340 | 14.8762 |
| IPP QSS fijo 36 | 1.1927 | 15.9551 |
| IPP QSS fijo 40 | 1.0215 | 17.2137 |

QSS por frame y entropía: 0.96→30, 1.22→34, 1.21→34, 1.26→35, 1.29→36,
1.33→36, 1.39→37.

A igual tasa: interpolando la curva de QSS fijo, a ~1.39 bpp el QSS uniforme
daría RMSE ≈14.77, mientras que el adaptativo consigue 14.67. Es decir,
adaptar el QSS mejora ligeramente la RD a igual tasa y concentra la pérdida en
las zonas de movimiento complejo, donde el enmascaramiento temporal la hace
menos visible. `-G 1` sigue siendo idéntico a III.

## Resumen de puntos

| Tarea | Puntos | Estado |
|---|---|---|
| 1. QSS por subbanda de color | 5 | Implementada y medida |
| 2. Submuestreo de croma | 5 | Implementada y medida |
| 3. QSS en HH de la DWT | 3 | Implementada y medida |
| 4. QSS según movimiento | 10 | Implementada y medida |

## Observaciones

- El croma es el sitio natural para ahorrar bits: YCoCg con QSS de croma x2
  reduce tasa con pérdida pequeña. YCrCb es mucho más sensible.
- El submuestreo de croma solo compensa cuando el QSS no es ya muy grande.
- Aumentar el QSS de HH en la DWT es una ganancia casi gratuita en RD
  perceptual.
- La tarea de mayor peso (10 pts) se ha implementado sobre `IPP.py`: adaptar
  el QSS a la entropía local del movimiento mejora ligeramente la RD a igual
  tasa y concentra el error donde el enmascaramiento temporal lo oculta.

## Comandos usados

```bash
cd /c/Users/aavil/Repositorios/VCF/src

# Tarea 1
python YCoCg.py encode -q 32 --chroma_qss_scale 2
python YCoCg.py decode -q 32 --chroma_qss_scale 2
python RDE.py -c /c/tmp/encoded.tif

# Tarea 2
python YCoCg.py encode -q 4 --chroma_subsample 2
python YCoCg.py decode -q 4
python RDE.py -c /c/tmp/encoded.tif

# Tarea 3
python 2D-DWT.py encode --hh_qss_scale 2
python 2D-DWT.py decode --hh_qss_scale 2
python RDE.py

# Tarea 4 (IPP con QSS adaptado al movimiento)
python IPP.py encode -G 8 -N 8 -M 16 -S 8 -q 32 -e /tmp/enc
python IPP.py decode -G 8 -M 16 -q 32 -e /tmp/enc -d /tmp/dec
```
