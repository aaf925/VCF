# Sesión 1 - Entropy Coding

## Objetivo

Estudiar la codificación de entropía y mejorar el modelo de contexto de
`CBAHC.py` y `CBAAC.py`, que hasta ahora usaba los N símbolos anteriores en
orden de raster (contexto lineal).

## Teoría cubierta

- Entropía e información.
- Codificadores por símbolo (Huffman, aritmético) y por cadena (RLE, LZW, zlib).
- Huffman: códigos prefijo, árbol, `l(c) = ceil(I(s))`.
- Aritmético: `l(c) = I(s)`, óptimo incluso con alfabetos pequeños.
- PNG y TIFF como formatos que incorporan la etapa de entropía.

## Implementación realizada (commit 6298ec3)

Se sustituye el contexto lineal por un contexto 2D causal:

- Orden 1: `W` (izquierda).
- Orden 2: `W`, `N` (arriba).
- Orden 3: `W`, `N`, `NW` (arriba-izquierda).
- Orden 4: se añade `NWW`, según el diagrama ideal del curso.
- Órdenes mayores: expansión causal por filas.
- Bordes: valor centinela `PAD = 256`.
- Si la imagen no es 2D (p. ej. RGB), se conserva el contexto lineal.

Codificador y decodificador construyen el contexto con la misma regla: el
primero usa los píxeles originales y el segundo los ya reconstruidos, que
coinciden porque el códec es lossless.

## Línea base (vacas.png, 256x256, gris)

| Códec | Orden | bits/píxel | RMSE | enc/dec |
|---|---|---|---|---|
| PNG (original) | - | 7.37 | 0.00 | - |
| Huffman estático | - | 7.74 | 0.00 | 3.6 s / 2.6 s |
| CBAHC lineal | 0 | 7.47 | 0.00 | 95 s / 42 s |
| CBAHC lineal | 1 | 7.14 | 0.00 | 96 s / 37 s |
| CBAAC lineal | 0 | 7.36 | 0.00 | 5 s / 3 s |
| CBAAC lineal | 1 | 7.04 | 0.00 | 3 s / 3 s |

## Resultados con contexto 2D (vacas.png, 256x256, gris)

| Códec | Orden | bits/píxel | RMSE |
|---|---|---|---|
| CBAHC 2D | 1 | 7.14 | 0.00 |
| CBAAC 2D | 0 | 7.36 | 0.00 |
| CBAAC 2D | 1 | 7.04 | 0.00 |
| CBAAC 2D | 2 | 7.84 | 0.00 |
| CBAAC lineal (referencia) | 2 | 7.85 | 0.00 |

## Resultados en 512x512 (pajarillo, gris)

| Códec | Orden | bits/píxel |
|---|---|---|
| CBAAC 2D | 1 | 3.34 |
| CBAAC lineal | 1 | 3.34 |
| CBAAC 2D | 2 | 3.64 |
| CBAAC lineal | 2 | 3.64 |

## Órdenes 3 y 4 (crop 64x64, pajarillo gris)

Para validar el contexto ideal de órdenes altos se usó un recorte 64x64:

| Códec | Orden | bits/píxel | RMSE |
|---|---|---|---|
| CBAAC 2D | 3 | 2.71 | 0.00 |
| CBAAC 2D | 4 | 3.06 | 0.00 |
| CBAHC 2D | 3 | 2.95 | 0.00 |
| CBAHC 2D | 4 | 3.31 | 0.00 |

La implementación soporta órdenes arbitrarios; los órdenes 3 y 4 son
lossless (RMSE 0), aunque la tasa empeora por la dilución de contextos.

## Observaciones

- La implementación 2D es correcta: todos los decode dan `RMSE = 0`.
- A igual orden, el bpp queda prácticamente igual que con el contexto lineal.
- Con orden 2 el número de contextos crece hasta ~256^2; como el modelo
  adaptativo parte de una distribución uniforme por contexto, la mayoría de
  contextos se ven pocas veces y el modelo se diluye (8 bits/símbolo al inicio).
  Por eso orden 2 empeora frente a orden 1 en estas imágenes.
- Para que órdenes altos aporten ganancia haría falta un modelo con escape o
  backoff a un contexto de orden inferior, fuera del alcance del To-Do original.

## Comandos usados

```bash
cd /c/Users/aavil/Repositorios/VCF/src
rm -f /c/tmp/encoded* /c/tmp/decoded*
python CBAAC.py encode --order 1
python CBAAC.py decode --order 1
python RDE.py

python CBAHC.py encode --order 1
python CBAHC.py decode
python RDE.py
```
