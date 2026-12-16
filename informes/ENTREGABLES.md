# Entregables y checklist

**Entrega principal**: `notebooks/Proyecto_SM.ipynb` (notebook único con todo
incluido, ejecutado de principio a fin con 0 errores). Incluye también
`notebooks/Mejoras_Propuestas.ipynb`, centrado en las mejoras del To-Do con
antes/después y validación.

Matriz de todo lo que pide el curso, su estado y la evidencia (archivo,
opción de línea de comandos, informe y commit).

## Matriz de To-Do

| Sesión | Lo que se pide | Estado | Evidencia |
|---|---|---|---|
| 1 | Mejorar el contexto de `CBAHC.py` (ideal 2D, órdenes 3, 4, ...) | Hecho | `CBAHC.py`; `--order`; órdenes 3/4 verificados (RMSE 0); informe 01; commit `6298ec3` |
| 1 | Mejorar el contexto de `CBAAC.py` igual | Hecho | `CBAAC.py`; `--order`; órdenes 3/4 verificados (RMSE 0); informe 01; commit `6298ec3` |
| 2 | Sin To-Do; reproducir deadzone, Lloyd-Max y VQ | Hecho | informe 02 |
| 3 | Sin To-Do; reproducir YCrCb, YCoCg y color-DCT | Hecho | informe 03 |
| 4 | LBT separable `T(X) = A X A^T` con `A` de `B x B` | Hecho | `2D-LBT.py`; informe 04; commit `3cb1bbb` |
| 4 | Mejorar la estimación de tasa del entrenamiento | Hecho | `2D-LBT.py` (entropía gaussiana en bits con QSS) |
| 4 | Eliminar la cuantización perceptual | Hecho | `2D-LBT.py` (sin `-p` ni matrices QSS) |
| 5 | Elegir I/P/B con los bits reales por bloque | Hecho | `IPP.py --block_rdo`; informe 05; commit `300e7b1` |
| 5 | ME subpíxel | Hecho | `IPP.py --mv_precision 2`; commit `2157330` |
| 5 | Procesar a nivel de frame | Hecho | `IPP.py` procesa frame a frame, sin cargar el vídeo |
| 5 | MCTF usando en el encoder las mismas referencias que el decoder | Hecho | `IPP.py --mctf`; H cuantizado en la actualización; commit `236cf1b` |
| 5 | Codec "IBP..." con más de una referencia | Hecho | `IPP.py --ibp`; commit `5a34d0a` |
| 6 | Sin To-Do; teoría y demo DWT | Hecho | informe 06 |
| 7 | Tarea 1 (5 pts): QSS distinto por subbanda de color | Hecho | `YCoCg.py`/`YCrCb.py --chroma_qss_scale`; commit `d3621c9` |
| 7 | Tarea 2 (5 pts): filtrado paso-bajo + submuestreo de croma | Hecho | `YCoCg.py`/`YCrCb.py --chroma_subsample`; commit `d3621c9` |
| 7 | Tarea 3 (3 pts): QSS mayor en HH de la 2D-DWT | Hecho | `2D-DWT.py --hh_qss_scale`; commit `d3621c9` |
| 7 | Tarea 4 (10 pts): QSS según entropía local de los MVs | Hecho | `IPP.py` (entropía local 3x3 → QSS); commit `3b03c7c` |
| 8 | Comprobar estándares en FFmpeg y poner un ejemplo | Hecho | informe 08: tabla completa (H.120/JPEG XR/BPG no; Theora/VC-1/VVC solo decoder) y ejemplos con PyAV |

Puntos de Perceptual Coding: **23/23**.

## Validaciones exigidas

| Validación | Resultado |
|---|---|
| `IPP.py -G 1` == `III.py` | 251 837 B y mismo Rate/RMSE |
| Bucle cerrado encoder/decoder | maxdiff 0 en los 8 frames |
| Secuencia estática con P-frames ≈ 0 | 0.3770 bpp totales |
| Curvas RD IPP mejores que III | Sí en QSS 32, 48 y 64 |

## Resultados principales (`mobile`, 8 frames, 352x288)

| Configuración | bpp | RMSE | J |
|---|---|---|---|
| III | 2.4851 | 14.4220 | 16.9071 |
| IPP half-pel, QSS adaptativo | 1.1340 | 14.8762 | 16.0102 |
| IPP + RDO QSS | 1.5579 | 12.5016 | 14.0595 |
| IPP + block RDO | 3.4070 | 8.9869 | 12.3939 |
| IPP + block RDO + RDO QSS | 5.3470 | 6.4782 | 11.8252 |
| IPP IBP `-G 4` | 1.3009 | 14.9904 | 16.2913 |
| IPP MCTF | 1.6298 | 15.7307 | 17.3605 |

## Cómo demostrar cada entrega

```bash
source /c/Users/aavil/envs/VCF/Scripts/activate
cd /c/Users/aavil/Repositorios/VCF/src

# Sesión 1
python CBAAC.py encode --order 1 && python CBAAC.py decode --order 1
python RDE.py

# Sesión 4
python 2D-LBT.py encode -B 8 --epochs 1000 --lr 1e-2 -q 32
python 2D-LBT.py decode -B 8
python RDE.py

# Sesión 5: -G 1 == III
python IPP.py encode -G 1 -N 8 -q 32 -e /tmp/ipp_g1
python IPP.py decode -G 1 -q 32 -e /tmp/ipp_g1 -d /tmp/ipp_g1_dec

# Sesión 5: vídeo con todas las mejoras
python IPP.py encode -G 8 -N 8 -M 16 -S 8 --mv_precision 2 -q 32 -e /tmp/imp
python IPP.py decode -G 8 -M 16 --mv_precision 2 -q 32 -e /tmp/imp -d /tmp/imd

# Sesión 5: block RDO con búsqueda de QSS
python IPP.py encode -G 8 -N 8 -M 16 -S 8 --mv_precision 2 --block_rdo --rdo_qss -q 32 -e /tmp/brd
python IPP.py decode -G 8 -M 16 --mv_precision 2 -q 32 -e /tmp/brd -d /tmp/brd_dec

# Sesión 5: IBP y MCTF
python IPP.py encode --ibp -G 4 -N 8 -M 16 -S 8 -q 32 -e /tmp/ibp
python IPP.py encode --mctf -N 8 -M 16 -S 8 -q 32 -e /tmp/mctf

# Sesión 7
python YCoCg.py encode -q 32 --chroma_qss_scale 2
python YCoCg.py encode -q 4 --chroma_subsample 2
python 2D-DWT.py encode --hh_qss_scale 2
```

## Commits clave

| Commit | Contenido |
|---|---|
| `6298ec3` | Contexto 2D en CBAHC/CBAAC |
| `3cb1bbb` | LBT separable, tasa con QSS, sin perceptual |
| `d3621c9` | QSS/submuestreo de croma y QSS de HH |
| `5c51f8a` | IPP: GOP y P con MV=0 |
| `c37be72` | IPP: ME/MC |
| `3b03c7c` | IPP: QSS adaptado al movimiento |
| `044c3a7` | IPP: RDO de QSS |
| `300e7b1` | IPP: block RDO I/P/skip |
| `5a34d0a` | IPP: IBP |
| `236cf1b` | IPP: MCTF |
| `4ceebf0` | Block RDO con zigzag y docstrings |

## Desviaciones y notas

- **Sesión 5, punto 1**: los bits reales por bloque se obtienen con **zlib**
  (codificación independiente por bloque para la decisión RDO). La página
  recomienda codificación aritmética; no se ha usado porque en estas pruebas
  zlib da mejor tasa. El stream final del block-RDO es zlib compartido por
  frame (los bloques se deciden de forma independiente).
- **Sesión 5, punto 5**: las B usan como referencias los dos anclas del GOP
  (I al inicio y P al final), que son las referencias que rodean al frame.
- Los To-Do de la página de la sesión 5 apuntan a `IPP_DCT.ipynb` y
  `MCTF.ipynb`, que **no existen** en el `main` actual. Se ha implementado
  `IPP.py` siguiendo `TODO.md`.
- Los notebooks de cuantización/color tienen variantes opcionales (PNM, PNG,
  Huffman, zlib, filtros) que no se han ejecutado todas; sí los códecs
  principales y sus curvas RD. No hay To-Do asociado.
- QSS 16 en la 2D-DCT original desborda los índices `uint8`; por eso las curvas
  RD usan QSS >= 32.

## Documentación

- Informes por sesión: `00_entorno.md` … `08_standards.md`.
- Guía de conjunto: `GUIA_PRACTICAS.md`.
- Explicación para la defensa: `EXPLICACION_PARA_DEFENSA.md` y
  `Explicacion_Proyecto_Defensa.pdf`.
- Ejecución de notebooks: `EJECUCION_NOTEBOOKS.md` (28/28, 0 errores).
- Este checklist: `ENTREGABLES.md`.
- Índice: `README.md`.
