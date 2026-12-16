# Informes de Sistemas Multimedia

Documentación de las sesiones del curso sobre VCF. Cada informe recoge:

- Qué se ha estudiado (teoría).
- Qué se ha ejecutado (comandos reales).
- Resultados medidos (bits/píxel, RMSE, tiempos).
- Observaciones e incidencias.

> **Informe general con capturas y comparaciones**:
> [INFORME_GENERAL.md](INFORME_GENERAL.md). Explica el proyecto, qué ejecutar,
> qué debe salir y las comparaciones con figuras.
>
> **Notebook del proyecto (todo incluido)**:
> [../notebooks/Proyecto_SM.ipynb](../notebooks/Proyecto_SM.ipynb). Ejecutado de
> principio a fin con 0 errores.
>
> **Notebook de mejoras propuestas**:
> [../notebooks/Mejoras_Propuestas.ipynb](../notebooks/Mejoras_Propuestas.ipynb).
> Cada mejora del To-Do con antes/después y validación, ejecutado con 0 errores.
>
> **Guía PDF de ejecución y salidas esperadas**:
> [Guia_Salidas_Esperadas.pdf](Guia_Salidas_Esperadas.pdf). Para compañeros:
> qué ejecutar, qué debe salir y capturas.
>
> **Explicación para la defensa (Markdown y PDF)**:
> [EXPLICACION_PARA_DEFENSA.md](EXPLICACION_PARA_DEFENSA.md) y
> [Explicacion_Proyecto_Defensa.pdf](Explicacion_Proyecto_Defensa.pdf).
> Conceptos, esquemas, guion, preguntas probables y glosario para enseñar y
> defender el proyecto ante el profesor.
>
> **Instrucciones para compartir**:
> [../notebooks/README.md](../notebooks/README.md).
>
> **Guía de conjunto**: [GUIA_PRACTICAS.md](GUIA_PRACTICAS.md) explica cada
> práctica, qué se pide, qué se implementó y cómo reproducirla.
>
> **Checklist de entregables**: [ENTREGABLES.md](ENTREGABLES.md) resume cada
> To-Do, su estado y la evidencia.
>
> **Ejecución de notebooks**: [EJECUCION_NOTEBOOKS.md](EJECUCION_NOTEBOOKS.md)
> (28/28 notebooks ejecutables, 0 errores).
>
> **Salidas esperadas y visualización**: [SALIDAS_ESPERADAS.md](SALIDAS_ESPERADAS.md).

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

## Estado del proyecto

### Cambios de código

| Sesión | Archivos | Qué se implementó |
|---|---|---|
| 1 | `CBAHC.py`, `CBAAC.py` | Contexto 2D causal (W, N, NW, ...) en Huffman/aritmético adaptativo |
| 4 | `2D-LBT.py` | LBT separable (`A X A^T`), tasa dependiente del QSS, sin cuantización perceptual |
| 5 | `IPP.py` | Codec de vídeo: GOP, ME/MC, subpíxel, bucle cerrado, skip, RDO de QSS, block RDO e IBP |
| 7 | `YCoCg.py`, `YCrCb.py`, `2D-DWT.py`, `IPP.py` | QSS de croma, submuestreo de croma, QSS de HH y QSS adaptado al movimiento |

### `IPP.py` (resumen)

- I-frames con el pipeline 2D de VCF; P/B con predicción y residuo.
- ME/MC por bloques con búsqueda completa y precisión entera o 1/2 píxel.
- Bucle cerrado (encoder y decoder usan las mismas referencias).
- Modo skip, RDO de QSS con bits reales, block RDO I/P/skip y estructura IBP.
- `-G 1` reproduce `III.py` exactamente.

Mejores resultados en `mobile` (8 frames, 352x288):

| Configuración | bpp | RMSE | J |
|---|---|---|---|
| III | 2.4851 | 14.4220 | 16.9071 |
| IPP half-pel | 1.1340 | 14.8762 | 16.0102 |
| IPP RDO QSS | 1.5579 | 12.5016 | 14.0595 |
| IPP block RDO | 3.4070 | 8.9869 | 12.3939 |
| IPP block RDO + RDO QSS | 5.3470 | 6.4782 | 11.8252 |
| IPP IBP `-G 4` | 1.3009 | 14.9904 | 16.2913 |
| IPP MCTF | 1.6298 | 15.7307 | 17.3605 |

Validaciones: `-G 1 == III`, bucle cerrado bit-exacto, secuencia estática casi
a tasa cero y curvas RD mejores que III. To-Do de vídeo completo (GOP, ME/MC,
subpíxel, frame-level, skip, RDO de QSS, block RDO, IBP y MCTF).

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
