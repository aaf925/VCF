# Informe general del proyecto — Sistemas Multimedia (VCF)

Este documento explica **qué es el proyecto**, **qué hay que ejecutar**, **qué
debe salir** y **qué comparaciones se obtuvieron**, con figuras. Está pensado
para alguien que no conoce VCF ni la compresión de imagen/vídeo.

## 1. ¿De qué va el proyecto?

VCF (Visual Coding Framework) es un conjunto de códecs experimentales de
imagen y vídeo escritos en Python. Comprimir consiste en aplicar una cadena de
etapas para reducir el número de bits necesarios para representar la imagen:

![Pipeline de compresión](figuras/pipeline.png)

- **Color**: separar luma y croma (YCoCg, YCrCb, color-DCT).
- **Espacial**: concentrar la energía (DCT, DWT, KLT, MDCT, LBT).
- **Cuantización**: perder información poco visible para bajar la tasa
  (deadzone, Lloyd-Max, VQ).
- **Entropía**: codificar los símbolos con menos bits (Huffman, aritmético,
  zlib, PNG/TIFF).
- **Temporal** (vídeo): predecir cada frame desde otros ya reconstruidos
  (ME/MC) y codificar solo el residuo.

En el curso se pide **implementar mejoras** en estas etapas y demostrarlas.
Todo está en el fork `aaf925/VCF`.

## 2. Qué tienes que ejecutar (lo importante)

Solo necesitas dos notebooks, ambos en `notebooks/`:

| Notebook | Para qué |
|---|---|
| `Proyecto_SM.ipynb` | **Todo el proyecto**: las 9 partes con resultados y una tabla resumen final. |
| `Mejoras_Propuestas.ipynb` | **Solo las mejoras del To-Do**, con antes/después y validaciones. |

Ábrelos desde VS Code o Jupyter **con la carpeta `notebooks/` como directorio de
trabajo** (usan `../src`). El primer notebook tarda unos minutos porque descarga
las imágenes y el vídeo de ejemplo.

También puedes ver los 28 notebooks ejecutados con sus salidas en HTML:

```
C:\Users\aavil\Repositorios\VCF\.notebooks_exec2\html\index.html
```

## 3. Entropy Coding

**Qué hace**: quitar la redundancia estadística (símbolos que aparecen mucho se
codifican con menos bits). Huffman y aritmético son lossless.

**Qué ejecutar**: `Huffman.py`, `CBAHC.py` (adaptativo), `CBAAC.py`
(aritmético adaptativo), `zlib.py`, `PNG.py`, `TIFF.py`.

**Qué debe salir**: `decoded.png` idéntico al original → **RMSE = 0.00**. La
tasa depende del códec; en `vacas` 256×256:

![Entropy coding](figuras/entropy.png)

| Códec | bits/píxel | RMSE |
|---|---|---|
| Huffman | 7.74 | 0.00 |
| CBAHC | 7.47 | 0.00 |
| CBAAC | 7.04 | 0.00 |

**Mejora implementada**: contexto 2D causal (W, N, NW, ...) en CBAHC/CBAAC, con
órdenes 3 y 4 verificados (RMSE 0). En la práctica, órdenes altos pueden
empeorar el bpp por dilución de contextos.

## 4. Quantization

**Qué hace**: reducir la precisión de los coeficientes. Es la etapa con
pérdida; a mayor paso de cuantización (QSS), menos bits y más distorsión.

**Qué ejecutar**: `deadzone.py`, `LloydMax.py`, `VQ.py`, `color-VQ.py`.

**Qué debe salir**: `decoded.png` parecido al original, con `RMSE > 0`. Más QSS
→ menos bpp y más bloqueo/borrosidad.

![Rate-distortion de cuantización](figuras/rd_quantization.png)

| Cuantizador | bpp | RMSE |
|---|---|---|
| Deadzone q=32 | 1.80 | 17.95 |
| Deadzone q=64 | 1.20 | 38.41 |
| Lloyd-Max q=32 | 1.81 | 7.30 |
| VQ espacial b=4, 256 | 1.55 | 8.54 |
| VQ espacial b=8, 32 | 0.76 | 13.10 |
| VQ color 32 | 1.57 | 5.16 |

**Lección**: Lloyd-Max y VQ baten a deadzone a igual tasa; el VQ espacial
comprime mucho pero introduce bloque.

## 5. Color Transforms

**Qué hace**: pasar de RGB a un espacio con luma y croma, donde el croma se
puede cuantizar más sin que se note.

**Qué ejecutar**: `YCoCg.py`, `YCrCb.py`, `color-DCT.py`.

![Comparación de transformadas de color](figuras/color.png)

| Transformada | bpp | RMSE |
|---|---|---|
| RGB (sin transformar) | 1.80 | 17.95 |
| YCoCg | 1.16 | 26.29 |
| YCrCb | 1.36 | 36.62 |
| color-DCT | 3.09 | 9.63 |

**Lección**: YCoCg/YCrCb ahorran tasa; color-DCT da más calidad a más tasa.

## 6. Spatial Transforms

**Qué hace**: concentrar la energía en pocos coeficientes (DCT, DWT, etc.).
La **LBT** es una transformada aprendida.

**Qué ejecutar**: `2D-DCT.py`, `2D-DWT.py`, `2D-KLT.py`, `2D-MDCT.py`,
`2D-LBT.py`.

![Comparación de transformadas espaciales](figuras/spatial.png)

| Transformada | bpp | RMSE |
|---|---|---|
| 2D-DCT | 0.55 | 7.76 |
| 2D-DWT | 0.58 | 7.46 |
| 2D-KLT | 1.93 | 7.95 |
| 2D-MDCT | 0.55 | 7.58 |
| 2D-LBT separable | 1.38 | 22.39 |

**Reconstrucciones reales** (original vs decodificada):

![Reconstrucciones](figuras/reconstrucciones.png)

**Mejora implementada en LBT**: transformada separable `Y = A X A^T` con
matrices `B x B` (side info de ~1.9 KB en vez de 16 KB para `B=8`), tasa
dependiente del QSS y eliminación de la cuantización perceptual. Con pocas
épocas la LBT da RMSE alto; con 1000 épocas está en el informe 04.

## 7. Temporal Transforms (vídeo)

**Qué hace**: predecir cada frame desde otros ya reconstruidos y codificar solo
el residuo. `IPP.py` implementa GOP, ME/MC, subpíxel, bucle cerrado, block RDO,
MCTF e IBP.

![Frames reconstruidos](figuras/video_frames.png)

![RMSE por frame](figuras/video_rmse.png)

![Rate-distortion de vídeo](figuras/rd_video.png)

| Configuración | bpp | RMSE |
|---|---|---|
| III (sin predicción) | 2.4851 | 14.4220 |
| IPP 1/2 píxel | 1.1340 | 14.8762 |
| IPP RDO QSS | 1.5579 | 12.5016 |
| IPP block RDO I/P/skip | 3.4070 | 8.9869 |
| IPP MCTF | 1.6298 | 15.7307 |
| IPP IBP G=4 | 1.3009 | 14.9904 |

**Validaciones**: `IPP.py -G 1` es idéntico a `III.py`; el bucle cerrado
encoder/decoder coincide bit a bit; MCTF es drift-free.

## 8. Code-stream Scalability

La 2D-DWT genera una pirámide multirresolución. `LL_5` es la imagen a 1/32 de
resolución y las subbandas de detalle permiten refinar hasta la resolución
original.

![Pirámide DWT](figuras/dwt_pyramid.png)

## 9. Perceptual Coding

**Qué hace**: aprovechar que el ojo no ve igual todas las frecuencias/colores
para comprimir más donde no se nota.

**Tareas implementadas (23/23 puntos)**:

1. QSS distinto por subbanda de color (`--chroma_qss_scale`).
2. Submuestreo de croma (`--chroma_subsample`).
3. QSS mayor en HH de la DWT (`--hh_qss_scale`).
4. QSS adaptado a la entropía local de los MVs en `IPP.py`.

![Comparación perceptual](figuras/rd_perceptual.png)

| Configuración | bpp | RMSE |
|---|---|---|
| YCoCg q=32 base | 1.12 | 26.32 |
| YCoCg q=32 croma x2 | 1.05 | 27.48 |
| YCoCg q=4 base | 5.21 | 3.84 |
| YCoCg q=4 submuestreo 2 | 4.88 | 3.99 |
| 2D-DWT base | 0.98 | 7.22 |
| 2D-DWT HH x2 | 0.94 | 7.58 |
| IPP QSS fijo 32 | 1.3321 | 13.6544 |
| IPP QSS fijo 36 | 1.1725 | 14.7769 |
| IPP QSS adaptado al movimiento | 1.1340 | 14.8762 |

## 10. Standards

FFmpeg implementa casi toda la tabla del curso. En esta compilación **no** hay
H.120, JPEG XR ni BPG; Theora, VC-1 y VVC solo tienen decoder. El resto tiene
encoder y decoder. Ejemplo: H.264 con 4 frames ocupa unos 23 KB.

## 11. Cómo saber si “está bien”

| Qué mirar | Resultado correcto |
|---|---|
| Celdas de los notebooks | Sin `Traceback` |
| Huffman/CBAHC/CBAAC/PNG/PNM/TIFF/zlib | **RMSE = 0.00** (lossless) |
| Deadzone/Lloyd/VQ/DCT/DWT/… | `RMSE > 0`; al subir QSS baja el bpp |
| `decoded.png` | Se parece al original; a más compresión, más artefactos |
| Vídeo | Existen `decoded_0000.png`… y el RMSE por frame es razonable |
| `IPP.py -G 1` | Idéntico a `III.py` |
| MCTF | Encoder y decoder coinciden (bucle cerrado) |

## 12. Problemas esperables (no son fallos)

- `2D-LBT` con pocas épocas da RMSE alto; en el informe 04 está con 1000.
- QSS 16 en 2D-DCT desborda índices `uint8`; las curvas válidas usan QSS ≥ 32.
- Si ejecutas varios notebooks seguidos, `/tmp/encoded*` y `/tmp/decoded.png`
  se sobrescriben. Limpia entre uno y otro.
- `magick`, `ffmpeg` y `ffplay` no están instalados; los notebooks ya están
  adaptados.

## 13. Dónde está todo

- Entrega principal: `notebooks/Proyecto_SM.ipynb`.
- Mejoras del To-Do: `notebooks/Mejoras_Propuestas.ipynb`.
- Informes detallados: `informes/00_*.md` … `08_*.md`.
- Guía: `informes/GUIA_PRACTICAS.md`.
- Checklist: `informes/ENTREGABLES.md`.
- Salidas esperadas: `informes/SALIDAS_ESPERADAS.md`.
- Ejecución de notebooks: `informes/EJECUCION_NOTEBOOKS.md`.
- Visor HTML: `.notebooks_exec2/html/index.html`.
