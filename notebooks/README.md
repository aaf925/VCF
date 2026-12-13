# Notebooks del proyecto — cómo ejecutarlos

Este directorio contiene las dos entregas del proyecto:

- `Proyecto_SM.ipynb`: **todo el proyecto** (prácticas 0–8), con resultados y
  una tabla resumen final.
- `Mejoras_Propuestas.ipynb`: solo las **mejoras del To-Do** del profesor, con
  antes/después y validaciones.

Ambos están ya ejecutados con sus salidas incluidas. Para **probarlos**, sigue
estos pasos.

## 1. Requisitos

- Python 3.10 o superior y Git.
- Conexión a internet (los notebooks descargan las imágenes y el vídeo de
  ejemplo de `hpca.ual.es`).
- Windows, Linux o macOS.

## 2. Montar el entorno

```bash
git clone https://github.com/aaf925/VCF.git
cd VCF
python -m venv envs/VCF
source envs/VCF/bin/activate        # Linux/macOS
# envs\VCF\Scripts\activate.bat    # Windows cmd
# envs\VCF\Scripts\Activate.ps1    # Windows PowerShell
pip install -r requirements.txt
```

`2D-LBT` necesita **torch**, que viene comentado en `requirements.txt` por su
tamaño. Para las prácticas espaciales, instálalo (CPU es suficiente):

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

Si no lo instalas, el resto de notebooks funciona salvo la celda de LBT.

## 3. Abrir y ejecutar

Con VS Code: abre la carpeta `VCF`, entra en `notebooks/` y abre el `.ipynb`.
Con Jupyter (opcional):

```bash
pip install jupyterlab
jupyter lab
```

Ejecuta **desde la carpeta `notebooks/`** (los notebooks usan `../src`). Si usas
Jupyter, el directorio de trabajo debe ser `VCF/notebooks`.

- `Proyecto_SM.ipynb`: ejecuta todas las celdas en orden. Tarda unos minutos
  (descarga imágenes/vídeo y ejecuta los códecs).
- `Mejoras_Propuestas.ipynb`: ejecuta las celdas en orden; es más corto.

## 4. Qué debe salir

- Las celdas terminan **sin `Traceback`**.
- Al final hay una **tabla resumen** con bpp y RMSE.
- Códecs lossless (Huffman, CBAHC, CBAAC, PNG, PNM, TIFF, zlib):
  **RMSE = 0.00** y `decoded.png` idéntico al original.
- Códecs con pérdida (deadzone, Lloyd-Max, VQ, DCT, DWT, …): `RMSE > 0`; al
  subir el QSS baja el bpp y sube el RMSE.
- Vídeo: se generan `decoded_0000.png`, `decoded_0001.png`, … y se imprime
  `Rate` y `Distortion`.
- `IPP.py -G 1` debe ser idéntico a `III.py`.
- MCTF: el encoder y el decoder deben coincidir (bucle cerrado).

En Windows, `/tmp` es `C:\tmp`; el notebook lo crea solo. No hacen falta
`ffmpeg`, `magick` ni `ffplay`: se usan `urllib` y PyAV.

## 5. Guía de salidas esperadas

El PDF `../informes/Guia_Salidas_Esperadas.pdf` explica, práctica por práctica,
qué ejecutar, qué debe salir y cómo comprobarlo, con capturas. También tienes:

- `../informes/INFORME_GENERAL.md`: informe general con figuras y tablas.
- `../informes/SALIDAS_ESPERADAS.md`: versión Markdown de la guía.
- `../informes/EJECUCION_NOTEBOOKS.md`: resultado de la ejecución de los 28
  notebooks (0 errores).

## 6. Problemas frecuentes

- **`No such file ../src/...`**: estás ejecutando el notebook fuera de
  `notebooks/`. Ábrelo desde esa carpeta.
- **LBT falla con `ModuleNotFoundError: torch`**: instala torch (ver arriba).
- **Resultados raros por ficheros viejos**: limpia `C:\tmp\encoded*` y
  `C:\tmp\decoded*`; los notebooks ya lo hacen al empezar cada práctica.
- **LBT con RMSE muy alto**: es normal con pocas épocas; en el informe 04 está
  con 1000 épocas.
- **QSS 16 en 2D-DCT**: desborda índices de 8 bits; usa QSS ≥ 32.
