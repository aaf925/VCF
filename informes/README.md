# Informes de Sistemas Multimedia

Documentación de las sesiones del curso sobre VCF. Cada informe recoge:

- Qué se ha estudiado (teoría).
- Qué se ha ejecutado (comandos reales).
- Resultados medidos (bits/píxel, RMSE, tiempos).
- Observaciones e incidencias.

## Índice

| Sesión | Tema | Informe |
|---|---|---|
| 0 | Working Environment | [00_entorno.md](00_entorno.md) |
| 1 | Entropy Coding | [01_entropy_coding.md](01_entropy_coding.md) |
| 2 | Quantization | [02_quantization.md](02_quantization.md) |
| 3 | Color Transforms | [03_color_transforms.md](03_color_transforms.md) |
| 4 | Spatial Transforms | [04_spatial_transforms.md](04_spatial_transforms.md) |
| 5 | Temporal Transforms | [05_temporal_transforms.md](05_temporal_transforms.md) |
| 6 | Code-stream Scalability | [06_data_scalability.md](06_data_scalability.md) |
| 7 | Perceptual Coding | [07_perceptual_coding.md](07_perceptual_coding.md) |
| 8 | Standards | [08_standards.md](08_standards.md) |

## Entorno de medida

- Windows 11, Git Bash.
- Python 3.12.3.
- Entorno virtual: `C:\Users\aavil\envs\VCF`.
- Repositorio: `C:\Users\aavil\Repositorios\VCF` (fork `aaf925/VCF`).
- En Windows, `/tmp` se resuelve como `C:\tmp`.
- Fecha de las medidas: 2026-12-09.

## Comandos base

```bash
source /c/Users/aavil/envs/VCF/Scripts/activate
cd /c/Users/aavil/Repositorios/VCF/src
```

Las imágenes de ejemplo se descargan a `C:\tmp\original.png`:

```bash
curl -sS -o /c/tmp/original.png https://www.hpca.ual.es/~vruiz/images/vacas.png
curl -sS -o /c/tmp/original.png https://www.hpca.ual.es/~vruiz/images/pajarillo_512x512.png
```

Las métricas se obtienen con `RDE.py` (rate/distortion):

```bash
python RDE.py                      # un único fichero /tmp/encoded*
python RDE.py -c /tmp/encoded.tif  # cuando hay varios encoded*
```
