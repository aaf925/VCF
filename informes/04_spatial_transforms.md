# Sesión 4 - Spatial Transforms

## Objetivo

Estudiar las transformadas espaciales (DCT, MDCT, KLT, DWT y LBT) y realizar
las tres tareas (To-Do) de `2D-LBT.py`:

1. Hacer la LBT separable: `T(X) = A X A^T`, con `A` de tamaño `B x B`.
2. Mejorar la estimación de la tasa usada en el entrenamiento.
3. Eliminar la cuantización perceptual.

## Teoría cubierta

- Decorrelación espacial y concentración de energía.
- Transformadas por bloques y por imágenes; tiles vs bloques.
- Linealidad, ortogonalidad, simetría, biortogonalidad, ortonormalidad y
  separabilidad.
- DCT (ortonormal, separable), MDCT (solapamiento para evitar bloque),
  KLT (óptima para fuentes gaussianas, no separable, dependiente de la señal),
  DWT (multirresolución, soporte local) y LBT (transformada aprendida).
- Cuantización escalar y RDO en el dominio transformado.

## Tareas implementadas en `2D-LBT.py`

### 1. LBT separable

Antes el modelo era un autoencoder denso:

- encoder: `Linear(B^2, B^2)`
- decoder: `Linear(B^2, B^2)`
- lado del decodificador: `B^2 x B^2` pesos.

Ahora se aprenden dos matrices `B x B`:

- análisis: `Y = A X A^T`
- síntesis: `X_hat = C Y C^T`

El decodificador solo recibe `C` (`B x B`), por lo que la información lateral
baja de `B^2 x B^2` a `B x B` (para `B=8`, de 16 KB a 256 B).

### 2. Estimación de tasa

Antes:

```python
variances = var(y)
R = mean(log(variances))
```

Ahora se usa la entropía diferencial gaussiana en bits y dependiente del QSS:

```python
variances = var(y, dim=0)
R = mean(clamp(0.5 * log2(2*pi*e*variances / QSS^2), min=0))
```

Esto es más preciso porque:

- está en bits (log2), no en nats;
- tiene en cuenta el paso de cuantización real (`QSS`);
- estima una tasa por posición de coeficiente dentro del bloque.

### 3. Cuantización perceptual eliminada

Se han eliminado:

- la opción `-p/--perceptual_quantization`;
- las matrices QSS de luma/croma (`Y_QSSs`, `C_QSSs`) y su reescalado con OpenCV;
- los métodos `perceptual_quantize_decom` / `perceptual_dequantize_decom`.

Las matrices QSS son específicas de la 2D-DCT y no tenían sentido en la LBT.

## Imagen de medida

`pajarillo_512x512.png`, 512x512, RGB. Parámetros por defecto de cada códec
(bloque 8, QSS 32, YCoCg, deadzone, TIFF) salvo donde se indique.

## Resultados

| Transformada | Configuración | bits/píxel | RMSE |
|---|---|---|---|
| 2D-DCT | bloque 8, QSS 32 | 0.55 | 7.76 |
| 2D-DWT | 5 niveles, QSS 32 | 0.58 | 7.46 |
| 2D-KLT | bloque 8, QSS 32 | 1.93 | 7.95 |
| 2D-MDCT | bloque 8, QSS 32 | 0.55 | 7.58 |
| 2D-LBT separable | bloque 8, 1000 épocas, lr 1e-2, QSS 32 | 1.38 | 22.39 |
| 2D-LBT separable | bloque 16, 200 épocas, lr 1e-2, QSS 32 | 0.91 | 23.45 |
| 2D-LBT original (referencia) | bloque 8, 50 épocas, lr 1e-2, QSS 32 | 1.41 | 20.51 |

Nota: el rate incluye la información lateral (matriz de síntesis y forma).

## Observaciones

- DCT, DWT y MDCT quedan muy cerca en RD a ~0.55 bpp y RMSE ~7.5-7.8.
  La DWT es la que menor RMSE consigue en esta prueba.
- La KLT consigue un RMSE parecido, pero su matriz depende de la señal y hay
  que transmitirla: 45.9 KB de información lateral, lo que sube el rate a
  1.93 bpp. Es el coste típico de la KLT.
- La LBT separable reduce mucho el side info (de `B^2 x B^2` a `B x B`), pero
  su RD es peor que DCT/DWT/MDCT. Con 50 épocas daba 0.81 bpp y RMSE 24.95;
  con 1000 épocas converge a 1.38 bpp y RMSE 22.39.
- Frente a la LBT original (no separable), la separable obtiene un rate total
  similar (1.38 vs 1.41 bpp) con mucha menos información lateral, aunque algo
  más de distorsión (22.39 vs 20.51).
- La LBT aprendida no está restringida a ser ortonormal, así que puede
  desequilibrar la escala de los coeficientes y amplificar el ruido de
  cuantización. Una mejora natural (fuera del To-Do) sería ortonormalizar `A`
  o añadir una penalización de condicionamiento.
- La estimación de tasa nueva ya depende del QSS y se expresa en bits; con
  `-L` se puede dar más peso al rate para explorar el compromiso RD.

## Incidencias

- `torch` no estaba instalado; se instaló la versión CPU
  (`pip install torch --index-url https://download.pytorch.org/whl/cpu`).
- El decodificador de `2D-LBT` necesita el mismo `-B` que el codificador,
  porque el tamaño de bloque no se guarda en la cabecera.
- RDE debe incluir los ficheros laterales (`encoded.weights.pth`,
  `encoded_shape.bin`); con las rutas por defecto ya los suma.

## Comandos usados

```bash
cd /c/Users/aavil/Repositorios/VCF/src

# Transformadas clásicas
python 2D-DCT.py encode  && python 2D-DCT.py decode  && python RDE.py
python 2D-DWT.py encode  && python 2D-DWT.py decode  && python RDE.py
python 2D-KLT.py encode  && python 2D-KLT.py decode  && python RDE.py
python 2D-MDCT.py encode && python 2D-MDCT.py decode && python RDE.py

# LBT separable
python 2D-LBT.py encode -B 8 --epochs 1000 --lr 1e-2 -q 32
python 2D-LBT.py decode -B 8
python RDE.py
```
