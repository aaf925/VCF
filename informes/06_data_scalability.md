# Sesión 6 - Code-stream Scalability

## Objetivo

Entender qué es la escalabilidad de un code-stream (temporal, espacial y de
calidad), cómo se consigue y qué compromiso introduce en eficiencia RD.
La página del curso no incluye To-Do para esta sesión.

## Teoría cubierta

- Un code-stream es escalable si permite decodificarlo parcialmente.
- Escalabilidad **temporal** (vídeo): GOPs decodificables de forma
  independiente y escalabilidad diádica con MCTF.
- Escalabilidad **espacial** (imagen): pirámide laplaciana (LPT) y DWT. La DWT
  evita la redundancia de la LPT y es la base de JPEG 2000.
- Escalabilidad espacial en vídeo: MC sobre los niveles de una pirámide
  laplaciana (la DWT no es invariante a desplazamientos).
- Escalabilidad de **calidad**: decodificación progresiva por coeficientes o
  bit-planes (JPEG con DCT, JPEG 2000 con DWT y capas de calidad).
- Simulcast vs streaming adaptativo (DASH) vs escalabilidad: son técnicas
  distintas (transmisión vs codificación).
- La escalabilidad implica cierta pérdida de eficiencia RD.

## Demostración: pirámide espacial con la 2D-DWT de VCF

Se codificó `pajarillo_512x512.png` con `2D-DWT.py` (5 niveles). Las subbandas
generadas tienen estas dimensiones:

| Subbanda | Tamaño |
|---|---|
| `LL_5` | 16 x 16 |
| `LH_5`, `HL_5`, `HH_5` | 16 x 16 |
| `HH_1` | 256 x 256 |

Interpretación:

- `LL_5` es una versión de la imagen a 1/32 de resolución (16x16): sería la
  base de una representación espacialmente escalable.
- Las subbandas de detalle (`LH`, `HL`, `HH`) de cada nivel refinan la imagen
  hasta 256x256, 128x128, ... según el nivel.
- Un decodificador escalable podría reconstruir primero `LL_5` y añadir
  niveles de detalle según el ancho de banda disponible.

VCF genera la estructura multirresolución, pero **no implementa** la
decodificación parcial: `2D-DWT.py decode` usa todas las subbandas. La
escalabilidad espacial está, por tanto, en la representación, no en el códec.

## Escalabilidad de calidad: evidencia RD

Usando deadzone sobre `vacas.png` (256x256, gris), cada QSS produce un punto RD
distinto que podría corresponder a una capa de calidad:

| QSS | bits/píxel | RMSE |
|---|---|---|
| 1 | 7.31 | 0.00 |
| 32 | 2.19 | 17.95 |
| 64 | 1.38 | 38.28 |
| 128 | 0.87 | 75.19 |

Un code-stream con capas de calidad ordenaría estos puntos de menor a mayor
calidad: el receptor decodifica hasta la capa que le permita su ancho de banda.

## Escalabilidad temporal

De la sesión 5: `III` (todos los frames I) es el caso de máxima escalabilidad
temporal (cada frame es un punto de acceso) y peor eficiencia. Un GOP con
frames P reduce la tasa pero limita el acceso aleatorio y propaga errores hasta
el siguiente I.

## Observaciones

- La escalabilidad es una propiedad del formato del code-stream, no solo de la
  transformada: hace falta señalizar capas/subconjuntos y un decodificador que
  los use.
- La DWT es la base natural de la escalabilidad espacial y de calidad
  (JPEG 2000); la DCT permite decodificación progresiva más limitada (JPEG).
- El coste de la escalabilidad es una menor eficiencia RD frente a un
  code-stream no escalable al mismo nivel de calidad.

## Comandos usados

```bash
cd /c/Users/aavil/Repositorios/VCF/src
python 2D-DWT.py encode
python - <<'PY'
import glob, os
from PIL import Image
for p in sorted(glob.glob(r"C:/tmp/encoded_*_5.tif")):
    print(os.path.basename(p), Image.open(p).size)
PY
```
