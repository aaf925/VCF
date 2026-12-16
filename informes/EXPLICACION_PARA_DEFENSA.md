# Explicación del proyecto para la defensa

Documento para entender, enseñar y defender el proyecto de Sistemas Multimedia
(VCF) ante el profesor.

## 1. Contexto: qué es VCF y qué pide el profesor

**VCF (Visual Coding Framework)** es un framework en Python con códecs
experimentales de imagen y vídeo. La asignatura es de aprendizaje basado en
proyectos: los alumnos amplían VCF.

El profesor aclaró:

- Basta **un fork por grupo**; no hace falta que cada miembro haga uno.
- No pide hitos intermedios.
- Al final pide **un notebook con “todo incluido”**.
- El proyecto debe estar listo al acabar las clases.

Entrega:

- Fork: `aaf925/VCF`.
- Notebook principal: `notebooks/Proyecto_SM.ipynb` (todo el proyecto).
- Notebook de mejoras: `notebooks/Mejoras_Propuestas.ipynb` (solo los To-Do).
- Documentación: `informes/`.

## 2. La idea de compresión: el pipeline

Comprimir imagen/vídeo consiste en aplicar etapas para reducir los **bits/píxel
(bpp)** sin perder más calidad de la necesaria.

![Pipeline](figuras/pipeline.png)

| Etapa | Qué hace | Ejemplos en VCF |
|---|---|---|
| Color | Pasar de RGB a luma + croma | YCoCg, YCrCb, color-DCT |
| Espacial | Concentrar la energía en pocos coeficientes | DCT, DWT, KLT, MDCT, LBT |
| Cuantización | Reducir la precisión de los coeficientes | deadzone, Lloyd-Max, VQ |
| Entropía | Codificar los símbolos con menos bits | Huffman, CBAHC, CBAAC, zlib, PNG, TIFF |
| Temporal (vídeo) | Predecir cada frame desde otros ya reconstruidos | III, IPP, IBP, MCTF |

Métricas:

- **bpp** = tasa (bits por píxel). Menos es mejor.
- **RMSE** = distorsión (error medio cuadrático). Menos es mejor.
- **J = bpp + RMSE** = coste conjunto; el curso usa λ = 1.
- **Lossless** (sin pérdida): Huffman, CBAHC, CBAAC, PNG, PNM, TIFF, zlib →
  **RMSE = 0**.
- **Lossy** (con pérdida): deadzone, Lloyd-Max, VQ, DCT, DWT, etc. →
  RMSE > 0.

## 3. Qué se pedía y qué se hizo

| Sesión | Lo que pide la web | Estado |
|---|---|---|
| 0. Entorno | Fork + entorno Python/Git | Hecho |
| 1. Entropy | Mejorar contexto de CBAHC y CBAAC (ideal 2D, órdenes 3, 4…) | Hecho |
| 2. Quantization | Sin To-Do; experimentos | Hecho |
| 3. Color | Sin To-Do; experimentos | Hecho |
| 4. Spatial | LBT separable; mejorar tasa; quitar perceptual | Las 3 tareas |
| 5. Temporal | I/P/B con bits reales; subpíxel; frame-level; MCTF con mismas referencias; IBP | Las 5 tareas en `IPP.py` |
| 6. Scalability | Sin To-Do; teoría | Demo DWT |
| 7. Perceptual | 4 tareas, 23 puntos | 23/23 |
| 8. Standards | Qué estándares hay en FFmpeg + ejemplo | Tabla completa |

## 4. Entropy Coding

**Qué es**: quitar redundancia estadística. Si un símbolo aparece mucho, se
codifica con menos bits. Huffman y aritmético son sin pérdida.

**Qué se pidió**: que el contexto de `CBAHC.py` y `CBAAC.py` no fueran los N
símbolos anteriores en orden raster, sino los **vecinos causales del píxel**.

**Qué hicimos**:

- Contexto 2D: para cada píxel `a`, se usan **W** (izquierda), **N** (arriba),
  **NW** (arriba-izquierda), y para orden 4 se añade **NWW**.
- En los bordes se usa un centinela `PAD = 256`.
- El decodificador construye el contexto con los píxeles ya reconstruidos.
- Si la imagen no es 2D (p. ej. RGB), se mantiene el contexto lineal.
- Se admiten órdenes arbitrarios.

![Contexto 2D](figuras/context2d.png)

**Resultados**: en `vacas` 256×256, Huffman 7.74 bpp, CBAHC 7.47 bpp, CBAAC
7.04 bpp, todos **RMSE 0**. Órdenes 3 y 4 verificados en 64×64 con RMSE 0.

**Honestidad**: el contexto 2D no mejora el bpp en órdenes altos porque el
modelo adaptativo empieza con frecuencias uniformes por contexto y cada
contexto se ve pocas veces → **dilución de contextos**. La implementación es
correcta; para mejorar haría falta backoff/escape.

![Entropy](figuras/entropy.png)

## 5. Quantization

**Qué es**: reducir la precisión de los coeficientes. Es la etapa con pérdida.
Más QSS = menos bits y más error.

**Qué se probó**: deadzone (uniforme con zona muerta), Lloyd-Max (no uniforme,
centroides adaptados al histograma), VQ espacial (centroides por bloques) y VQ
de color (vectores RGB).

**Resultados** (pajarillo 512 RGB):

| Cuantizador | bpp | RMSE |
|---|---|---|
| Deadzone q=32 | 1.80 | 17.95 |
| Deadzone q=64 | 1.20 | 38.41 |
| Lloyd-Max q=32 | 1.81 | 7.30 |
| Lloyd-Max q=64 | 1.24 | 14.41 |
| VQ espacial b=4, 256 clusters | 1.55 | 8.54 |
| VQ espacial b=8, 32 clusters | 0.76 | 13.10 |
| VQ color 32 clusters | 1.57 | 5.16 |
| VQ color 16 clusters | 1.14 | 7.11 |

**Idea**: Lloyd-Max aprovecha la distribución; VQ explota correlación espacial o
de color; deadzone es simple y rápido pero menos eficiente.

![RD quantization](figuras/rd_quantization.png)

## 6. Color Transforms

**Qué es**: pasar de RGB a luma + croma; el ojo es más sensible a la luma, así
que el croma se puede cuantizar más.

| Transformada | bpp | RMSE |
|---|---|---|
| RGB (sin transformar) | 1.80 | 17.95 |
| YCoCg | 1.16 | 26.29 |
| YCrCb | 1.36 | 36.62 |
| color-DCT | 3.09 | 9.63 |

Con Lloyd-Max: YCrCb 1.37/9.61, YCoCg 1.41/9.60, color-DCT 3.23/4.10. Con VQ:
YCrCb/YCoCg 0.39 bpp / ~11.4 RMSE.

![Color](figuras/color.png)

## 7. Spatial Transforms

**Qué es**: concentrar la energía en pocos coeficientes espaciales.

- **DCT**: bloque 8×8, ortonormal y separable; base de JPEG.
- **DWT**: wavelet multirresolución; sin bloqueo; base de JPEG 2000.
- **KLT**: óptima para fuentes gaussianas, pero depende de la señal y el side
  info es caro.
- **MDCT**: DCT modificada con solapamiento para evitar bloqueo.
- **LBT**: transformada aprendida (autoencoder lineal).

**Tareas pedidas en `2D-LBT.py`**:

1. **LBT separable**: antes usaba matrices `B² × B²`. Ahora entrena `A` y `C`
   de `B × B` y aplica `Y = A X A^T`, `X_hat = C Y C^T`. El decodificador solo
   recibe `C`: el side info baja de `B²×B²` a `B×B` (para B=8, de 16 KB a
   ~1.9 KB).
2. **Mejor estimación de tasa**: entropía gaussiana en bits dependiente del
   QSS: `0.5·log2(2πe·var/QSS²)`.
3. **Eliminar cuantización perceptual**: se borraron `-p`, las matrices QSS de
   luma/croma y los métodos perceptuales.

![LBT](figuras/lbt.png)

**Resultados** (pajarillo 512, QSS 32):

| Transformada | bpp | RMSE |
|---|---|---|
| 2D-DCT | 0.55 | 7.76 |
| 2D-DWT | 0.58 | 7.46 |
| 2D-KLT | 1.93 | 7.95 |
| 2D-MDCT | 0.55 | 7.58 |
| LBT separable B=8, 1000 épocas | 1.38 | 22.39 |
| LBT original B=8, 50 épocas | 1.41 | 20.51 |

En el notebook, con 10 épocas, la LBT da RMSE alto (~38) porque no ha
convergido.

**Defensa honesta**: la LBT no está restringida a ser ortonormal; `A` y `C`
pueden desequilibrar escalas y amplificar el ruido de cuantización. La
separabilidad reduce side info; para mejorar RD habría que ortonormalizar `A` o
entrenar más.

![Reconstrucciones](figuras/reconstrucciones.png)

![Spatial](figuras/spatial.png)

![Pirámide DWT](figuras/dwt_pyramid.png)

## 8. Temporal Transforms: `IPP.py`

**Qué es**: en vídeo, frames consecutivos son parecidos. Se predice cada frame
desde otros ya reconstruidos y se codifica solo el **residuo**.

Conceptos:

- **I-frame**: se codifica como imagen (sin predicción).
- **P-frame**: se predice del frame reconstruido anterior.
- **B-frame**: se predice de dos referencias.
- **GOP**: grupo de frames con un I al principio y P/B después.
- **MV**: desplazamiento de un bloque entre dos frames.
- **ME/MC**: estimar el MV (codificador) y compensar (copiar el bloque).
- **Bucle cerrado**: el codificador usa las mismas referencias reconstruidas que
  el decodificador, para que el error no derive (*drift*).

![GOP](figuras/gop.png)

![Bucle cerrado](figuras/closed_loop.png)

`IPP.py` implementa:

- **GOP y P-frames** en bucle cerrado.
- **ME/MC por bloques**: búsqueda completa con SAD sobre la luma (`-M`, `-S`).
- **Subpíxel** (`--mv_precision 2`): búsqueda entera y refinamiento a 1/2 píxel
  con la referencia interpolada 2×.
- **Residuo con signo**: se codifica con el pipeline 2D usando offset 128.
- **Side info**: MVs comprimidos con zlib en `<encoded>_NNNN_mv.z`, QSS y modos;
  todo cuenta en la tasa.
- **QSS adaptado al movimiento**: entropía local de los MVs (ventanas 3×3); si
  el movimiento es complejo, se aumenta el QSS; el QSS de cada P-frame se guarda
  en `<encoded>_NNNN_qss.txt`. `--no_qss_adapt` permite comparar con QSS fijo.
- **RDO de QSS** (`--rdo_qss`): prueba varios QSS, codifica cada candidato, mide
  bits y RMSE reales y elige el menor `J = R + D`.
- **Block RDO** (`--block_rdo`): para cada bloque decide **P / I / skip** usando
  bits reales. Hace DCT por bloque, cuantiza, comprime con zlib (zigzag,
  int8/int16), mide bits del bloque y RMSE de reconstrucción, y elige el modo de
  menor J. El skip solo se permite si el error de predicción es menor que
  `--skip_threshold`.
- **IBP** (`--ibp`): GOP con I al inicio, P al final y B en medio. Las B usan dos
  referencias (I y P) con dos campos de MVs y predicción media; se codifican en
  orden I, P, B y se muestran en orden natural.
- **MCTF** (`--mctf`): filtrado temporal Haar con movimiento por pares.
  `H = B - MC(A)` se codifica primero; `L = A + MC(H_rec)/2` usa el H ya
  cuantizado; la inversa usa `L_rec` y `H_rec`. Así encoder y decoder usan las
  mismas referencias (drift-free).
- **`-G 1`**: todos los frames son I → reproduce `III.py` exactamente.

![Block RDO](figuras/block_rdo.png)

![MCTF](figuras/mctf.png)

**Resultados** (`mobile`, 8 frames, QSS base 32):

| Configuración | bpp | RMSE | J |
|---|---|---|---|
| III (sin predicción) | 2.4851 | 14.4220 | 16.9071 |
| IPP MV=0 | 1.9515 | 14.6694 | 16.6210 |
| IPP M=16 QSS fijo MV entero | 1.5036 | 14.1144 | 15.6180 |
| IPP half-pel QSS adaptativo | 1.1340 | 14.8762 | 16.0102 |
| IPP half-pel QSS fijo 32 | 1.3321 | 13.6544 | 14.9865 |
| IPP half-pel QSS fijo 36 | 1.1725 | 14.7769 | 15.9494 |
| IPP RDO QSS | 1.5579 | 12.5016 | 14.0595 |
| IPP block RDO | 3.4070 | 8.9869 | 12.3939 |
| IPP block RDO + RDO QSS | 5.3470 | 6.4782 | 11.8252 |
| IPP IBP G=4 | 1.3009 | 14.9904 | 16.2913 |
| IPP IP G=4 | 1.3396 | 14.6842 | 16.0238 |
| IPP MCTF | 1.6298 | 15.7307 | 17.3605 |

**Validaciones**:

- `-G 1 == III`: 251 837 bytes idénticos.
- Bucle cerrado: encoder reconstruido == decoder (maxdiff 0).
- Secuencia estática: ~0.377 bpp total; P-frames casi a cero.
- Curvas RD de IPP mejores que III en QSS 32/48/64.

**Defensa honesta**:

- El **block RDO** da el mejor J (~12.4), pero a tasa alta (3.4 bpp) porque usa
  zlib por bloque/frame; la página recomendaba aritmético. El stream final es
  zlib compartido.
- **IBP** y **MCTF** funcionan y están validados, pero en `mobile` no superan al
  IP simple: las B/MCTF necesitan más MVs y blur; el IP encadena P bien.
- **QSS adaptativo**: baja tasa a cambio de un pequeño aumento de RMSE; el
  beneficio es perceptual y en tasa.

![Video frames](figuras/video_frames.png)

![Video RMSE](figuras/video_rmse.png)

![RD video](figuras/rd_video.png)

## 9. Code-stream Scalability

La DWT genera una pirámide: `LL_5` es la imagen a 1/32 de resolución y las
subbandas detalle (`LH`, `HL`, `HH`) refinan hasta la resolución original. Es la
base de escalabilidad espacial y de calidad (JPEG 2000). VCF genera la
estructura; no implementa decodificación parcial.

![Pirámide DWT](figuras/dwt_pyramid.png)

## 10. Perceptual Coding (23/23 puntos)

1. **Croma con distinto QSS** (`--chroma_qss_scale`): YCoCg q=32 base 1.12/26.32;
   croma ×2 1.05/27.48.
2. **Submuestreo de croma** (`--chroma_subsample`): YCoCg q=4 base 5.21/3.84 →
   sub2 4.88/3.99.
3. **QSS mayor en HH de la DWT** (`--hh_qss_scale`): 2D-DWT base 0.98/7.22 →
   HH×2 0.94/7.58.
4. **QSS según entropía local de MVs** (`IPP.py`): entropía local 3×3 bloque;
   QSS variable por P-frame (ej. `[36, 38, 37, 38, 39, 37, 38]`); QSS fijo 32
   1.3321/13.6544, fijo 36 1.1725/14.7769, adaptativo 1.1340/14.8762.

![RD perceptual](figuras/rd_perceptual.png)

## 11. Standards

FFmpeg (`libavcodec 63.1.102`) implementa casi toda la tabla del curso:

- Con encoder y decoder: Digital Video (PCM), GIF, JPEG/Motion JPEG, MPEG-1/2/4,
  DV, H.263, PNG, JPEG 2000/Motion JPEG 2000, H.264/AVC, ProRes, WebP, HEVC,
  AV1; además VP8/VP9, DNxHD y FFV1.
- Solo decoder: Theora, VC-1, VVC.
- No implementados: H.120, JPEG XR, BPG.
- Ejemplo: H.264 con 4 frames ocupa unos 23 KB.

## 12. Validaciones y límites

| Validación | Resultado |
|---|---|
| `-G 1 == III` | 251 837 bytes idénticos |
| Bucle cerrado | maxdiff 0 |
| Secuencia estática | ~0.377 bpp totales |
| RD de IPP frente a III | Mejor en QSS 32, 48 y 64 |

Límites (decirlos con naturalidad):

- Block RDO usa zlib, no aritmético; stream final compartido.
- LBT no ortonormal; con 10 épocas no converge.
- IBP y MCTF implementados y drift-free, pero no mejoran RD en `mobile`.
- Contexto 2D sin backoff: dilución de contextos.
- QSS 16 en 2D-DCT desborda `uint8`; curvas válidas con QSS ≥ 32.
- `IPP_DCT.py` retirado y `MCTF.ipynb` ausente: `IPP.py` sigue `TODO.md`.

## 13. Guion de presentación (8–10 minutos)

1. **Contexto (1 min)**: VCF, pipeline, fork, notebook único.
2. **To-Do (1 min)**: tabla de sesiones 1, 4, 5, 7; enseñar
   `Mejoras_Propuestas.ipynb`.
3. **Entropy y cuantización (1 min)**: contexto 2D, lossless RMSE 0;
   Lloyd-Max/VQ y curva RD.
4. **Espacial y LBT (1 min)**: DCT/DWT/KLT/MDCT; LBT separable `A X A^T`, side
   info `B×B`, tasa con QSS y sin perceptual.
5. **Vídeo (`IPP.py`) (2 min)**: III; IPP con ME/MC, subpíxel, bucle cerrado,
   QSS adaptativo, RDO QSS, block RDO, IBP y MCTF. Enseñar tabla y validación
   `-G 1 == III`.
6. **Perceptual (1 min)**: 4 tareas, 23 puntos; `rd_perceptual.png`.
7. **Validaciones y límites (1 min)**: RMSE 0 lossless, bucle cerrado,
   secuencia estática, RD mejores que III; limitaciones con naturalidad.
8. **Demo (1 min)**: abrir `Proyecto_SM.ipynb` o `Mejoras_Propuestas.ipynb`,
   enseñar la tabla final y una reconstrucción.

Frase de cierre: “El proyecto está completo, ejecutado sin errores y
documentado; el notebook único es `Proyecto_SM.ipynb`, y
`Mejoras_Propuestas.ipynb` enseña las mejoras del To-Do con antes/después.”

## 14. Preguntas probables y respuestas

**¿Por qué el contexto 2D no baja el bpp?**
Porque el modelo adaptativo de cada contexto empieza uniforme y, al subir el
orden, los contextos se multiplican y cada uno se ve pocas veces. La selección
de contexto es correcta; haría falta backoff/escape.

**¿Por qué la LBT da peor RMSE que DCT/DWT?**
No está restringida a ser ortonormal: `A` y `C` pueden desequilibrar escalas y
amplificar el ruido de cuantización. Además, con 10 épocas no converge. La
separable reduce el side info a `B×B`; con 1000 épocas mejora.

**¿Qué es el bucle cerrado / drift?**
El codificador reconstruye cada frame con el mismo residuo cuantizado que usará
el decodificador y usa esa reconstrucción como referencia. Si usara el original,
el decoder tendría otra referencia y el error se acumularía frame a frame.

**¿Por qué block RDO gasta tanto?**
Usa zlib por bloque/frame y el criterio `J = R + D` elige QSS finos para bajar
D. La página recomendaba aritmético; zlib es más simple y peor en tasa.

**¿Por qué IBP y MCTF no mejoran al IP simple?**
En `mobile`, las B necesitan dos campos de MVs y el P ancla queda lejos; MCTF
introduce un low-pass con blur y MVs bidireccionales. Están implementados y
validados, pero en esta secuencia el IP encadena P mejor.

**¿Qué es J, bpp y RMSE?**
`bpp` = bits por píxel (tasa); `RMSE` = error cuadrático medio (distorsión);
`J = bpp + RMSE` es el coste combinado (λ = 1).

**¿Qué has hecho del fork?**
Un fork del repo del profesor en `aaf925/VCF`, con `origin` (fork) y `upstream`
(profesor). El profesor dijo que basta un fork por grupo.

**¿Por qué QSS 16 falla en 2D-DCT?**
Porque la 2D-DCT original convierte los índices a `uint8`; con QSS 16 los índices
salen del rango 0–255 y desbordan. Las curvas válidas usan QSS ≥ 32.

**¿Qué es un subpíxel?**
Los MVs enteros solo desplazan bloques por píxeles completos; el movimiento real
suele ser fraccionario. Se interpola la referencia 2× y se refina el MV a 1/2
píxel.

**¿Qué es `PAD=256`?**
Un valor centinela para los vecinos fuera de la imagen, que no colisiona con
los valores reales 0–255.

**¿Por qué el QSS se guarda por frame?**
Porque el decodificador no sabe qué entropía local de movimiento calculó el
codificador; el QSS elegido debe viajar en el code-stream.

## 15. Glosario mínimo

- **Transformada**: cambio de dominio que concentra la energía.
- **Subbanda**: cada componente de la transformada (LL, LH, HL, HH).
- **QSS**: paso de cuantización; controla tasa/distorsión.
- **Entropía (codificación)**: códigos cortos para símbolos frecuentes.
- **Contexto**: información de vecinos/símbolos previos que condiciona la
  probabilidad del siguiente símbolo.
- **GOP**: grupo de frames con un I y luego P/B.
- **MV / ME / MC**: vector de movimiento, estimación y compensación.
- **Residuo**: diferencia entre el frame y su predicción.
- **Closed loop / drift**: usar la misma referencia reconstruida en encoder y
  decoder.
- **RD**: tasa-distorsión; curva bpp frente a RMSE.

## 16. Dónde está todo

- Notebook principal: `notebooks/Proyecto_SM.ipynb`.
- Notebook de mejoras: `notebooks/Mejoras_Propuestas.ipynb`.
- Informe general: `informes/INFORME_GENERAL.md`.
- PDF de salidas esperadas: `informes/Guia_Salidas_Esperadas.pdf`.
- Informes por sesión: `informes/00_*.md` … `08_*.md`.
- Este documento: `informes/EXPLICACION_PARA_DEFENSA.md` y su PDF
  `informes/Explicacion_Proyecto_Defensa.pdf`.
