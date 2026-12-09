# Sesión 3 - Color Transforms

## Objetivo

Estudiar las transformadas de color (decorrelación espectral) y medir su efecto
rate/distortion en VCF. La página del curso no incluye To-Do para esta sesión;
este informe recoge los experimentos de los notebooks `YCrCb`, `YCoCg` y
`color-DCT`.

## Teoría cubierta

- Decorrelación espectral: se explota la correlación estadística entre R, G y B.
- Transformadas de color como operadores por píxel (dominio de color distinto,
  misma información).
- Luma y croma: la mayor parte de la energía se concentra en Y; el sistema
  visual es menos sensible a la resolución espacial del croma.
- Beneficios: concentración de energía (menor entropía, mayor rango dinámico) y
  análisis perceptual luma/croma.
- Cuantización escalar en el dominio color: si la transformada es ortogonal, el
  ruido es aditivo y el criterio RD óptimo es usar el mismo `lambda` en todas
  las subbandas (`ΔY = ΔU = ΔV`).
- Transformadas usadas: YCrCb (JPEG/H.264), YCoCg (JPEG XR) y DCT sobre color.

## Imagen de medida

`pajarillo_512x512.png`, 512x512, RGB.

## Resultados

### Deadzone

| Transformada | QSS | bits/píxel | RMSE |
|---|---|---|---|
| Ninguna (RGB) | 32 | 1.80 | 17.95 |
| YCrCb | 32 | 1.36 | 36.62 |
| YCoCg | 32 | 1.16 | 26.29 |
| color-DCT | 16 | 3.09 | 9.63 |

### Lloyd-Max

| Transformada | QSS | bits/píxel | RMSE |
|---|---|---|---|
| Ninguna (RGB) | 32 | 1.81 | 7.30 |
| YCrCb | 32 | 1.37 | 9.61 |
| YCoCg | 32 | 1.41 | 9.60 |
| color-DCT | 16 | 3.23 | 4.10 |

### VQ

| Transformada | Parámetros | bits/píxel | RMSE |
|---|---|---|---|
| YCrCb | 32 clusters | 0.39 | 11.37 |
| YCoCg | 32 clusters | 0.39 | 11.38 |
| color-DCT | bloque 8, 32 clusters | 0.74 | 12.98 |
| color-DCT | bloque 8, 32 clusters + gaussian_blur s=5 | 0.71 | 13.59 |

## Observaciones

- Con deadzone y el mismo QSS, las transformadas de color bajan la tasa pero
  aumentan bastante el RMSE; el ruido de cuantización se reparte entre luma y
  croma, y aquí no se está aplicando un QSS distinto por subbanda.
- Con Lloyd-Max, YCrCb y YCoCg quedan prácticamente empatadas (~1.4 bpp,
  RMSE ~9.6), y mejoran claramente el RMSE de deadzone en el dominio color.
- El color-DCT es el que menor distorsión consigue (RMSE 4.10 con Lloyd-Max a
  3.23 bpp), a costa de una tasa mayor: concentra la energía en menos
  coeficientes, pero aquí no se explota todavía un QSS por coeficiente.
- El VQ sobre el dominio de color es el más agresivo en tasa (0.39 bpp con 32
  clusters) y mantiene el RMSE cerca de 11; YCrCb y YCoCg dan resultados casi
  idénticos.
- El desenfoque posterior apenas cambia el RMSE global; su utilidad es
  perceptual (suaviza el ruido de cuantización).

## Comandos usados

```bash
cd /c/Users/aavil/Repositorios/VCF/src

# Deadzone
rm -f /c/tmp/encoded* /c/tmp/decoded*
python YCrCb.py encode -q 32
python YCrCb.py decode -q 32
python RDE.py -c /c/tmp/encoded.tif

# Lloyd-Max
python YCoCg.py encode -a LloydMax -q 32 -m -128 -n 127
python YCoCg.py decode -a LloydMax -q 32 -m -128 -n 127

# VQ
python color-DCT.py encode -a VQ -b 8 -q 32
python color-DCT.py decode -a VQ -b 8 -q 32 -f gaussian_blur -s 5
```

Nota: `YCrCb.py` y `YCoCg.py` con Lloyd-Max también generan
`encoded_centroids_*.gz`, por lo que `RDE.py` se invoca con
`-c /tmp/encoded.tif`.
