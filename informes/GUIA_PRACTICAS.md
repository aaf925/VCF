# Guía de prácticas — Sistemas Multimedia (VCF)

Esta guía explica, práctica por práctica, qué se estudia, qué se pide, qué se
ha implementado, cómo se ejecuta y qué resultados se obtuvieron. Los informes
detallados están en los archivos `00_*.md` … `08_*.md`; esta guía es el
documento de conjunto.

## 0. Entorno de trabajo

- Windows 11 + Git Bash, Python 3.12.3.
- Entorno virtual: `C:\Users\aavil\envs\VCF`.
- Repositorio: `C:\Users\aavil\Repositorios\VCF` (fork `aaf925/VCF`).
- `origin` = fork propio, `upstream` = `Sistemas-Multimedia/VCF`.
- En Windows, `/tmp` se resuelve como `C:\tmp`.

Activación y uso:

```bash
source /c/Users/aavil/envs/VCF/Scripts/activate
cd /c/Users/aavil/Repositorios/VCF/src
```

Descarga de imágenes de ejemplo:

```bash
curl -sS -o /c/tmp/original.png https://www.hpca.ual.es/~vruiz/images/vacas.png
curl -sS -o /c/tmp/original.png https://www.hpca.ual.es/~vruiz/images/pajarillo_512x512.png
```

Métricas:

```bash
python RDE.py                      # un único /tmp/encoded*
python RDE.py -c /tmp/encoded.tif  # si hay varios encoded*
```

---

## Práctica 1 — Entropy Coding

**Teoría**: entropía, codificación por símbolo (Huffman, aritmético) y por
cadena (RLE, LZW, zlib), y formatos que la incorporan (PNG, TIFF).

**To-Do**: el contexto de `CBAHC.py` y `CBAAC.py` no era 2D. Había que usar los
vecinos causales del píxel (`a`), no los N símbolos anteriores en raster.

**Implementación** (commit `6298ec3`):

- Contexto 2D causal en `CBAHC.py` y `CBAAC.py`.
- Orden 1 = W; orden 2 = W, N; orden 3 = W, N, NW; orden 4 = +NWW.
- Bordes con `PAD = 256`; si la imagen no es 2D se conserva el contexto lineal.
- Encoder y decoder construyen el contexto con la misma regla.

**Ejecución**:

```bash
python CBAAC.py encode --order 1
python CBAAC.py decode --order 1
python RDE.py
python CBAHC.py encode --order 1
python CBAHC.py decode
```

**Resultados** (vacas 256x256): CBAAC lineal orden 1 = 7.04 bpp; CBAAC 2D
orden 1 = 7.04; orden 2 = 7.84 (dilución de contextos); CBAHC 2D orden 1 =
7.14. Todo con RMSE 0.

**Lección**: a igual orden el contexto 2D no mejora el bpp en estas imágenes
porque el modelo adaptativo se diluye al crecer el número de contextos; haría
falta backoff/escape.

---

## Práctica 2 — Quantization

**Teoría**: cuantización escalar/vectorial, uniforme/no uniforme,
estática/adaptativa; deadzone, Lloyd-Max, VQ espacial y de color; filtros de
reconstrucción.

**To-Do**: la página no trae uno explícito; se reproducen los notebooks y se
miden curvas RD.

**Resultados** (pajarillo 512x512 RGB):

| Cuantizador | bpp | RMSE |
|---|---|---|
| Deadzone q=32 | 1.80 | 17.95 |
| Deadzone q=64 | 1.20 | 38.41 |
| Lloyd-Max q=32 | 1.81 | 7.30 |
| Lloyd-Max q=64 | 1.24 | 14.41 |
| VQ espacial b=4, 256 | 1.55 | 8.54 |
| VQ espacial b=8, 32 | 0.76 | 13.10 |
| VQ color 32 | 1.57 | 5.16 |
| VQ color 16 | 1.14 | 7.11 |

**Incidencias**: `VQ.py` exige imagen 3D; `LloydMax.py` en gris falla al
guardar `(H,W,1)` en Windows; `RDE.py` necesita `-c` cuando hay varios
`encoded*`.

---

## Práctica 3 — Color Transforms

**Teoría**: decorrelación espectral, luma/croma, concentración de energía,
cuantización escalar en el dominio color.

**To-Do**: no hay explícito.

**Resultados** (pajarillo 512x512 RGB):

| Transformada + cuantizador | bpp | RMSE |
|---|---|---|
| RGB deadzone q=32 | 1.80 | 17.95 |
| YCoCg deadzone q=32 | 1.16 | 26.29 |
| YCrCb LloydMax q=32 | 1.37 | 9.61 |
| YCoCg LloydMax q=32 | 1.41 | 9.60 |
| color-DCT LloydMax q=16 | 3.23 | 4.10 |
| YCrCb VQ 32 | 0.39 | 11.37 |
| YCoCg VQ 32 | 0.39 | 11.38 |
| color-DCT VQ b=8 | 0.74 | 12.98 |

**Lección**: YCrCb y YCoCg casi empatan; color-DCT da la menor distorsión a más
tasa; el VQ de color baja mucho la tasa.

---

## Práctica 4 — Spatial Transforms

**Teoría**: DCT, MDCT, KLT, DWT, LBT; ortogonalidad, separabilidad, RDO en el
dominio transformado.

**To-Do** (3 tareas sobre `2D-LBT.py`):

1. LBT separable: `T(X) = A X A^T` con `A` de `B x B`.
2. Mejorar la estimación de tasa del entrenamiento.
3. Eliminar la cuantización perceptual.

**Implementación** (commit `3cb1bbb`):

- `LBTModel` con matrices `analysis` y `synthesis` de `B x B`.
- Tasa gaussiana en bits y dependiente del QSS:
  `0.5*log2(2*pi*e*var/QSS^2)`.
- Eliminados `-p`, matrices QSS de luma/croma y métodos perceptuales.

**Resultados** (pajarillo 512x512 RGB, QSS 32):

| Transformada | bpp | RMSE |
|---|---|---|
| 2D-DCT | 0.55 | 7.76 |
| 2D-DWT | 0.58 | 7.46 |
| 2D-KLT | 1.93 | 7.95 |
| 2D-MDCT | 0.55 | 7.58 |
| LBT separable B=8, 1000 épocas | 1.38 | 22.39 |
| LBT original B=8, 50 épocas | 1.41 | 20.51 |

**Lección**: la LBT separable reduce el side info de `B^2 x B^2` a `B x B`,
pero su RD es peor que DCT/DWT/MDCT; una ortonormalización de `A` sería la
mejora natural.

---

## Práctica 5 — Temporal Transforms

**Teoría**: correlación temporal, MC/ME, GOP, bloques I/P/B, RDO, bucle cerrado.

**Estado del repositorio**: `IPP_DCT.py` fue retirado (`8b248c1`) y
`MCTF.ipynb` no existe. El trabajo se hizo implementando `IPP.py` según
`TODO.md`.

### `IPP.py`: opciones

| Opción | Significado |
|---|---|
| `-G` | tamaño de GOP |
| `-M` | tamaño de bloque de movimiento |
| `-S` | rango de búsqueda |
| `--mv_precision 1\|2` | MV entero o 1/2 píxel |
| `--skip_threshold` | umbral de modo skip |
| `--rdo_qss` | elegir QSS por frame con bits reales |
| `--block_rdo` | RDO I/P/skip por bloque con codificación independiente |
| `--ibp` | estructura I + B bidireccional + P |
| `--mctf` | MCTF Haar con compensación de movimiento |
| `--enc_recon` | guardar los frames reconstruidos del encoder (validación) |

### Resultados (mobile, 8 frames, 352x288, QSS base 32)

| Configuración | bpp | RMSE | J |
|---|---|---|---|
| III | 2.4851 | 14.4220 | 16.9071 |
| IPP MV=0 | 1.9515 | 14.6694 | 16.6210 |
| IPP M=16, QSS fijo, MV entero | 1.5036 | 14.1144 | 15.6180 |
| IPP half-pel, QSS adaptativo | 1.1340 | 14.8762 | 16.0102 |
| IPP + RDO QSS | 1.5579 | 12.5016 | 14.0595 |
| IPP + block RDO | 3.4070 | 8.9869 | 12.3939 |
| IPP + block RDO + RDO QSS | 5.3470 | 6.4782 | 11.8252 |
| IPP IBP G=4 | 1.3009 | 14.9904 | 16.2913 |
| IPP MCTF | 1.6298 | 15.7307 | 17.3605 |

### Validaciones

- `IPP.py -G 1` == `III.py` (251 837 B, mismo Rate/RMSE).
- Bucle cerrado: encoder recon == decoder (maxdiff 0).
- Secuencia estática (8 copias): ≈0.38 bpp totales, P-frames casi a cero.
- Curvas RD de IPP mejores que III en QSS 32/48/64.

### MCTF (punto 4 del To-Do)

- `H = B - MC(A)` se codifica primero.
- `L = A + MC(H_rec)/2` usa el H **cuantizado**.
- Inversa: `A = L_rec - MC(H_rec)/2`, `B = H_rec + MC(A)`.
- Encoder y decoder usan las mismas referencias → drift-free; verificado con
  `--enc_recon`.

---

## Práctica 6 — Code-stream Scalability

**Teoría**: escalabilidad temporal (GOP/MCTF), espacial (LPT/DWT), de calidad
(DCT/DWT) y diferencia con simulcast/DASH.

**Demostración**: `2D-DWT.py` genera la pirámide; `LL_5` = 16x16 (1/32 de
512) y `HH_1` = 256x256. VCF genera la estructura multirresolución, pero no
implementa decodificación parcial.

**To-Do**: no hay.

---

## Práctica 7 — Perceptual Coding

**Teoría**: `J = R + lambda D`, ToND según luma/frecuencia, enmascaramiento,
loop filters, redundancia de luma y croma.

### Tareas (23 puntos)

| Tarea | Puntos | Implementación |
|---|---|---|
| 1. QSS por subbanda de color | 5 | `--chroma_qss_scale` en `YCoCg.py`/`YCrCb.py` |
| 2. Submuestreo de croma | 5 | `--chroma_subsample` en `YCoCg.py`/`YCrCb.py` |
| 3. QSS de HH en 2D-DWT | 3 | `--hh_qss_scale` en `2D-DWT.py` |
| 4. QSS según movimiento | 10 | entropía local de MVs en `IPP.py` |

**Resultados**:

- YCoCg q=32 croma x2: 1.12 bpp / RMSE 27.45.
- YCoCg q=4 submuestreo 2: 4.50 bpp / RMSE 3.90.
- 2D-DWT HH x2: 0.52 bpp / RMSE 8.06.
- IPP QSS adaptativo: 1.3929 bpp / RMSE 14.6739; a igual tasa mejora
  ligeramente la RD frente a QSS uniforme.

---

## Práctica 8 — Standards

**Teoría**: qué definen los estándares y comparación histórica.

**To-Do**: comprobar qué estándares implementa FFmpeg y mostrar un ejemplo.

**Implementación**: PyAV enlaza FFmpeg (`libavcodec 63.1.102`); se comprobó la
disponibilidad de toda la tabla: H.120, Digital Video (PCM), GIF, JPEG/Motion
JPEG, MPEG-1/2/4, DV, H.263, PNG, JPEG 2000/Motion JPEG 2000, H.264/AVC,
Theora, VC-1, ProRes, JPEG XR, WebP, HEVC, BPG, AV1 y VVC. No están
implementados H.120, JPEG XR ni BPG; Theora, VC-1 y VVC solo tienen decoder.
Además están VP8/VP9, DNxHD y FFV1.

**Ejemplos de vídeo** (8 frames de mobile):

| Códec | Tamaño |
|---|---|
| H.264 (libx264) | 45 854 B |
| MPEG-4 | 58 220 B |
| MPEG-2 | 75 776 B |
| VP9 | 77 912 B |
| MJPEG | 162 068 B |
| FFV1 (lossless) | 714 541 B |

---

## Anexo A — Mapa de archivos

| Archivo | Papel |
|---|---|
| `src/CBAHC.py`, `src/CBAAC.py` | Contexto 2D causal |
| `src/2D-LBT.py` | LBT separable y sin perceptual |
| `src/YCoCg.py`, `src/YCrCb.py` | QSS/submuestreo de croma |
| `src/2D-DWT.py` | QSS de HH |
| `src/IPP.py` | Codec de vídeo completo |
| `informes/00_*.md` … `08_*.md` | Informes por sesión |
| `informes/README.md` | Índice y resumen |

## Notebooks de entrega

- `notebooks/Proyecto_SM.ipynb`: notebook único con todo el proyecto.
- `notebooks/Mejoras_Propuestas.ipynb`: cada mejora del To-Do con
  antes/después y validación.

Ambos están ejecutados con 0 errores.

## Anexo B — Reproducir lo principal

```bash
# Entorno
source /c/Users/aavil/envs/VCF/Scripts/activate
cd /c/Users/aavil/Repositorios/VCF/src

# Imagen y métricas
curl -sS -o /c/tmp/original.png https://www.hpca.ual.es/~vruiz/images/pajarillo_512x512.png
python 2D-DCT.py encode && python 2D-DCT.py decode && python RDE.py

# Vídeo: extraer frames (PyAV) y III
python - <<'PY'
import av
from PIL import Image
c = av.open(r"C:/tmp/mobile.mp4")
for i, frame in enumerate(c.decode(video=0)):
    if i >= 8: break
    Image.fromarray(frame.to_ndarray(format="rgb24")).save(rf"C:/tmp/original_{i:04d}.png")
PY
python III.py encode -N 8 && python III.py decode -N 8

# IPP: mejores modos
python IPP.py encode -G 8 -N 8 -M 16 -S 8 --mv_precision 2 -q 32 -e /tmp/imp
python IPP.py decode -G 8 -M 16 --mv_precision 2 -q 32 -e /tmp/imp -d /tmp/imd
python IPP.py encode -G 8 -N 8 -M 16 -S 8 --mv_precision 2 --block_rdo -q 32 -e /tmp/brd
python IPP.py decode -G 8 -M 16 --mv_precision 2 -q 32 -e /tmp/brd -d /tmp/brd_dec
```

## Anexo C — Limitaciones y mejoras posibles

- El contexto 2D de CBAHC/CBAAC se diluye en órdenes altos; faltaría backoff.
- La LBT no está ortonormalizada; su RD es peor que DCT/DWT.
- El block-RDO usa zlib; una codificación aritmética bajaría la tasa.
- IBP y MCTF están implementados y son drift-free, pero en `mobile` no superan
  al IP simple; se pueden afinar las decisiones B/MCTF y el update.
- La escalabilidad de VCF es estructural (DWT); no hay decodificación parcial.
