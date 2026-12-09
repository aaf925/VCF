# Sesión 2 - Quantization

## Objetivo

Estudiar la cuantización (escalar/vectorial, uniforme/no uniforme,
estática/adaptativa) y medir su efecto rate/distortion en VCF.

La página del curso no incluye un apartado To-Do para esta sesión; este informe
recoge los experimentos de los notebooks `deadzone`, `LloydMax`, `VQ` y
`color-VQ`.

## Teoría cubierta

- Cuantización como proceso irreversible cuando `|A| > |B|`.
- Cuantizadores escalares vs vectoriales.
- Uniformes vs no uniformes (deadzone, Lloyd-Max).
- Estáticos vs adaptativos (Jayant).
- Deadzone: paso de cuantización potencia de dos, descarte de bits, eliminación
  de ruido de baja amplitud.
- Lloyd-Max: intervalos más densos donde la probabilidad es mayor; el decoder
  necesita el histograma/centroides.
- VQ espacial: bloques similares representados por centroides.
- VQ de color: se cuantizan vectores RGB completos.
- Filtros de reconstrucción (`gaussian_blur`, `NLM`, `BM3D`) para aumentar la SNR
  percibida eliminando ruido de cuantización en altas frecuencias.

## Imagen de medida

`pajarillo_512x512.png`, 512x512, RGB (la imagen por defecto de los notebooks).

## Resultados (rate/distortion)

| Cuantizador | Parámetros | bits/píxel | RMSE |
|---|---|---|---|
| Deadzone | q = 32 | 1.80 | 17.95 |
| Deadzone | q = 64 | 1.20 | 38.41 |
| Deadzone | q = 64 + gaussian_blur s = 5 | 1.20 | 38.27 |
| Lloyd-Max | q = 32 | 1.81 | 7.30 |
| Lloyd-Max | q = 64 | 1.24 | 14.41 |
| VQ espacial | bloque 4, 256 clusters | 1.55 | 8.54 |
| VQ espacial | bloque 8, 32 clusters | 0.76 | 13.10 |
| VQ de color | 32 clusters | 1.57 | 5.16 |
| VQ de color | 16 clusters | 1.14 | 7.11 |

## Resultados extra (vacas.png, 256x256, gris, deadzone)

| Parámetros | bits/píxel | RMSE |
|---|---|---|
| q = 1 | 7.31 | 0.00 |
| q = 32 | 2.19 | 17.95 |
| q = 64 | 1.38 | 38.28 |
| q = 128 | 0.87 | 75.19 |

## Observaciones

- A tasa parecida, Lloyd-Max distorsiona mucho menos que deadzone
  (RMSE 7.30 vs 17.95 a ~1.8 bpp): al adaptar los intervalos al histograma,
  concentra los niveles donde hay más muestras.
- El VQ de color es el más eficiente en distorsión a baja tasa
  (RMSE 5.16 a 1.57 bpp), porque explota la correlación entre componentes RGB.
- El VQ espacial con bloques de 8 y solo 32 clusters baja a 0.76 bpp con
  RMSE 13.10: mucha compresión, pero aparece el artefacto de bloque.
- El filtro gaussiano apenas cambia el RMSE global en esta imagen; su efecto es
  más perceptual (suaviza el ruido de cuantización).

## Incidencias encontradas (Windows)

- `VQ.py` asume imagen 3D: con una imagen en gris lanza
  `IndexError: tuple index out of range` en `img.shape[2]`. Funciona con RGB.
- `LloydMax.py` con imagen en gris falla al guardar la salida en Windows:
  `Can't write images with one color channel` (shape `(H, W, 1)`). Con RGB
  funciona correctamente.
- `LloydMax.py` genera varios ficheros `encoded*` (`encoded.tif`,
  `encoded_centroids_0.gz`, `encoded_params.txt`); hay que pasar
  `RDE.py -c /tmp/encoded.tif` para que no falle.

## Comandos usados

```bash
cd /c/Users/aavil/Repositorios/VCF/src

# Deadzone
rm -f /c/tmp/encoded* /c/tmp/decoded*
python deadzone.py encode -q 32
python deadzone.py decode -q 32
python RDE.py -c /c/tmp/encoded.tif

# Lloyd-Max
python LloydMax.py encode -q 32
python LloydMax.py decode -q 32
python RDE.py -c /c/tmp/encoded.tif

# VQ espacial
python VQ.py encode -b 4 -q 256
python VQ.py decode -b 4 -q 256

# VQ de color
python color-VQ.py encode -q 32
python color-VQ.py decode -q 32
```
