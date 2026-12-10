'''IPP coding: motion-compensated hybrid video codec for VCF.

The sequence is divided in GOPs of -G frames. The first frame of each GOP is
an I-frame, encoded with the 2D pipeline selected by -T, -t, -a, -f and -c
(as III.py). The rest are P-frames predicted (closed loop) from the previous
reconstructed frame, with block motion estimation (-M, -S).

Additional modes:
- --mv_precision 1|2: integer or half-pixel motion vectors.
- --skip_threshold: per-block skip mode.
- --rdo_qss: choose the QSS of each P-frame with the actual code-stream size.
- --block_rdo: per-block I/P/skip decision with independent coding and actual
  bits.
- --ibp: I + bidirectional B + P GOP structure.
- --mctf: motion-compensated temporal filtering (Haar lifting).
- --enc_recon: save the reconstructed frames of the encoder (validation).

-G 1 reproduces III.py exactly.

Files (default prefixes, see -o, -e and -d):

  encode: /tmp/original_NNNN.png -> /tmp/encoded_NNNN* (frame code-streams)
          -> /tmp/encoded_IPP.txt (manifest)

  decode: /tmp/encoded_NNNN* -> /tmp/decoded_NNNN.png
'''

import sys
import os
import glob
import math
import zlib
import tempfile
import shutil
import logging
import numpy as np
import cv2
from scipy.fft import dctn, idctn
import main
import parser
import video_coding as EVC
import importlib
import imageio.v3 as iio
from imageio.v3 import imwrite

DEFAULT_ORIGINAL_PREFIX = EVC.ORIGINAL_PREFIX
FRAME_DIGITS = EVC.FRAME_DIGITS

parser.parser_encode.add_argument("-T", "--transform", type=str,
    help=f"2D-transform (default: {EVC.DEFAULT_TRANSFORM})",
    default=EVC.DEFAULT_TRANSFORM)
parser.parser_encode.add_argument("-N", "--number_of_frames", type=parser.int_or_str, help="Number of frames to encode (default: all the frames of the input sequence)", default=None)
parser.parser_encode.add_argument("-G", "--GOP_size", type=parser.int_or_str, help="GOP size (default: 10)", default=10)
parser.parser_encode.add_argument("-M", "--block_size", type=parser.int_or_str, help="Motion block size (default: 16)", default=16)
parser.parser_encode.add_argument("-S", "--search_range", type=parser.int_or_str, help="Motion search range (default: 8)", default=8)
parser.parser_encode.add_argument("--mv_precision", type=int, choices=(1, 2), help="MV precision: 1 = integer, 2 = half-pixel (default: 2)", default=2)
parser.parser_encode.add_argument("--skip_threshold", type=float, help="Skip a P block if the mean absolute prediction error is <= this value (default: 0.0)", default=0.0)
parser.parser_encode.add_argument("--rdo_qss", action="store_true", help="Choose the QSS of each P-frame minimizing J = R + D with the actual code-stream size (default: disabled)", default=False)
parser.parser_encode.add_argument("--no_qss_adapt", action="store_true", help="Disable the motion-adaptive QSS and use the base QSS for every P-frame (default: disabled)", default=False)
parser.parser_encode.add_argument("--block_rdo", action="store_true", help="Code P-frames block by block (I/P/skip) with independent entropy coding and actual bits (default: disabled)", default=False)
parser.parser_encode.add_argument("--ibp", action="store_true", help="Use an IBP... GOP structure with bidirectional B-frames (default: disabled)", default=False)
parser.parser_encode.add_argument("--mctf", action="store_true", help="Use motion-compensated temporal filtering (MCTF) with Haar lifting (default: disabled)", default=False)
parser.parser_encode.add_argument("--enc_recon", type=str, help="Optional prefix to save the reconstructed frames of the encoder (validation)", default=None)

parser.parser_decode.add_argument("-T", "--transform", type=str,
    help=f"2D-transform (default: {EVC.DEFAULT_TRANSFORM})",
    default=EVC.DEFAULT_TRANSFORM)
parser.parser_decode.add_argument("-N", "--number_of_frames", type=parser.int_or_str, help=f"Number of frames to decode (default: {EVC.N_FRAMES})", default=f"{EVC.N_FRAMES}")
parser.parser_decode.add_argument("-G", "--GOP_size", type=parser.int_or_str, help="GOP size (default: 10)", default=10)
parser.parser_decode.add_argument("-M", "--block_size", type=parser.int_or_str, help="Motion block size (default: 16)", default=16)
parser.parser_decode.add_argument("-S", "--search_range", type=parser.int_or_str, help="Motion search range (default: 8)", default=8)
parser.parser_decode.add_argument("--mv_precision", type=int, choices=(1, 2), help="MV precision: 1 = integer, 2 = half-pixel (default: 2)", default=2)
parser.parser_decode.add_argument("--ibp", action="store_true", help="The code-stream uses an IBP... GOP structure (default: disabled)", default=False)
parser.parser_decode.add_argument("--mctf", action="store_true", help="The code-stream uses MCTF (default: disabled)", default=False)

args = parser.parser.parse_known_args()[0]

try:
    transform = importlib.import_module(args.transform)
except ModuleNotFoundError as e:
    if e.name == args.transform:
        print(f"Error: Could not find '{args.transform}.py' in the same directory as IPP.py")
        sys.exit(1)
    raise

parser.parser_encode.set_defaults(original=DEFAULT_ORIGINAL_PREFIX)
for action in parser.parser_encode._actions:
    if action.dest == "original":
        action.help = f"Prefix of the input sequence of PNG images (default: {DEFAULT_ORIGINAL_PREFIX}). Frame i is read from <prefix>_%%0{FRAME_DIGITS}d.png"
    elif action.dest == "encoded":
        action.help = f"Prefix of the output code-streams (default: {EVC.ENCODED_PREFIX}). Frame i is written to <prefix>_%%0{FRAME_DIGITS}d*"
for action in parser.parser_decode._actions:
    if action.dest == "encoded":
        action.help = f"Prefix of the input code-streams (default: {EVC.ENCODED_PREFIX})"
    elif action.dest == "decoded":
        action.help = f"Output images (default: {EVC.DECODED_PREFIX}.png). Frame i is written to <decoded without extension>_%%0{FRAME_DIGITS}d.png"

IPP_Error = EVC.Error

frame_name = EVC.frame_name
list_frame_files = EVC.list_frame_files
remove_frame_files = EVC.remove_frame_files
read_manifest = EVC.read_manifest
write_manifest = EVC.write_manifest

MANIFEST_REQUIRED_KEYS = ("N_frames", "height", "width", "transform", "file_extension", "GOP_size", "QSS", "mv_precision", "block_rdo", "ibp", "mctf")

def _zigzag_order(n):
    order = []
    for s in range(2 * n - 1):
        indexes = range(s + 1) if s % 2 == 0 else range(s, -1, -1)
        for i in indexes:
            j = s - i
            if i < n and j < n:
                order.append(i * n + j)
    return np.array(order, dtype=np.int32)

class CoDec(EVC.CoDec):

    def __init__(self, args):
        logging.debug("trace")
        super().__init__(args)
        for method in ("encode_fn", "decode_fn"):
            if not hasattr(transform.CoDec, method):
                raise IPP_Error(f"The 2D codec {args.transform} does not implement {method}(in_fn, out_fn), required by IPP")
        self.transform_codec = transform.CoDec(args)
        self.encoded_prefix = args.encoded
        self.manifest_fn = EVC.manifest_name(self.encoded_prefix, "IPP")
        self.GOP_size = int(getattr(args, "GOP_size", 10))
        self.block_size = int(getattr(args, "block_size", 16))
        self.search_range = int(getattr(args, "search_range", 8))
        self.enc_recon = getattr(args, "enc_recon", None)
        self.mv_precision = int(getattr(args, "mv_precision", 2))
        if self.mv_precision not in (1, 2):
            raise IPP_Error(f"The MV precision must be 1 or 2 (current value: {self.mv_precision})")
        self.skip_threshold = float(getattr(args, "skip_threshold", 0.0))
        self.rdo_qss = bool(getattr(args, "rdo_qss", False))
        self.block_rdo = bool(getattr(args, "block_rdo", False))
        self.ibp = bool(getattr(args, "ibp", False))
        self.mctf = bool(getattr(args, "mctf", False))
        if sum((self.block_rdo, self.ibp, self.mctf)) > 1:
            raise IPP_Error("--block_rdo, --ibp and --mctf are mutually exclusive")
        self.base_QSS = max(1, int(round(float(getattr(args, "QSS", 32)))))
        self.adapt_qss = (getattr(args, "quantizer", "deadzone") == "deadzone"
                          and not getattr(args, "no_qss_adapt", False))
        self.rdo_qss = self.rdo_qss and self.adapt_qss
        self.zigzag = _zigzag_order(self.block_size)
        if self.GOP_size < 1:
            raise IPP_Error(f"The GOP size (-G) must be >= 1 (current value: {self.GOP_size})")
        self.N_frames = 0

    def _pad_to_blocks(self, img, block_size):
        height, width = img.shape[:2]
        pad_h = (-height) % block_size
        pad_w = (-width) % block_size
        if pad_h == 0 and pad_w == 0:
            return img
        pad = ((0, pad_h), (0, pad_w))
        if img.ndim == 3:
            pad += ((0, 0),)
        return np.pad(img, pad, mode="edge")

    def _to_gray(self, img):
        if img.ndim == 3 and img.shape[2] >= 3:
            return cv2.cvtColor(img[..., :3], cv2.COLOR_RGB2GRAY)
        if img.ndim == 3:
            return img[..., 0]
        return img

    def _upsample2(self, img):
        height, width = img.shape[:2]
        if img.ndim == 2:
            return cv2.resize(img, (2 * width, 2 * height), interpolation=cv2.INTER_LINEAR)
        if img.shape[2] == 1:
            channel = cv2.resize(img[..., 0], (2 * width, 2 * height), interpolation=cv2.INTER_LINEAR)
            return channel[:, :, np.newaxis]
        return cv2.resize(img, (2 * width, 2 * height), interpolation=cv2.INTER_LINEAR)

    def _motion_estimate(self, current, reference, block_size, search_range, precision):
        current_gray = self._to_gray(current).astype(np.int32)
        reference_gray = self._to_gray(reference).astype(np.int32)
        height, width = current_gray.shape
        blocks_y, blocks_x = height // block_size, width // block_size
        mvs = np.zeros((blocks_y, blocks_x, 2), dtype=np.int16)
        reference_half = None
        if precision == 2:
            reference_half = cv2.resize(reference_gray.astype(np.float32),
                                        (2 * width, 2 * height), interpolation=cv2.INTER_LINEAR)
        for by in range(blocks_y):
            y0 = by * block_size
            for bx in range(blocks_x):
                x0 = bx * block_size
                block = current_gray[y0:y0 + block_size, x0:x0 + block_size]
                best_sad = None
                best = (0, 0)
                for dy in range(-search_range, search_range + 1):
                    yy = y0 + dy
                    if yy < 0 or yy + block_size > height:
                        continue
                    for dx in range(-search_range, search_range + 1):
                        xx = x0 + dx
                        if xx < 0 or xx + block_size > width:
                            continue
                        candidate = reference_gray[yy:yy + block_size, xx:xx + block_size]
                        sad = np.abs(block - candidate).sum()
                        if best_sad is None or sad < best_sad:
                            best_sad = sad
                            best = (dy, dx)
                if precision == 2:
                    best_half = (2 * best[0], 2 * best[1])
                    best_sad_half = None
                    for sy in (-1, 0, 1):
                        for sx in (-1, 0, 1):
                            dy2 = 2 * best[0] + sy
                            dx2 = 2 * best[1] + sx
                            yy = 2 * y0 + dy2
                            xx = 2 * x0 + dx2
                            if yy < 0 or yy + 2 * block_size > 2 * height:
                                continue
                            if xx < 0 or xx + 2 * block_size > 2 * width:
                                continue
                            candidate = reference_half[yy:yy + 2 * block_size:2,
                                                       xx:xx + 2 * block_size:2]
                            sad = np.abs(block - candidate).sum()
                            if best_sad_half is None or sad < best_sad_half:
                                best_sad_half = sad
                                best_half = (dy2, dx2)
                    mvs[by, bx] = best_half
                else:
                    mvs[by, bx] = best
        return mvs

    def _motion_compensate(self, reference, mvs, block_size, precision):
        height, width = reference.shape[:2]
        prediction = np.zeros_like(reference)
        reference2 = self._upsample2(reference) if precision == 2 else None
        for by in range(mvs.shape[0]):
            y0 = by * block_size
            for bx in range(mvs.shape[1]):
                x0 = bx * block_size
                dy, dx = int(mvs[by, bx, 0]), int(mvs[by, bx, 1])
                if precision == 2:
                    yy = max(0, min(2 * y0 + dy, 2 * height - 2 * block_size))
                    xx = max(0, min(2 * x0 + dx, 2 * width - 2 * block_size))
                    prediction[y0:y0 + block_size, x0:x0 + block_size] = reference2[
                        yy:yy + 2 * block_size:2, xx:xx + 2 * block_size:2]
                else:
                    prediction[y0:y0 + block_size, x0:x0 + block_size] = reference[
                        y0 + dy:y0 + dy + block_size, x0 + dx:x0 + dx + block_size]
        return prediction

    def _write_mvs(self, path, mvs):
        with open(path, "wb") as f:
            f.write(zlib.compress(mvs.astype(np.int16).tobytes()))

    def _write_modes(self, path, modes):
        with open(path, "wb") as f:
            f.write(zlib.compress(modes.astype(np.uint8).tobytes()))

    def _read_modes(self, path, blocks_y, blocks_x):
        with open(path, "rb") as f:
            data = zlib.decompress(f.read())
        return np.frombuffer(data, dtype=np.uint8).reshape(blocks_y, blocks_x)

    def _read_mvs(self, path, height, width, block_size):
        blocks_y = (height + block_size - 1) // block_size
        blocks_x = (width + block_size - 1) // block_size
        with open(path, "rb") as f:
            data = zlib.decompress(f.read())
        return np.frombuffer(data, dtype=np.int16).reshape(blocks_y, blocks_x, 2)

    def _set_qss(self, qss):
        if not self.adapt_qss:
            return
        qss = max(1, int(round(qss)))
        self.transform_codec.QSS = qss
        quantizer = getattr(self.transform_codec, "Q", None)
        if quantizer is not None and hasattr(quantizer, "Q_step"):
            quantizer.Q_step = qss

    def _motion_entropy(self, mvs):
        blocks_y, blocks_x = mvs.shape[:2]
        entropies = []
        for by in range(blocks_y):
            for bx in range(blocks_x):
                window = mvs[max(0, by - 1):min(blocks_y, by + 2),
                             max(0, bx - 1):min(blocks_x, bx + 2)].reshape(-1, 2)
                _, counts = np.unique(window, axis=0, return_counts=True)
                p = counts / counts.sum()
                entropies.append(float(-(p * np.log2(p)).sum()))
        return float(np.mean(entropies)) if entropies else 0.0

    def _qss_scale(self, motion_entropy):
        h_max = math.log2(9.0)
        return 0.5 + 1.5 * min(motion_entropy / h_max, 1.0)

    def _save_frame(self, fn, img):
        if img.ndim == 3 and img.shape[2] == 1:
            img = img[:, :, 0]
        imwrite(fn, img)

    def _block_dct(self, block):
        return dctn(block, axes=(0, 1), norm="ortho")

    def _block_idct(self, coef):
        return idctn(coef, axes=(0, 1), norm="ortho")

    def _encode_block_payload(self, residual, qss):
        coef = self._block_dct(residual.astype(np.float64))
        indexes = np.round(coef / qss).astype(np.int16)
        recon = self._block_idct(indexes.astype(np.float64) * qss)
        flat = indexes.reshape(-1, indexes.shape[2])
        zigzag = flat[self.zigzag, :].reshape(indexes.shape)
        if zigzag.size and np.max(np.abs(zigzag)) > 127:
            payload = b"\x02" + zlib.compress(zigzag.astype(np.int16).tobytes())
        else:
            payload = b"\x01" + zlib.compress(zigzag.astype(np.int8).tobytes())
        return payload, zigzag, recon

    def _block_rmse(self, a, b):
        return float(np.sqrt(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)))

    def _encode_p_frame_blocks(self, original_p, original, reference, mvs, qss, encoded_fn):
        height_p, width_p, channels = original_p.shape
        height, width = original.shape[:2]
        blocks_y = height_p // self.block_size
        blocks_x = width_p // self.block_size
        block_pixels = self.block_size * self.block_size * channels
        prediction = self._motion_compensate(reference, mvs, self.block_size, self.mv_precision)
        modes = np.zeros((blocks_y, blocks_x), dtype=np.uint8)
        chosen_indexes = np.zeros((blocks_y, blocks_x, self.block_size, self.block_size, channels), dtype=np.int16)
        recon_p = np.zeros(original_p.shape, dtype=np.float64)
        for by in range(blocks_y):
            y0 = by * self.block_size
            for bx in range(blocks_x):
                x0 = bx * self.block_size
                orig = original_p[y0:y0 + self.block_size, x0:x0 + self.block_size]
                pred = prediction[y0:y0 + self.block_size, x0:x0 + self.block_size]
                orig_f = orig.astype(np.float64)
                pred_f = pred.astype(np.float64)
                payload_p, indexes_p, rec_p = self._encode_block_payload(orig_f - pred_f, qss)
                recon_p_block = pred_f + rec_p
                j_p = (32 + 8 * len(payload_p)) / block_pixels + self._block_rmse(orig, recon_p_block)
                payload_i, indexes_i, rec_i = self._encode_block_payload(orig_f - 128.0, qss)
                recon_i_block = 128.0 + rec_i
                j_i = (32 + 8 * len(payload_i)) / block_pixels + self._block_rmse(orig, recon_i_block)
                j_skip = self._block_rmse(orig, pred)
                skip_error = np.abs(orig.astype(np.int16) - pred.astype(np.int16)).mean()
                choices = [
                    (j_p, 0, indexes_p, recon_p_block),
                    (j_i, 1, indexes_i, recon_i_block),
                ]
                if skip_error <= self.skip_threshold:
                    choices.append((j_skip, 2, np.zeros_like(indexes_p), pred))
                _, mode, indexes, block = min(choices, key=lambda item: item[0])
                modes[by, bx] = mode
                chosen_indexes[by, bx] = indexes
                recon_p[y0:y0 + self.block_size, x0:x0 + self.block_size] = block
        mvs_out = mvs.copy()
        mvs_out[modes == 1] = 0
        self._write_mvs(f"{encoded_fn}_mv.z", mvs_out)
        self._write_modes(f"{encoded_fn}_modes.z", modes)
        with open(f"{encoded_fn}_qss.txt", "w") as f:
            f.write(f"{qss}\n")
        if chosen_indexes.size and np.max(np.abs(chosen_indexes)) > 127:
            dtype_flag, payload = 2, chosen_indexes.astype(np.int16).tobytes()
        else:
            dtype_flag, payload = 1, chosen_indexes.astype(np.int8).tobytes()
        with open(f"{encoded_fn}_blocks.z", "wb") as f:
            f.write(bytes([dtype_flag]) + zlib.compress(payload))
        recon_p = np.clip(recon_p, 0, 255).astype(np.uint8)
        return recon_p[:height, :width]

    def _decode_p_frame_blocks(self, reference, height, width, encoded_fn):
        if reference.ndim == 2:
            reference = reference[:, :, np.newaxis]
        reference_p = self._pad_to_blocks(reference, self.block_size)
        height_p, width_p, channels = reference_p.shape
        blocks_y = height_p // self.block_size
        blocks_x = width_p // self.block_size
        modes = self._read_modes(f"{encoded_fn}_modes.z", blocks_y, blocks_x)
        mvs = self._read_mvs(f"{encoded_fn}_mv.z", height_p, width_p, self.block_size)
        with open(f"{encoded_fn}_qss.txt", "r") as f:
            qss = int(f.read().strip())
        prediction = self._motion_compensate(reference_p, mvs, self.block_size, self.mv_precision)
        recon_p = np.zeros(reference_p.shape, dtype=np.float64)
        with open(f"{encoded_fn}_blocks.z", "rb") as f:
            raw = f.read()
        dtype_flag = raw[0]
        dtype = np.int8 if dtype_flag == 1 else np.int16
        blocks = np.frombuffer(zlib.decompress(raw[1:]), dtype=dtype).reshape(
            blocks_y, blocks_x, self.block_size, self.block_size, channels)
        for by in range(blocks_y):
            y0 = by * self.block_size
            for bx in range(blocks_x):
                x0 = bx * self.block_size
                mode = int(modes[by, bx])
                zigzag = blocks[by, bx]
                flat = zigzag.reshape(-1, channels)
                normal = np.empty_like(flat)
                normal[self.zigzag, :] = flat
                indexes = normal.reshape(self.block_size, self.block_size, channels)
                residual = self._block_idct(indexes.astype(np.float64) * qss)
                if mode == 0:
                    recon = prediction[y0:y0 + self.block_size, x0:x0 + self.block_size] + residual
                elif mode == 1:
                    recon = 128.0 + residual
                else:
                    recon = prediction[y0:y0 + self.block_size, x0:x0 + self.block_size]
                recon_p[y0:y0 + self.block_size, x0:x0 + self.block_size] = recon
        recon_p = np.clip(recon_p, 0, 255).astype(np.uint8)
        return recon_p[:height, :width]

    def _encode_residual(self, original, prediction, encoded_fn, qss, tmpdir, tag):
        residue = original.astype(np.float64) - prediction.astype(np.float64)
        residue8 = np.clip(residue + 128, 0, 255).astype(np.uint8)
        res_in = os.path.join(tmpdir, f"res_{tag}.png")
        self._save_frame(res_in, residue8)
        self._set_qss(qss)
        self.transform_codec.encode_fn(res_in, encoded_fn)
        res_dec = os.path.join(tmpdir, f"resdec_{tag}.png")
        self.transform_codec.decode_fn(encoded_fn, res_dec)
        residue_rec = iio.imread(res_dec).astype(np.float64)
        if residue_rec.ndim == 2:
            residue_rec = residue_rec[:, :, np.newaxis]
        recon = np.clip(prediction.astype(np.float64) + (residue_rec - 128), 0, 255).astype(np.uint8)
        if recon.shape[2] == 1:
            recon = recon[:, :, 0]
        return recon

    def _decode_residual(self, encoded_fn, prediction, qss, tmpdir, tag):
        self._set_qss(qss)
        res_dec = os.path.join(tmpdir, f"resdec_{tag}.png")
        self.transform_codec.decode_fn(encoded_fn, res_dec)
        residue_rec = iio.imread(res_dec).astype(np.float64)
        if residue_rec.ndim == 2:
            residue_rec = residue_rec[:, :, np.newaxis]
        recon = np.clip(prediction.astype(np.float64) + (residue_rec - 128), 0, 255).astype(np.uint8)
        if recon.shape[2] == 1:
            recon = recon[:, :, 0]
        return recon

    def _encode_ibp(self):
        in_prefix = EVC.sequence_prefix(self.args.original)
        N = self.args.number_of_frames
        if N is not None and (not isinstance(N, int) or N <= 0):
            raise IPP_Error(f"The number of frames (-N) must be a positive integer (current value: {N})")
        out_dir = os.path.dirname(self.encoded_prefix) or "."
        if not os.path.isdir(out_dir):
            raise IPP_Error(f"Output directory {out_dir} does not exist")
        indexes = EVC.list_sequence_images(in_prefix)
        if not indexes:
            raise IPP_Error(f"No input images {frame_name(in_prefix, 0)}.png, ... found")
        N_available = next((i for i, j in enumerate(indexes) if i != j), len(indexes))
        if N is None:
            N = N_available
        elif N > N_available:
            logging.warning(f"The input sequence has only {N_available} images (requested {N})")
            N = N_available
        remove_frame_files(self.encoded_prefix)
        if os.path.exists(self.manifest_fn):
            os.remove(self.manifest_fn)
        tmpdir = tempfile.mkdtemp(prefix="ipp_ibp_")
        width = height = None
        recon = {}
        try:
            for s in range(0, N, self.GOP_size):
                e = min(s + self.GOP_size - 1, N - 1)
                original_fn = frame_name(in_prefix, s) + ".png"
                shape = iio.imread(original_fn).shape
                if width is None:
                    height, width = shape[:2]
                self.total_input_size += os.path.getsize(original_fn)
                enc_s = frame_name(self.encoded_prefix, s)
                self._set_qss(self.base_QSS)
                self.transform_codec.encode_fn(original_fn, enc_s)
                tmp_recon = os.path.join(tmpdir, f"recon_{s:04d}.png")
                self.transform_codec.decode_fn(enc_s, tmp_recon)
                recon[s] = iio.imread(tmp_recon)
                if self.enc_recon is not None:
                    self._save_frame(frame_name(self.enc_recon, s) + ".png", recon[s])
                if e <= s:
                    continue
                ref_fwd = recon[s]
                if ref_fwd.ndim == 2:
                    ref_fwd = ref_fwd[:, :, np.newaxis]
                ref_fwd_p = self._pad_to_blocks(ref_fwd, self.block_size)
                original_e = iio.imread(frame_name(in_prefix, e) + ".png")
                if original_e.ndim == 2:
                    original_e = original_e[:, :, np.newaxis]
                original_e_p = self._pad_to_blocks(original_e, self.block_size)
                mvs_p = self._motion_estimate(original_e_p, ref_fwd_p, self.block_size, self.search_range, self.mv_precision)
                entropy_p = self._motion_entropy(mvs_p)
                qss_e = max(1, int(round(self.base_QSS * self._qss_scale(entropy_p)))) if self.adapt_qss else self.base_QSS
                pred_p = self._motion_compensate(ref_fwd_p, mvs_p, self.block_size, self.mv_precision)
                pred_e = pred_p[:original_e.shape[0], :original_e.shape[1]]
                enc_e = frame_name(self.encoded_prefix, e)
                self._write_mvs(f"{enc_e}_mv.z", mvs_p)
                with open(f"{enc_e}_qss.txt", "w") as f:
                    f.write(f"{qss_e}\n")
                recon[e] = self._encode_residual(original_e, pred_e, enc_e, qss_e, tmpdir, f"p_{e}")
                if self.enc_recon is not None:
                    self._save_frame(frame_name(self.enc_recon, e) + ".png", recon[e])
                ref_bwd = recon[e]
                if ref_bwd.ndim == 2:
                    ref_bwd = ref_bwd[:, :, np.newaxis]
                ref_bwd_p = self._pad_to_blocks(ref_bwd, self.block_size)
                for t in range(s + 1, e):
                    original_t = iio.imread(frame_name(in_prefix, t) + ".png")
                    if original_t.ndim == 2:
                        original_t = original_t[:, :, np.newaxis]
                    original_t_p = self._pad_to_blocks(original_t, self.block_size)
                    mvs_fwd = self._motion_estimate(original_t_p, ref_fwd_p, self.block_size, self.search_range, self.mv_precision)
                    mvs_bwd = self._motion_estimate(original_t_p, ref_bwd_p, self.block_size, self.search_range, self.mv_precision)
                    entropy_t = 0.5 * (self._motion_entropy(mvs_fwd) + self._motion_entropy(mvs_bwd))
                    qss_t = max(1, int(round(self.base_QSS * self._qss_scale(entropy_t)))) if self.adapt_qss else self.base_QSS
                    pred_f = self._motion_compensate(ref_fwd_p, mvs_fwd, self.block_size, self.mv_precision)[:original_t.shape[0], :original_t.shape[1]]
                    pred_b = self._motion_compensate(ref_bwd_p, mvs_bwd, self.block_size, self.mv_precision)[:original_t.shape[0], :original_t.shape[1]]
                    pred_t = 0.5 * (pred_f.astype(np.float64) + pred_b.astype(np.float64))
                    enc_t = frame_name(self.encoded_prefix, t)
                    self._write_mvs(f"{enc_t}_mv_fwd.z", mvs_fwd)
                    self._write_mvs(f"{enc_t}_mv_bwd.z", mvs_bwd)
                    with open(f"{enc_t}_qss.txt", "w") as f:
                        f.write(f"{qss_t}\n")
                    recon[t] = self._encode_residual(original_t, pred_t, enc_t, qss_t, tmpdir, f"b_{t}")
                    if self.enc_recon is not None:
                        self._save_frame(frame_name(self.enc_recon, t) + ".png", recon[t])
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        frames = list_frame_files(self.encoded_prefix)
        self.total_output_size = sum(os.path.getsize(p) for paths in frames.values() for p in paths)
        self.N_frames = N
        self.width, self.height = width, height
        BPP = (self.total_output_size * 8) / (N * width * height)
        write_manifest(self.manifest_fn, {
            "N_frames": N,
            "height": height,
            "width": width,
            "transform": self.args.transform,
            "file_extension": self.transform_codec.file_extension,
            "GOP_size": self.GOP_size,
            "block_size": self.block_size,
            "search_range": self.search_range,
            "QSS": self.base_QSS,
            "mv_precision": self.mv_precision,
            "block_rdo": 0,
            "ibp": 1,
            "mctf": 0,
            "original": in_prefix,
            "total_output_bytes": self.total_output_size,
            "BPP": BPP,
            "command": " ".join(sys.argv[1:]),
        })
        logging.info(f"Encoded {N} frames ({width}x{height}) into {self.total_output_size} bytes ({BPP} bits/pixel)")
        return self.total_output_size

    def _decode_ibp(self):
        decoded_prefix = os.path.splitext(self.args.decoded)[0]
        out_dir = os.path.dirname(decoded_prefix) or "."
        if not os.path.isdir(out_dir):
            raise IPP_Error(f"Output directory {out_dir} does not exist")
        remove_frame_files(decoded_prefix)
        info = read_manifest(self.manifest_fn, MANIFEST_REQUIRED_KEYS, "IPP.py")
        if int(info["ibp"]) != 1:
            raise IPP_Error(f"The sequence was not encoded with --ibp")
        if int(info["GOP_size"]) != self.GOP_size:
            raise IPP_Error(f"The sequence was encoded with -G {info['GOP_size']} but -G {self.GOP_size} is being used to decode it")
        if int(info["QSS"]) != self.base_QSS:
            raise IPP_Error(f"The sequence was encoded with -q {info['QSS']} but -q {self.base_QSS} is being used to decode it")
        if int(info["mv_precision"]) != self.mv_precision:
            raise IPP_Error(f"The sequence was encoded with --mv_precision {info['mv_precision']} but --mv_precision {self.mv_precision} is being used to decode it")
        if info["transform"] != self.args.transform:
            raise IPP_Error(f"The sequence was encoded with -T {info['transform']} but -T {self.args.transform} is being used to decode it")
        N = int(info["N_frames"])
        height, width = int(info["height"]), int(info["width"])
        tmpdir = tempfile.mkdtemp(prefix="ipp_ibp_dec_")
        recon = {}
        try:
            for s in range(0, N, self.GOP_size):
                e = min(s + self.GOP_size - 1, N - 1)
                enc_s = frame_name(self.encoded_prefix, s)
                dec_s = frame_name(decoded_prefix, s) + ".png"
                self._set_qss(self.base_QSS)
                self.transform_codec.decode_fn(enc_s, dec_s)
                recon[s] = iio.imread(dec_s)
                if e <= s:
                    continue
                ref_fwd = recon[s]
                if ref_fwd.ndim == 2:
                    ref_fwd = ref_fwd[:, :, np.newaxis]
                ref_fwd_p = self._pad_to_blocks(ref_fwd, self.block_size)
                enc_e = frame_name(self.encoded_prefix, e)
                mvs_p = self._read_mvs(f"{enc_e}_mv.z", ref_fwd_p.shape[0], ref_fwd_p.shape[1], self.block_size)
                pred_p = self._motion_compensate(ref_fwd_p, mvs_p, self.block_size, self.mv_precision)
                pred_e = pred_p[:height, :width]
                with open(f"{enc_e}_qss.txt", "r") as f:
                    qss_e = int(f.read().strip())
                recon[e] = self._decode_residual(enc_e, pred_e, qss_e, tmpdir, f"p_{e}")
                self._save_frame(frame_name(decoded_prefix, e) + ".png", recon[e])
                ref_bwd = recon[e]
                if ref_bwd.ndim == 2:
                    ref_bwd = ref_bwd[:, :, np.newaxis]
                ref_bwd_p = self._pad_to_blocks(ref_bwd, self.block_size)
                for t in range(s + 1, e):
                    enc_t = frame_name(self.encoded_prefix, t)
                    mvs_fwd = self._read_mvs(f"{enc_t}_mv_fwd.z", ref_fwd_p.shape[0], ref_fwd_p.shape[1], self.block_size)
                    mvs_bwd = self._read_mvs(f"{enc_t}_mv_bwd.z", ref_bwd_p.shape[0], ref_bwd_p.shape[1], self.block_size)
                    pred_f = self._motion_compensate(ref_fwd_p, mvs_fwd, self.block_size, self.mv_precision)[:height, :width]
                    pred_b = self._motion_compensate(ref_bwd_p, mvs_bwd, self.block_size, self.mv_precision)[:height, :width]
                    pred_t = 0.5 * (pred_f.astype(np.float64) + pred_b.astype(np.float64))
                    with open(f"{enc_t}_qss.txt", "r") as f:
                        qss_t = int(f.read().strip())
                    recon_t = self._decode_residual(enc_t, pred_t, qss_t, tmpdir, f"b_{t}")
                    self._save_frame(frame_name(decoded_prefix, t) + ".png", recon_t)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        self.N_frames = N
        self.width, self.height = width, height
        self.decoded_prefix = decoded_prefix
        self.original_prefix = info.get("original")
        logging.info(f"Decoded {N} frames ({width}x{height})")
        return self.total_output_size

    def _encode_image(self, img, encoded_fn, qss, tmpdir, tag):
        img8 = np.clip(img, 0, 255).astype(np.uint8)
        in_fn = os.path.join(tmpdir, f"img_{tag}.png")
        self._save_frame(in_fn, img8)
        self._set_qss(qss)
        self.transform_codec.encode_fn(in_fn, encoded_fn)
        out_fn = os.path.join(tmpdir, f"imgdec_{tag}.png")
        self.transform_codec.decode_fn(encoded_fn, out_fn)
        return iio.imread(out_fn)

    def _encode_signed_residual(self, values, encoded_fn, qss, tmpdir, tag):
        res8 = np.clip(values + 128, 0, 255).astype(np.uint8)
        in_fn = os.path.join(tmpdir, f"res_{tag}.png")
        self._save_frame(in_fn, res8)
        self._set_qss(qss)
        self.transform_codec.encode_fn(in_fn, encoded_fn)
        out_fn = os.path.join(tmpdir, f"resdec_{tag}.png")
        self.transform_codec.decode_fn(encoded_fn, out_fn)
        rec = iio.imread(out_fn).astype(np.float64)
        if rec.ndim == 2:
            rec = rec[:, :, np.newaxis]
        return rec - 128.0

    def _decode_signed_residual(self, encoded_fn, qss, tmpdir, tag):
        self._set_qss(qss)
        out_fn = os.path.join(tmpdir, f"resdec_{tag}.png")
        self.transform_codec.decode_fn(encoded_fn, out_fn)
        rec = iio.imread(out_fn).astype(np.float64)
        if rec.ndim == 2:
            rec = rec[:, :, np.newaxis]
        return rec - 128.0

    def _decode_image(self, encoded_fn, qss, tmpdir, tag):
        self._set_qss(qss)
        out_fn = os.path.join(tmpdir, f"imgdec_{tag}.png")
        self.transform_codec.decode_fn(encoded_fn, out_fn)
        return iio.imread(out_fn)

    def _encode_mctf(self):
        in_prefix = EVC.sequence_prefix(self.args.original)
        N = self.args.number_of_frames
        if N is not None and (not isinstance(N, int) or N <= 0):
            raise IPP_Error(f"The number of frames (-N) must be a positive integer (current value: {N})")
        out_dir = os.path.dirname(self.encoded_prefix) or "."
        if not os.path.isdir(out_dir):
            raise IPP_Error(f"Output directory {out_dir} does not exist")
        indexes = EVC.list_sequence_images(in_prefix)
        if not indexes:
            raise IPP_Error(f"No input images {frame_name(in_prefix, 0)}.png, ... found")
        N_available = next((i for i, j in enumerate(indexes) if i != j), len(indexes))
        if N is None:
            N = N_available
        elif N > N_available:
            logging.warning(f"The input sequence has only {N_available} images (requested {N})")
            N = N_available
        remove_frame_files(self.encoded_prefix)
        if os.path.exists(self.manifest_fn):
            os.remove(self.manifest_fn)
        tmpdir = tempfile.mkdtemp(prefix="ipp_mctf_")
        width = height = None
        try:
            for a in range(0, N, 2):
                original_a_fn = frame_name(in_prefix, a) + ".png"
                shape = iio.imread(original_a_fn).shape
                if width is None:
                    height, width = shape[:2]
                self.total_input_size += os.path.getsize(original_a_fn)
                enc_a = frame_name(self.encoded_prefix, a)
                if a + 1 >= N:
                    self._set_qss(self.base_QSS)
                    self.transform_codec.encode_fn(original_a_fn, enc_a)
                    tmp_recon = os.path.join(tmpdir, f"recon_{a:04d}.png")
                    self.transform_codec.decode_fn(enc_a, tmp_recon)
                    recon_a = iio.imread(tmp_recon)
                    if self.enc_recon is not None:
                        self._save_frame(frame_name(self.enc_recon, a) + ".png", recon_a)
                    continue
                b = a + 1
                original_b_fn = frame_name(in_prefix, b) + ".png"
                A = iio.imread(original_a_fn)
                B = iio.imread(original_b_fn)
                if A.ndim == 2:
                    A = A[:, :, np.newaxis]
                if B.ndim == 2:
                    B = B[:, :, np.newaxis]
                A_p = self._pad_to_blocks(A, self.block_size)
                B_p = self._pad_to_blocks(B, self.block_size)
                mvs_ab = self._motion_estimate(B_p, A_p, self.block_size, self.search_range, self.mv_precision)
                pred_ab = self._motion_compensate(A_p, mvs_ab, self.block_size, self.mv_precision)[:height, :width]
                H = B.astype(np.float64) - pred_ab.astype(np.float64)
                enc_b = frame_name(self.encoded_prefix, b)
                qss_h = self.base_QSS
                H_rec = self._encode_signed_residual(H, enc_b, qss_h, tmpdir, f"h_{a}")
                H_rec_p = self._pad_to_blocks(H_rec, self.block_size)
                mvs_ba = self._motion_estimate(A_p, B_p, self.block_size, self.search_range, self.mv_precision)
                update = self._motion_compensate(H_rec_p, mvs_ba, self.block_size, self.mv_precision)[:height, :width]
                L = A.astype(np.float64) + 0.5 * update.astype(np.float64)
                qss_l = self.base_QSS
                L_rec = self._encode_image(L, enc_a, qss_l, tmpdir, f"l_{a}")
                self._write_mvs(f"{enc_a}_mv_ab.z", mvs_ab)
                self._write_mvs(f"{enc_a}_mv_ba.z", mvs_ba)
                with open(f"{enc_a}_qss_h.txt", "w") as f:
                    f.write(f"{qss_h}\n")
                with open(f"{enc_a}_qss_l.txt", "w") as f:
                    f.write(f"{qss_l}\n")
                update_rec = self._motion_compensate(H_rec_p, mvs_ba, self.block_size, self.mv_precision)[:height, :width]
                A_rec = np.clip(L_rec.astype(np.float64) - 0.5 * update_rec.astype(np.float64), 0, 255).astype(np.uint8)
                A_rec_p = self._pad_to_blocks(A_rec, self.block_size)
                pred_ab_rec = self._motion_compensate(A_rec_p, mvs_ab, self.block_size, self.mv_precision)[:height, :width]
                B_rec = np.clip(H_rec + pred_ab_rec.astype(np.float64), 0, 255).astype(np.uint8)
                if self.enc_recon is not None:
                    self._save_frame(frame_name(self.enc_recon, a) + ".png", A_rec)
                    self._save_frame(frame_name(self.enc_recon, b) + ".png", B_rec)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        frames = list_frame_files(self.encoded_prefix)
        self.total_output_size = sum(os.path.getsize(p) for paths in frames.values() for p in paths)
        self.N_frames = N
        self.width, self.height = width, height
        BPP = (self.total_output_size * 8) / (N * width * height)
        write_manifest(self.manifest_fn, {
            "N_frames": N,
            "height": height,
            "width": width,
            "transform": self.args.transform,
            "file_extension": self.transform_codec.file_extension,
            "GOP_size": self.GOP_size,
            "block_size": self.block_size,
            "search_range": self.search_range,
            "QSS": self.base_QSS,
            "mv_precision": self.mv_precision,
            "block_rdo": 0,
            "ibp": 0,
            "mctf": 1,
            "original": in_prefix,
            "total_output_bytes": self.total_output_size,
            "BPP": BPP,
            "command": " ".join(sys.argv[1:]),
        })
        logging.info(f"Encoded {N} frames ({width}x{height}) into {self.total_output_size} bytes ({BPP} bits/pixel)")
        return self.total_output_size

    def _decode_mctf(self):
        decoded_prefix = os.path.splitext(self.args.decoded)[0]
        out_dir = os.path.dirname(decoded_prefix) or "."
        if not os.path.isdir(out_dir):
            raise IPP_Error(f"Output directory {out_dir} does not exist")
        remove_frame_files(decoded_prefix)
        info = read_manifest(self.manifest_fn, MANIFEST_REQUIRED_KEYS, "IPP.py")
        if int(info["mctf"]) != 1:
            raise IPP_Error("The sequence was not encoded with --mctf")
        if int(info["QSS"]) != self.base_QSS:
            raise IPP_Error(f"The sequence was encoded with -q {info['QSS']} but -q {self.base_QSS} is being used to decode it")
        if int(info["mv_precision"]) != self.mv_precision:
            raise IPP_Error(f"The sequence was encoded with --mv_precision {info['mv_precision']} but --mv_precision {self.mv_precision} is being used to decode it")
        if info["transform"] != self.args.transform:
            raise IPP_Error(f"The sequence was encoded with -T {info['transform']} but -T {self.args.transform} is being used to decode it")
        if info["file_extension"] != self.transform_codec.file_extension:
            raise IPP_Error(f"The sequence was encoded with a different entropy codec")
        N = int(info["N_frames"])
        height, width = int(info["height"]), int(info["width"])
        tmpdir = tempfile.mkdtemp(prefix="ipp_mctf_dec_")
        try:
            for a in range(0, N, 2):
                enc_a = frame_name(self.encoded_prefix, a)
                dec_a = frame_name(decoded_prefix, a) + ".png"
                if a + 1 >= N:
                    self._set_qss(self.base_QSS)
                    self.transform_codec.decode_fn(enc_a, dec_a)
                    continue
                b = a + 1
                enc_b = frame_name(self.encoded_prefix, b)
                with open(f"{enc_a}_qss_h.txt", "r") as f:
                    qss_h = int(f.read().strip())
                with open(f"{enc_a}_qss_l.txt", "r") as f:
                    qss_l = int(f.read().strip())
                H_rec = self._decode_signed_residual(enc_b, qss_h, tmpdir, f"h_{a}")
                L_rec = self._decode_image(enc_a, qss_l, tmpdir, f"l_{a}")
                H_rec_p = self._pad_to_blocks(H_rec, self.block_size)
                height_p, width_p = H_rec_p.shape[:2]
                mvs_ba = self._read_mvs(f"{enc_a}_mv_ba.z", height_p, width_p, self.block_size)
                mvs_ab = self._read_mvs(f"{enc_a}_mv_ab.z", height_p, width_p, self.block_size)
                update = self._motion_compensate(H_rec_p, mvs_ba, self.block_size, self.mv_precision)[:height, :width]
                A_rec = np.clip(L_rec.astype(np.float64) - 0.5 * update.astype(np.float64), 0, 255).astype(np.uint8)
                A_rec_p = self._pad_to_blocks(A_rec, self.block_size)
                pred_ab = self._motion_compensate(A_rec_p, mvs_ab, self.block_size, self.mv_precision)[:height, :width]
                B_rec = np.clip(H_rec + pred_ab.astype(np.float64), 0, 255).astype(np.uint8)
                self._save_frame(dec_a, A_rec)
                self._save_frame(frame_name(decoded_prefix, b) + ".png", B_rec)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        self.N_frames = N
        self.width, self.height = width, height
        self.decoded_prefix = decoded_prefix
        self.original_prefix = info.get("original")
        logging.info(f"Decoded {N} frames ({width}x{height})")
        return self.total_output_size

    def encode(self):
        if self.mctf:
            return self._encode_mctf()
        if self.ibp:
            return self._encode_ibp()
        logging.debug("trace")
        in_prefix = EVC.sequence_prefix(self.args.original)
        N = self.args.number_of_frames
        if N is not None and (not isinstance(N, int) or N <= 0):
            raise IPP_Error(f"The number of frames (-N) must be a positive integer (current value: {N})")
        out_dir = os.path.dirname(self.encoded_prefix) or "."
        if not os.path.isdir(out_dir):
            raise IPP_Error(f"Output directory {out_dir} does not exist")

        indexes = EVC.list_sequence_images(in_prefix)
        if not indexes:
            raise IPP_Error(f"No input images {frame_name(in_prefix, 0)}.png, {frame_name(in_prefix, 1)}.png, ... found")
        N_available = next((i for i, j in enumerate(indexes) if i != j), len(indexes))
        if N_available == 0:
            raise IPP_Error(f"{frame_name(in_prefix, 0)}.png not found (the input images must be numbered from 0)")
        if N is None:
            if N_available < len(indexes):
                logging.warning(f"{frame_name(in_prefix, N_available)}.png not found: only the first {N_available} images will be encoded")
            N = N_available
        elif N > N_available:
            logging.warning(f"The input sequence has only {N_available} images (requested {N})")
            N = N_available

        remove_frame_files(self.encoded_prefix)
        if os.path.exists(self.manifest_fn):
            os.remove(self.manifest_fn)

        logging.info(f"Encoding {N} images {frame_name(in_prefix, 0)}.png, ...")
        width = height = None
        reference = None
        tmpdir = tempfile.mkdtemp(prefix="ipp_enc_")
        try:
            for i in range(N):
                original_fn = frame_name(in_prefix, i) + ".png"
                shape = iio.imread(original_fn).shape
                if width is None:
                    height, width = shape[:2]
                elif shape[:2] != (height, width):
                    raise IPP_Error(f"{original_fn} has dimensions {shape[:2]} but the previous images have {(height, width)}")
                self.total_input_size += os.path.getsize(original_fn)
                encoded_fn = frame_name(self.encoded_prefix, i)
                try:
                    if i % self.GOP_size == 0:
                        logging.info(f"Encoding frame {i} ({original_fn}) as I into {encoded_fn}*")
                        self._set_qss(self.base_QSS)
                        self.transform_codec.encode_fn(original_fn, encoded_fn)
                        if self.enc_recon is not None:
                            recon_fn = frame_name(self.enc_recon, i) + ".png"
                            self.transform_codec.decode_fn(encoded_fn, recon_fn)
                            reference = iio.imread(recon_fn)
                        else:
                            tmp_recon = os.path.join(tmpdir, f"recon_{i:04d}.png")
                            self.transform_codec.decode_fn(encoded_fn, tmp_recon)
                            reference = iio.imread(tmp_recon)
                    else:
                        logging.info(f"Encoding frame {i} ({original_fn}) as P (ME/MC) into {encoded_fn}*")
                        original = iio.imread(original_fn)
                        ref = reference
                        if original.ndim == 2:
                            original = original[:, :, np.newaxis]
                        if ref.ndim == 2:
                            ref = ref[:, :, np.newaxis]
                        original_p = self._pad_to_blocks(original, self.block_size)
                        ref_p = self._pad_to_blocks(ref, self.block_size)
                        mvs = self._motion_estimate(original_p, ref_p, self.block_size, self.search_range, self.mv_precision)
                        if self.adapt_qss:
                            motion_entropy = self._motion_entropy(mvs)
                            q0 = max(1, int(round(self.base_QSS * self._qss_scale(motion_entropy))))
                        else:
                            motion_entropy = 0.0
                            q0 = self.base_QSS
                        if self.block_rdo:
                            if self.rdo_qss:
                                candidates = sorted({max(1, int(round(q0 * factor))) for factor in (0.5, 0.75, 1.0, 1.5)})
                                best = None
                                base_shape = original.shape
                                for cand_qss in candidates:
                                    cand_prefix = os.path.join(tmpdir, f"bcand_{i:04d}_{cand_qss}")
                                    cand_recon = self._encode_p_frame_blocks(original_p, original, ref_p, mvs, cand_qss, cand_prefix)
                                    cmp_recon = cand_recon
                                    if cmp_recon.shape != base_shape:
                                        cmp_recon = np.reshape(cmp_recon, base_shape)
                                    cand_rmse = float(np.sqrt(np.mean((original.astype(np.float64) - cmp_recon.astype(np.float64)) ** 2)))
                                    cand_bytes = sum(os.path.getsize(p) for p in glob.glob(cand_prefix + "*"))
                                    cand_rate = cand_bytes * 8 / (original.shape[0] * original.shape[1])
                                    cand_j = cand_rate + cand_rmse
                                    logging.info(f"Frame {i}: block RDO QSS={cand_qss} -> R={cand_rate:.4f} bpp, D={cand_rmse:.3f}, J={cand_j:.4f}")
                                    if best is None or cand_j < best[0]:
                                        best = (cand_j, cand_qss, cand_prefix, cand_recon)
                                _, qss, best_prefix, recon = best
                                for p in glob.glob(best_prefix + "*"):
                                    suffix = p[len(best_prefix):]
                                    shutil.move(p, encoded_fn + suffix)
                                self._set_qss(qss)
                            else:
                                recon = self._encode_p_frame_blocks(original_p, original, ref_p, mvs, q0, encoded_fn)
                            if self.enc_recon is not None:
                                self._save_frame(frame_name(self.enc_recon, i) + ".png", recon)
                            reference = recon
                            continue
                        self._write_mvs(f"{encoded_fn}_mv.z", mvs)
                        pred_p = self._motion_compensate(ref_p, mvs, self.block_size, self.mv_precision)
                        pred = pred_p[:original.shape[0], :original.shape[1]]
                        residue = original.astype(np.int16) - pred.astype(np.int16)
                        blocks_y = original_p.shape[0] // self.block_size
                        blocks_x = original_p.shape[1] // self.block_size
                        modes = np.zeros((blocks_y, blocks_x), dtype=np.uint8)
                        for by in range(blocks_y):
                            y0 = by * self.block_size
                            if y0 >= original.shape[0]:
                                continue
                            y1 = min(y0 + self.block_size, original.shape[0])
                            for bx in range(blocks_x):
                                x0 = bx * self.block_size
                                if x0 >= original.shape[1]:
                                    continue
                                x1 = min(x0 + self.block_size, original.shape[1])
                                error = np.abs(original[y0:y1, x0:x1].astype(np.int16)
                                               - pred[y0:y1, x0:x1].astype(np.int16)).mean()
                                if error <= self.skip_threshold:
                                    modes[by, bx] = 1
                                    residue[y0:y1, x0:x1] = 0
                        if modes.any():
                            self._write_modes(f"{encoded_fn}_modes.z", modes)
                        residue8 = np.clip(residue + 128, 0, 255).astype(np.uint8)
                        res_in = os.path.join(tmpdir, f"res_in_{i:04d}.png")
                        self._save_frame(res_in, residue8)
                        side_bytes = os.path.getsize(f"{encoded_fn}_mv.z")
                        if os.path.exists(f"{encoded_fn}_modes.z"):
                            side_bytes += os.path.getsize(f"{encoded_fn}_modes.z")
                        if self.rdo_qss:
                            candidates = sorted({max(1, int(round(q0 * factor))) for factor in (0.75, 1.0, 1.25, 1.5)})
                            best = None
                            for cand_qss in candidates:
                                self._set_qss(cand_qss)
                                cand_prefix = os.path.join(tmpdir, f"cand_{i:04d}_{cand_qss}")
                                self.transform_codec.encode_fn(res_in, cand_prefix)
                                cand_dec = os.path.join(tmpdir, f"cand_dec_{i:04d}_{cand_qss}.png")
                                self.transform_codec.decode_fn(cand_prefix, cand_dec)
                                cand_rec = iio.imread(cand_dec).astype(np.int16)
                                if cand_rec.ndim == 2:
                                    cand_rec = cand_rec[:, :, np.newaxis]
                                for by in range(blocks_y):
                                    y0 = by * self.block_size
                                    if y0 >= original.shape[0]:
                                        continue
                                    y1 = min(y0 + self.block_size, original.shape[0])
                                    for bx in range(blocks_x):
                                        x0 = bx * self.block_size
                                        if x0 >= original.shape[1]:
                                            continue
                                        x1 = min(x0 + self.block_size, original.shape[1])
                                        if modes[by, bx]:
                                            cand_rec[y0:y1, x0:x1] = 128
                                cand_recon = np.clip(pred.astype(np.int16) + (cand_rec - 128), 0, 255).astype(np.uint8)
                                if cand_recon.shape[2] == 1:
                                    cand_recon = cand_recon[:, :, 0]
                                cand_rmse = float(np.sqrt(np.mean((original.astype(np.float64) - cand_recon.astype(np.float64)) ** 2)))
                                cand_bytes = side_bytes + sum(os.path.getsize(p) for p in glob.glob(cand_prefix + "*"))
                                cand_rate = cand_bytes * 8 / (original.shape[0] * original.shape[1])
                                cand_j = cand_rate + cand_rmse
                                logging.info(f"Frame {i}: RDO QSS={cand_qss} -> R={cand_rate:.4f} bpp, D={cand_rmse:.3f}, J={cand_j:.4f}")
                                if best is None or cand_j < best[0]:
                                    best = (cand_j, cand_qss, cand_prefix)
                            _, qss, best_prefix = best
                            for p in glob.glob(best_prefix + "*"):
                                suffix = p[len(best_prefix):]
                                shutil.move(p, encoded_fn + suffix)
                        else:
                            qss = q0
                        self._set_qss(qss)
                        with open(f"{encoded_fn}_qss.txt", "w") as f:
                            f.write(f"{qss}\n")
                        if self.adapt_qss:
                            logging.info(f"Frame {i}: motion entropy = {motion_entropy:.3f} bits, QSS = {qss}")
                        if not self.rdo_qss:
                            self.transform_codec.encode_fn(res_in, encoded_fn)
                        res_dec = os.path.join(tmpdir, f"res_dec_{i:04d}.png")
                        self.transform_codec.decode_fn(encoded_fn, res_dec)
                        residue_rec = iio.imread(res_dec).astype(np.int16)
                        if residue_rec.ndim == 2:
                            residue_rec = residue_rec[:, :, np.newaxis]
                        for by in range(blocks_y):
                            y0 = by * self.block_size
                            if y0 >= original.shape[0]:
                                continue
                            y1 = min(y0 + self.block_size, original.shape[0])
                            for bx in range(blocks_x):
                                x0 = bx * self.block_size
                                if x0 >= original.shape[1]:
                                    continue
                                x1 = min(x0 + self.block_size, original.shape[1])
                                if modes[by, bx]:
                                    residue_rec[y0:y1, x0:x1] = 128
                        recon = np.clip(pred.astype(np.int16) + (residue_rec - 128), 0, 255).astype(np.uint8)
                        if recon.shape[2] == 1:
                            recon = recon[:, :, 0]
                        if self.enc_recon is not None:
                            self._save_frame(frame_name(self.enc_recon, i) + ".png", recon)
                        reference = recon
                except Exception as e:
                    raise IPP_Error(f"Error encoding frame {i} with {self.args.transform}: {type(e).__name__}: {e}") from e
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

        frames = list_frame_files(self.encoded_prefix)
        missing = [i for i in range(N) if i not in frames]
        if missing:
            raise IPP_Error(f"The 2D encoder did not generate files for frames {missing}")
        self.total_output_size = sum(os.path.getsize(p) for paths in frames.values() for p in paths)

        self.N_frames = N
        self.width, self.height = width, height
        BPP = (self.total_output_size*8)/(self.N_frames*self.width*self.height)
        write_manifest(self.manifest_fn, {
            "N_frames": self.N_frames,
            "height": self.height,
            "width": self.width,
            "transform": self.args.transform,
            "file_extension": self.transform_codec.file_extension,
            "GOP_size": self.GOP_size,
            "block_size": self.block_size,
            "search_range": self.search_range,
            "mv_precision": self.mv_precision,
            "block_rdo": int(self.block_rdo),
            "ibp": int(self.ibp),
            "mctf": int(self.mctf),
            "QSS": self.base_QSS,
            "original": in_prefix,
            "total_output_bytes": self.total_output_size,
            "BPP": BPP,
            "command": " ".join(sys.argv[1:]),
        })
        logging.info(f"Encoded {self.N_frames} frames ({self.width}x{self.height}) into {self.total_output_size} bytes ({BPP} bits/pixel)")
        return self.total_output_size

    def decode(self):
        if os.path.exists(self.manifest_fn):
            info0 = read_manifest(self.manifest_fn, MANIFEST_REQUIRED_KEYS, "IPP.py")
            if int(info0["mctf"]) == 1:
                return self._decode_mctf()
            if int(info0["ibp"]) == 1:
                return self._decode_ibp()
        logging.debug("trace")
        decoded_prefix = os.path.splitext(self.args.decoded)[0]
        out_dir = os.path.dirname(decoded_prefix) or "."
        if not os.path.isdir(out_dir):
            raise IPP_Error(f"Output directory {out_dir} does not exist")
        remove_frame_files(decoded_prefix)

        info = read_manifest(self.manifest_fn, MANIFEST_REQUIRED_KEYS, "IPP.py")
        N_frames = int(info["N_frames"])
        height, width = int(info["height"]), int(info["width"])
        if int(info["GOP_size"]) != self.GOP_size:
            raise IPP_Error(f"The sequence was encoded with -G {info['GOP_size']} but -G {self.GOP_size} is being used to decode it")
        if int(info["QSS"]) != self.base_QSS:
            raise IPP_Error(f"The sequence was encoded with -q {info['QSS']} but -q {self.base_QSS} is being used to decode it")
        if int(info["block_size"]) != self.block_size:
            raise IPP_Error(f"The sequence was encoded with -M {info['block_size']} but -M {self.block_size} is being used to decode it")
        if int(info["mv_precision"]) != self.mv_precision:
            raise IPP_Error(f"The sequence was encoded with --mv_precision {info['mv_precision']} but --mv_precision {self.mv_precision} is being used to decode it")
        self.block_rdo = int(info["block_rdo"]) == 1
        if info["transform"] != self.args.transform:
            raise IPP_Error(f"The sequence was encoded with -T {info['transform']} but -T {self.args.transform} is being used to decode it")
        if info["file_extension"] != self.transform_codec.file_extension:
            raise IPP_Error(f"The sequence was encoded with an entropy codec that generates \"{info['file_extension']}\" files, but the selected entropy codec (-c {self.args.entropy_image_codec}) uses \"{self.transform_codec.file_extension}\"")

        frames = list_frame_files(self.encoded_prefix)
        found = sorted(frames)
        expected = list(range(N_frames))
        missing = [i for i in expected
                   if not any(p.endswith(info["file_extension"]) for p in frames.get(i, []))]
        if self.block_rdo:
            missing = [i for i in expected if i not in frames]
        if missing:
            raise IPP_Error(f"Encoded frames {missing} not found (prefix {self.encoded_prefix}_)")
        extra = [i for i in found if i >= N_frames]
        if extra:
            raise IPP_Error(f"Found files for frames {extra}, not included in the manifest {self.manifest_fn}")

        reference = None
        tmpdir = tempfile.mkdtemp(prefix="ipp_dec_")
        try:
            for i in expected:
                encoded_fn = frame_name(self.encoded_prefix, i)
                decoded_fn = frame_name(decoded_prefix, i) + ".png"
                try:
                    if i % self.GOP_size == 0:
                        logging.info(f"Decoding frame {i} ({encoded_fn}*) as I into {decoded_fn}")
                        self._set_qss(self.base_QSS)
                        self.transform_codec.decode_fn(encoded_fn, decoded_fn)
                        reference = iio.imread(decoded_fn)
                    else:
                        if self.block_rdo:
                            logging.info(f"Decoding frame {i} ({encoded_fn}*) as P (block RDO) into {decoded_fn}")
                            recon = self._decode_p_frame_blocks(reference, height, width, encoded_fn)
                            self._save_frame(decoded_fn, recon)
                            reference = recon
                            continue
                        logging.info(f"Decoding frame {i} ({encoded_fn}*) as P (ME/MC) into {decoded_fn}")
                        with open(f"{encoded_fn}_qss.txt", "r") as f:
                            self._set_qss(int(f.read().strip()))
                        res_dec = os.path.join(tmpdir, f"res_dec_{i:04d}.png")
                        self.transform_codec.decode_fn(encoded_fn, res_dec)
                        residue_rec = iio.imread(res_dec).astype(np.int16)
                        ref = reference
                        if residue_rec.ndim == 2:
                            residue_rec = residue_rec[:, :, np.newaxis]
                        if ref.ndim == 2:
                            ref = ref[:, :, np.newaxis]
                        ref_p = self._pad_to_blocks(ref, self.block_size)
                        mvs = self._read_mvs(f"{encoded_fn}_mv.z", ref_p.shape[0], ref_p.shape[1], self.block_size)
                        pred_p = self._motion_compensate(ref_p, mvs, self.block_size, self.mv_precision)
                        pred = pred_p[:ref.shape[0], :ref.shape[1]]
                        blocks_y = ref_p.shape[0] // self.block_size
                        blocks_x = ref_p.shape[1] // self.block_size
                        mode_path = f"{encoded_fn}_modes.z"
                        if os.path.exists(mode_path):
                            modes = self._read_modes(mode_path, blocks_y, blocks_x)
                        else:
                            modes = np.zeros((blocks_y, blocks_x), dtype=np.uint8)
                        for by in range(blocks_y):
                            y0 = by * self.block_size
                            if y0 >= ref.shape[0]:
                                continue
                            y1 = min(y0 + self.block_size, ref.shape[0])
                            for bx in range(blocks_x):
                                x0 = bx * self.block_size
                                if x0 >= ref.shape[1]:
                                    continue
                                x1 = min(x0 + self.block_size, ref.shape[1])
                                if modes[by, bx]:
                                    residue_rec[y0:y1, x0:x1] = 128
                        recon = np.clip(pred.astype(np.int16) + (residue_rec - 128), 0, 255).astype(np.uint8)
                        if recon.shape[2] == 1:
                            recon = recon[:, :, 0]
                        self._save_frame(decoded_fn, recon)
                        reference = recon
                except Exception as e:
                    raise IPP_Error(f"Error decoding frame {i} with {self.args.transform}: {type(e).__name__}: {e}") from e
                if not os.path.isfile(decoded_fn):
                    raise IPP_Error(f"The 2D decoder did not generate {decoded_fn}")
                shape = iio.imread(decoded_fn).shape
                if shape[:2] != (height, width):
                    raise IPP_Error(f"Decoded frame {decoded_fn} has dimensions {shape[:2]}, expected {(height, width)}")
                self.total_output_size += os.path.getsize(decoded_fn)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        self.N_frames = N_frames
        self.width, self.height = width, height
        self.decoded_prefix = decoded_prefix
        self.original_prefix = info.get("original")
        logging.info(f"Decoded {N_frames} frames ({width}x{height})")
        return self.total_output_size

if __name__ == "__main__":
    try:
        main.main(parser.parser, logging, CoDec)
    except IPP_Error as e:
        logging.debug("IPP error", exc_info=True)
        logging.error(e)
        sys.exit(1)
