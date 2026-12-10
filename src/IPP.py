'''IPP coding: hybrid video codec with I and P frames.

This is the first milestone of the IPP.py proposal in TODO.md:

- The sequence is divided in GOPs of -G frames.
- The first frame of each GOP is an I-frame, encoded exactly as III.py
  (with the 2D pipeline selected by -T, -t, -a, -f and -c).
- P-frames are not implemented yet; therefore only -G 1 is accepted for
  the moment. With -G 1 the output must be identical to III.py.

Files (default prefixes, see -o, -e and -d):

  encode: /tmp/original_NNNN.png -> /tmp/encoded_NNNN* (I-frames)
          -> /tmp/encoded_IPP.txt (manifest)

  decode: /tmp/encoded_NNNN* -> /tmp/decoded_NNNN.png
'''

import sys
import os
import tempfile
import shutil
import logging
import numpy as np
import main
import parser
import video_coding as EVC
import importlib
import imageio.v3 as iio

DEFAULT_ORIGINAL_PREFIX = EVC.ORIGINAL_PREFIX
FRAME_DIGITS = EVC.FRAME_DIGITS

parser.parser_encode.add_argument("-T", "--transform", type=str,
    help=f"2D-transform (default: {EVC.DEFAULT_TRANSFORM})",
    default=EVC.DEFAULT_TRANSFORM)
parser.parser_encode.add_argument("-N", "--number_of_frames", type=parser.int_or_str, help="Number of frames to encode (default: all the frames of the input sequence)", default=None)
parser.parser_encode.add_argument("-G", "--GOP_size", type=parser.int_or_str, help="GOP size (default: 10). Only -G 1 is implemented so far", default=10)
parser.parser_encode.add_argument("-M", "--block_size", type=parser.int_or_str, help="Motion block size (default: 16)", default=16)
parser.parser_encode.add_argument("-S", "--search_range", type=parser.int_or_str, help="Motion search range (default: 8)", default=8)
parser.parser_encode.add_argument("--enc_recon", type=str, help="Optional prefix to save the reconstructed frames of the encoder (validation)", default=None)

parser.parser_decode.add_argument("-T", "--transform", type=str,
    help=f"2D-transform (default: {EVC.DEFAULT_TRANSFORM})",
    default=EVC.DEFAULT_TRANSFORM)
parser.parser_decode.add_argument("-N", "--number_of_frames", type=parser.int_or_str, help=f"Number of frames to decode (default: {EVC.N_FRAMES})", default=f"{EVC.N_FRAMES}")
parser.parser_decode.add_argument("-G", "--GOP_size", type=parser.int_or_str, help="GOP size (default: 10). Only -G 1 is implemented so far", default=10)
parser.parser_decode.add_argument("-M", "--block_size", type=parser.int_or_str, help="Motion block size (default: 16)", default=16)
parser.parser_decode.add_argument("-S", "--search_range", type=parser.int_or_str, help="Motion search range (default: 8)", default=8)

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

MANIFEST_REQUIRED_KEYS = ("N_frames", "height", "width", "transform", "file_extension", "GOP_size")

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
        if self.GOP_size < 1:
            raise IPP_Error(f"The GOP size (-G) must be >= 1 (current value: {self.GOP_size})")
        self.N_frames = 0

    def encode(self):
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
                        logging.info(f"Encoding frame {i} ({original_fn}) as P (zero MV) into {encoded_fn}*")
                        original = iio.imread(original_fn)
                        ref = reference
                        if original.ndim == 2:
                            original = original[:, :, np.newaxis]
                        if ref.ndim == 2:
                            ref = ref[:, :, np.newaxis]
                        residue = original.astype(np.int16) - ref.astype(np.int16)
                        residue8 = np.clip(residue + 128, 0, 255).astype(np.uint8)
                        res_in = os.path.join(tmpdir, f"res_in_{i:04d}.png")
                        iio.imwrite(res_in, residue8)
                        self.transform_codec.encode_fn(res_in, encoded_fn)
                        res_dec = os.path.join(tmpdir, f"res_dec_{i:04d}.png")
                        self.transform_codec.decode_fn(encoded_fn, res_dec)
                        residue_rec = iio.imread(res_dec).astype(np.int16)
                        if residue_rec.ndim == 2:
                            residue_rec = residue_rec[:, :, np.newaxis]
                        recon = np.clip(ref.astype(np.int16) + (residue_rec - 128), 0, 255).astype(np.uint8)
                        if recon.shape[2] == 1:
                            recon = recon[:, :, 0]
                        if self.enc_recon is not None:
                            iio.imwrite(frame_name(self.enc_recon, i) + ".png", recon)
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
            "original": in_prefix,
            "total_output_bytes": self.total_output_size,
            "BPP": BPP,
            "command": " ".join(sys.argv[1:]),
        })
        logging.info(f"Encoded {self.N_frames} frames ({self.width}x{self.height}) into {self.total_output_size} bytes ({BPP} bits/pixel)")
        return self.total_output_size

    def decode(self):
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
        if info["transform"] != self.args.transform:
            raise IPP_Error(f"The sequence was encoded with -T {info['transform']} but -T {self.args.transform} is being used to decode it")
        if info["file_extension"] != self.transform_codec.file_extension:
            raise IPP_Error(f"The sequence was encoded with an entropy codec that generates \"{info['file_extension']}\" files, but the selected entropy codec (-c {self.args.entropy_image_codec}) uses \"{self.transform_codec.file_extension}\"")

        frames = list_frame_files(self.encoded_prefix)
        found = sorted(frames)
        expected = list(range(N_frames))
        missing = [i for i in expected
                   if not any(p.endswith(info["file_extension"]) for p in frames.get(i, []))]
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
                        self.transform_codec.decode_fn(encoded_fn, decoded_fn)
                        reference = iio.imread(decoded_fn)
                    else:
                        logging.info(f"Decoding frame {i} ({encoded_fn}*) as P (zero MV) into {decoded_fn}")
                        res_dec = os.path.join(tmpdir, f"res_dec_{i:04d}.png")
                        self.transform_codec.decode_fn(encoded_fn, res_dec)
                        residue_rec = iio.imread(res_dec).astype(np.int16)
                        ref = reference
                        if residue_rec.ndim == 2:
                            residue_rec = residue_rec[:, :, np.newaxis]
                        if ref.ndim == 2:
                            ref = ref[:, :, np.newaxis]
                        recon = np.clip(ref.astype(np.int16) + (residue_rec - 128), 0, 255).astype(np.uint8)
                        if recon.shape[2] == 1:
                            recon = recon[:, :, 0]
                        iio.imwrite(decoded_fn, recon)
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
