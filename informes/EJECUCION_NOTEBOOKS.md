# Ejecución de los notebooks

Fecha: 2026-12-10. Entorno: Windows 11, Git Bash, Python 3.12.3, venv
`C:\Users\aavil\envs\VCF`, kernel de Jupyter `vcf` (ipykernel).

Se han ejecutado **todos los notebooks ejecutables** del repositorio
(28 de 28) con **0 errores**. Los notebooks se ejecutaron en una copia
adaptada a Windows en `.notebooks_exec2/` (no se commitea para no llenar el
repo con salidas e imágenes).

## Adaptaciones para Windows

- `/tmp/` → `C:/tmp/` en todas las celdas.
- `wget` → descarga con `urllib`.
- `magick` (ImageMagick) → conversión a gris con Pillow.
- `ffmpeg`/`ffplay` → se usan los 32 frames ya extraídos en `C:/tmp` y se
  omiten las reproducciones.
- Celdas `%%bash`: Jupyter usaba WSL (`/mnt/c`); se convierten a Git Bash con
  rutas absolutas.
- `!pip install` → se omite (las dependencias ya están en el venv).
- `2D-LBT`: épocas reducidas a 10 para que termine y se omiten las celdas con
  `-p` (cuantización perceptual eliminada por el To-Do).
- Limpieza de `C:/tmp/encoded*` y `C:/tmp/decoded*` antes de cada notebook.

## Resultados

| Notebook | Estado | Errores | Última métrica |
|---|---|---|---|
| 2D-DCT | OK | 0 | RMSE 7.77 |
| 2D-DWT | OK | 0 | RMSE 13.06 |
| 2D-KLT | OK | 0 | RMSE 7.95 |
| 2D-LBT | OK | 0 | RMSE 107.19 (épocas reducidas) |
| 2D-MDCT | OK | 0 | RMSE 6.16 |
| BM3D | OK | 0 | – |
| CBAAC | OK | 0 | RMSE 0.00 |
| CBAHC | OK | 0 | RMSE 0.00 |
| color-DCT | OK | 0 | – |
| color-VQ | OK | 0 | – |
| deadzone | OK | 0 | RMSE 38.27 |
| download_default_image | OK | 0 | – |
| download_VCF | OK | 0 | – |
| gaussan_blur | OK | 0 | – |
| Huffman | OK | 0 | RMSE 0.00 |
| III | OK | 0 | RMSE 14.37 |
| LloydMax | OK | 0 | RMSE 15.06 |
| NLM | OK | 0 | – |
| no_color_transform | OK | 0 | RMSE 11.99 |
| no_filter | OK | 0 | RMSE 0.00 |
| no_spatial_transform | OK | 0 | RMSE 26.29 |
| PNG | OK | 0 | RMSE 0.00 |
| PNM | OK | 0 | RMSE 0.00 |
| TIFF | OK | 0 | RMSE 0.00 |
| VQ | OK | 0 | RMSE 13.35 |
| YCoCg | OK | 0 | RMSE 12.07 |
| YCrCb | OK | 0 | RMSE 8.70 |
| zlib | OK | 0 | – |

Notas:

- `gaussian_blur` no existe como archivo; el notebook real se llama
  `gaussan_blur.ipynb` y se ejecutó correctamente.
- Las métricas de los notebooks no tienen por qué coincidir con las de los
  informes: cada notebook usa sus propias variantes (QSS, cuantizador,
  codec de entropía, imagen).
- `2D-LBT` se ejecutó con épocas reducidas y sin las celdas de cuantización
  perceptual; los resultados oficiales de la LBT están en `04_spatial_transforms.md`.

## Notebooks no ejecutables

- `IPP_DCT.ipynb`: su código (`src/IPP_DCT.py`) fue retirado del repositorio
  en el commit `8b248c1`. Su funcionalidad está cubierta por `IPP.py`
  (informe `05_temporal_transforms.md`).
- `MCTF.ipynb`: no existe en el repositorio; el MCTF se implementó como modo
  `--mctf` de `IPP.py`.

## Evidencia local

Las copias ejecutadas (con salidas e imágenes) están en
`.notebooks_exec2/executed/` y ocupan unos 12 MB. No se commitean para no
hinchar el repositorio; el resumen de esta tabla es la evidencia commiteada.
