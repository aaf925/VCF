# Sesión 8 - Image and Video Coding Standards

## Objetivo

Entender qué definen los estándares de codificación y comprobar cuáles están
implementados en FFmpeg, con un ejemplo de uso (To-Do de la sesión).

## Teoría cubierta

- Los estándares definen el **formato del code-stream** y cómo decodificarlo;
  el codificador queda en gran medida abierto (solo se sugieren herramientas).
- La tabla comparativa del curso recorre la evolución: video analógico, H.120,
  Digital Video, GIF, JPEG, Motion JPEG, MPEG-1/2, DV, H.263, PNG, MPEG-4
  Visual, JPEG 2000, Motion JPEG 2000, H.264/AVC, Theora, VC-1, ProRes,
  JPEG XR, WebP, HEVC, BPG, AV1 y VVC.
- Conceptos comunes: pipeline (color + MC + DCT/DWT + SQ + entropía), tasa,
  resolución, escalabilidad (T/S/Q), lossless, patentes.

## Comprobación en FFmpeg

No hay binario `ffmpeg` en el PATH, pero **PyAV** enlaza las librerías de
FFmpeg (`libavcodec 63.1.102`, `libavformat 63.1.102`, PyAV 19.0.2), así que se
puede comprobar la disponibilidad real de códecs desde Python.

### Códecs de la tabla del curso

Comprobación completa de la tabla (encoder / decoder):

| Estándar / códec | Encoder | Decoder |
|---|---|---|
| H.120 | no | no |
| Digital Video (PCM) | sí | sí |
| GIF | sí | sí |
| JPEG / Motion JPEG (MJPEG) | sí | sí |
| MPEG-1 Video | sí | sí |
| MPEG-2 Video | sí | sí |
| DV (dvvideo) | sí | sí |
| H.263 | sí | sí |
| PNG | sí | sí |
| MPEG-4 Visual | sí | sí |
| JPEG 2000 / Motion JPEG 2000 | sí | sí |
| H.264 / AVC | sí (libx264) | sí |
| Theora | no | sí |
| VC-1 | no | sí |
| Apple ProRes | sí | sí |
| JPEG XR | no | no |
| WebP | sí | sí |
| HEVC / H.265 | sí (libx265) | sí |
| BPG | no | no |
| AV1 | sí | sí |
| VVC / H.266 | no | sí |

Resumen: FFmpeg implementa casi toda la tabla. **No** están implementados H.120,
JPEG XR ni BPG en esta compilación; Theora, VC-1 y VVC solo tienen decoder.
El resto tiene encoder y decoder. Además están disponibles VP8/VP9 (libvpx),
DNxHD y FFV1.

### Ejemplo de uso: vídeo

Se codificaron los 8 primeros frames de `mobile` (352x288, RGB) con varios
códecs y se decodificaron para comprobar el número de frames:

| Códec | Contenedor | Tamaño | Frames decodificados |
|---|---|---|---|
| MPEG-4 Visual | mp4 | 58 220 B | 8 |
| H.264 (libx264) | mp4 | 45 854 B | 8 |
| MJPEG | avi | 162 068 B | 8 |
| MPEG-2 Video | mpg | 75 776 B | 8 |
| VP9 (libvpx-vp9) | webm | 77 912 B | 8 |
| FFV1 (lossless) | mkv | 714 541 B | 8 |

Lectura: H.264 consigue el menor tamaño para estos 8 frames; MPEG-4 y MPEG-2
quedan cerca; MJPEG es intra-only y por eso es mucho más grande; FFV1 es
lossless y, como era de esperar, el más grande de todos.

### Ejemplo de uso: imagen

| Códec | Tamaño | Tipo |
|---|---|---|
| MJPEG (JPEG) | 30 745 B | lossy |
| PNG | 207 735 B | lossless |
| JPEG 2000 | 228 554 B | lossless |

JPEG comprime mucho más porque es lossy; PNG y JPEG 2000 son sin pérdidas y
por eso ocupan más. (WebP está disponible para vídeo/contenedor, pero el
encoder de imagen `libwebp_anim` de esta compilación rechazó la configuración
usada en la prueba.)

## Observaciones

- La disponibilidad de un códec en FFmpeg no implica que sea el mejor para un
  contenido: depende de lossy/lossless, intra/inter y del contenido.
- Los códecs intra-only (MJPEG) son grandes en vídeo; los inter-frame
  (H.264/MPEG/VP9) explotan la redundancia temporal.
- FFV1 es útil como formato lossless de referencia/archivo.
- La tabla del curso se corresponde bien con lo que FFmpeg implementa hoy.

## Comandos usados

```bash
# Listar códecs disponibles (PyAV enlaza FFmpeg)
python - <<'PY'
import av
print(av.__version__, av.library_versions)
names = sorted(av.codecs_available)
for t in ["mjpeg","jpeg2000","png","gif","mpeg1video","mpeg2video","mpeg4",
          "h263","h264","hevc","vp8","vp9","av1","theora","webp","prores",
          "dnxhd","ffv1"]:
    print(t, t in names)
PY
```

Ejemplo de codificación con PyAV:

```python
import av, numpy as np
from PIL import Image
frames = [np.asarray(Image.open(rf"C:/tmp/original_{i:04d}.png").convert("RGB")) for i in range(8)]
h, w, _ = frames[0].shape
c = av.open(r"C:/tmp/standards/h264.mp4", mode="w")
st = c.add_stream("libx264", rate=25)
st.width, st.height, st.pix_fmt = w, h, "yuv420p"
for arr in frames:
    for pkt in st.encode(av.VideoFrame.from_ndarray(arr, format="rgb24")):
        c.mux(pkt)
for pkt in st.encode():
    c.mux(pkt)
c.close()
```
