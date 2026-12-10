# Salidas esperadas y cómo visualizarlas

Esta guía dice qué ficheros genera cada notebook/práctica, qué debe ocurrir y
cómo mirarlo. En Windows, `/tmp` es `C:\tmp`.

## Vista navegable de los notebooks ejecutados

Los 28 notebooks ejecutados están convertidos a HTML con sus imágenes y logs:

```
C:\Users\aavil\Repositorios\VCF\.notebooks_exec2\html\index.html
```

Ábrelo con:

```bash
start C:\Users\aavil\Repositorios\VCF\.notebooks_exec2\html\index.html
```

También puedes abrir un notebook concreto, por ejemplo `PNG.html`, o los
`.ipynb` originales con VS Code. Los HTML son locales (no se commitean).

## Convenciones

- Entrada de imagen: `C:\tmp\original.png`.
- Salida comprimida: `C:\tmp\encoded.*` (la extensión depende del codec de
  entropía).
- Salida reconstruida: `C:\tmp\decoded.png`.
- Métricas: `python RDE.py` imprime **bits/píxel** y **RMSE**.
- En los notebooks, mira la celda de `RDE.py` y la imagen `decoded.png`.

Abrir una imagen:

```bash
start C:\tmp\decoded.png
```

Comparar original y reconstruida lado a lado:

```python
from PIL import Image
a = Image.open(r"C:\tmp\original.png").convert("RGB")
b = Image.open(r"C:\tmp\decoded.png").convert("RGB")
canvas = Image.new("RGB", (a.width + b.width, max(a.height, b.height)))
canvas.paste(a, (0, 0)); canvas.paste(b, (a.width, 0))
canvas.save(r"C:\tmp\comparacion.png")
```

## Qué debe ocurrir en cada notebook

| Notebook | Salidas principales | Qué debe ocurrir |
|---|---|---|
| download_default_image | `C:\tmp\original.png` | Descarga `pajarillo_512x512.png` (512x512 RGB) |
| download_VCF | – | Detecta la copia local de VCF y la usa |
| Huffman | `encoded.huf`, `decoded.png` | **RMSE 0** (lossless); bpp ≈ 7.74 (vacas 256) |
| CBAHC | `encoded.huf`, `decoded.png` | RMSE 0; bpp ≈ 7.47 (vacas) |
| CBAAC | `encoded.adpt_arith`, `decoded.png` | RMSE 0; en RGB el bpp es alto (≈15) |
| zlib | `encoded.npz`, `decoded.png` | RMSE 0; mira RDE |
| PNG | `encoded.png`, `decoded.png` | RMSE 0; bpp ≈ 6.46 |
| PNM | `encoded.pnm`, `decoded.png` | RMSE 0; bpp alto (sin compresión) |
| TIFF | `encoded.tif`, `decoded.png` | RMSE 0; bpp ≈ 8.41 |
| deadzone | `encoded.tif`, `decoded.png` | RMSE > 0; más QSS = menos bpp y más bloqueo |
| LloydMax | `encoded.tif`, `encoded_centroids_*.gz`, `encoded_params.txt`, `decoded.png` | RMSE menor que deadzone a tasa parecida; bordes suaves |
| VQ | `encoded.tif`, `encoded_centroids.npz`, `decoded.png` | RMSE > 0; artefacto de bloque |
| color-VQ | `encoded.tif`, `encoded_centroids.npz`, `decoded.png` | Colores cuantizados; menos colores = más banda |
| YCrCb | `encoded.*`, `encoded_centroids.npz`, `decoded.png` | Comparar con RGB; croma más coarse |
| YCoCg | `encoded.*`, `decoded.png` | Similar a YCrCb; a veces mejor tasa |
| color-DCT | `encoded.tif`, `decoded.png` | Menor distorsión a más tasa |
| 2D-DCT | `encoded.tif`, `encoded_shape.bin`, `decoded.png` | bpp ≈ 0.54, RMSE ≈ 7.77; bloqueo a baja tasa |
| 2D-DWT | `encoded_LL_5.tif`, `encoded_{LH,HL,HH}_{1..5}.tif`, `decoded.png` | Sin bloqueo; multirresolución; RMSE variable |
| 2D-KLT | `encoded.tif`, `encoded_shape.bin`, `encoded_weights.npz`, `decoded.png` | bpp ≈ 1.93, RMSE ≈ 7.95 (side info pesa) |
| 2D-MDCT | `encoded.tif`, `encoded_shape.bin`, `decoded.png` | bpp ≈ 1.41, RMSE ≈ 6.16 |
| 2D-LBT | `encoded.tif`, `encoded.weights.pth`, `encoded_shape.bin`, `decoded.png` | **RMSE alto** con 10 épocas (≈107); no es un fallo: faltan épocas |
| III | `original_0000..0031.png`, `encoded_0000..0031.tif`, `encoded_III.txt`, `decoded_0000..0031.png` | RMSE ≈ 14.37, bpp ≈ 2.49; mira la secuencia |
| gaussan_blur | `decoded*.png` filtradas | Imagen más suave; no hay RDE estándar en ese notebook |
| NLM | `decoded*.png` | Suaviza ruido preservando bordes |
| BM3D | `decoded*.png` | Denoising más agresivo |
| no_color_transform | `encoded.*`, `decoded.png` | Sin YCrCb/YCoCg; sirve de referencia |
| no_filter | `encoded.*`, `decoded.png` | Sin filtro de reconstrucción |
| no_spatial_transform | `encoded.*`, `decoded.png` | Sin DCT/DWT; sirve de referencia |

Nota: las métricas de los notebooks dependen de sus variantes (QSS,
cuantizador, codec de entropía). Las de los informes son las de nuestros
experimentos controlados.

## Secuencias de vídeo (`III` y `IPP.py`)

`III` genera:

- `C:\tmp\encoded_0000.tif` … `encoded_0031.tif`
- `C:\tmp\encoded_III.txt` (manifiesto)
- `C:\tmp\decoded_0000.png` … `decoded_0031.png`

Visualizar un frame:

```bash
start C:\tmp\decoded_0000.png
```

Crear un GIF de la secuencia para verla animada:

```python
import glob, imageio.v3 as iio, os
frames = [iio.imread(p) for p in sorted(glob.glob(r"C:\tmp\decoded_*.png"))]
iio.imwrite(r"C:\tmp\decoded.gif", frames, duration=0.1)
os.startfile(r"C:\tmp\decoded.gif")
```

`IPP.py` escribe, por frame, su code-stream y ficheros laterales:

- `encoded_NNNN*` (residuo/imagen), `encoded_NNNN_mv.z`,
  `encoded_NNNN_qss.txt`, `encoded_NNNN_modes.z` (block RDO), etc.
- `encoded_IPP.txt` (manifiesto).
- `decoded_NNNN.png`.

Comando típico:

```bash
cd C:\Users\aavil\Repositorios\VCF\src
python IPP.py encode -G 8 -N 8 -M 16 -S 8 --mv_precision 2 -q 32 -e C:/tmp/ipp_enc
python IPP.py decode -G 8 -M 16 --mv_precision 2 -q 32 -e C:/tmp/ipp_enc -d C:/tmp/ipp_dec
```

Debe imprimir `Rate`, `RMSE` y `J`, y generar `decoded_0000..0007.png`.

## Cómo saber si está “correcto”

1. **Sin excepciones**: las celdas terminan sin `Traceback`.
2. **Lossless**: `RMSE = 0.00` en Huffman, CBAHC, CBAAC, PNG, PNM, TIFF, zlib.
3. **Lossy**: `RMSE > 0`; al aumentar QSS baja el bpp y sube el RMSE.
4. **Imagen**: `decoded.png` se parece al original; a más compresión, más
   bloqueo/borrosidad.
5. **Secuencia**: los `decoded_NNNN.png` existen para todos los frames.

## Errores esperables (no son fallos del entorno)

- `2D-LBT` con pocas épocas da RMSE muy alto (los resultados buenos están en
  `04_spatial_transforms.md` con 1000 épocas).
- QSS 16 en 2D-DCT desborda índices `uint8`; las curvas válidas usan QSS ≥ 32.
- Si ejecutas varios notebooks seguidos, `C:\tmp\encoded*` y `decoded.png` se
  sobrescriben; limpia entre uno y otro si quieres comparar.
- `magick`, `ffmpeg` y `ffplay` no están instalados: los notebooks ya se
  adaptaron para no necesitarlos.
