# Sesión 0 - Working Environment

## Objetivo

Dejar un entorno reproducible para ejecutar y modificar VCF.

## Qué se hizo

1. Fork del repositorio `Sistemas-Multimedia/VCF` en la cuenta `aaf925`.
2. Clonado local en `C:\Users\aavil\Repositorios\VCF`.
3. Remotos configurados:
   - `origin` → `https://github.com/aaf925/VCF.git` (fork propio).
   - `upstream` → `https://github.com/Sistemas-Multimedia/VCF.git`.
4. Entorno virtual en `C:\Users\aavil\envs\VCF`.
5. Instalación de `requirements.txt` (incluidas las dependencias de GitHub:
   `information_theory`, `huffman_coding`, `DCT2D`, `color_transforms`,
   `scalar_quantization`, `DWT2D`, `arithmetic_coding`).
6. Creación de `C:\tmp` porque en Windows Python traduce `/tmp` a `C:\tmp`
   (necesario para los comandos por defecto del curso).
7. Verificación con `PNG.py` y `2D-DCT.py` (encode + decode).

## Activación

```bash
# Git Bash
source /c/Users/aavil/envs/VCF/Scripts/activate

# cmd
C:\Users\aavil\envs\VCF\Scripts\activate.bat

# PowerShell
C:\Users\aavil\envs\VCF\Scripts\Activate.ps1
```

## Verificación

- `pip check` → `No broken requirements found`.
- `PNG.py encode/decode` y `2D-DCT.py encode/decode` terminan con `RMSE = 0`.

## Pendiente / opcional

- `torch`: necesario para `2D-LBT.py` (sesión 4). No está en `requirements.txt`
  porque es muy grande.
- `ffmpeg`: necesario para ejemplos de vídeo (sesiones 5 y 8).
- `ImageMagick` (`magick`): usado por algunos notebooks; opcional.
