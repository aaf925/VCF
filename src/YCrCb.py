'''Exploiting color (perceptual) redundancy with the YCrCb transform.'''

import numpy as np
import logging
import main
import importlib
import parser
import cv2

from color_transforms.YCrCb import from_RGB # pip install "color_transforms @ git+https://github.com/vicente-gonzalez-ruiz/color_transforms"
from color_transforms.YCrCb import to_RGB

default_quantizer = "deadzone"
default_chroma_qss_scale = 1.0
default_chroma_subsample = 0

parser.parser_encode.add_argument("-a", "--quantizer", help=f"Quantizer (default: {default_quantizer})", default=default_quantizer)
parser.parser_encode.add_argument("--chroma_qss_scale", type=float, help=f"Scale factor for the chroma QSS (default: {default_chroma_qss_scale})", default=default_chroma_qss_scale)
parser.parser_encode.add_argument("--chroma_subsample", type=int, help=f"Chroma subsampling factor, 0 disables it (default: {default_chroma_subsample})", default=default_chroma_subsample)

parser.parser_decode.add_argument("-a", "--quantizer", help=f"Quantizer (default: {default_quantizer})", default=default_quantizer)
parser.parser_decode.add_argument("--chroma_qss_scale", type=float, help=f"Scale factor for the chroma QSS (default: {default_chroma_qss_scale})", default=default_chroma_qss_scale)

args = parser.parser.parse_known_args()[0]
Q = importlib.import_module(args.quantizer)

class CoDec(Q.CoDec):

    def __init__(self, args):
        logging.debug("trace")
        super().__init__(args)
        self.chroma_qss_scale = float(getattr(args, "chroma_qss_scale", 1.0))
        if self.chroma_qss_scale <= 0:
            raise ValueError("chroma_qss_scale must be > 0")
        self.chroma_subsample = int(getattr(args, "chroma_subsample", 0))
        if self.chroma_subsample < 0:
            raise ValueError("chroma_subsample must be >= 0")
        if args.quantizer == "deadzone":
            self.offset = np.array([0, 0, 0])
        else:
            self.offset = np.array([0, 0, 0])

    def _subsample_chroma(self, img, factor):
        out = img.copy()
        height, width = out.shape[:2]
        for i in (1, 2):
            plane = out[..., i].astype(np.float32)
            small = cv2.resize(plane, (max(1, width // factor), max(1, height // factor)), interpolation=cv2.INTER_AREA)
            up = cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)
            out[..., i] = np.round(up).astype(np.int16)
        return out

    def encode(self):
        logging.debug("trace")
        img = self.encode_read()
        YCrCb_img = from_RGB(img).astype(np.int16)
        # Residues should be centered at zero if deadzone.
        for i in range(YCrCb_img.shape[2]):
             YCrCb_img[..., i] += self.offset[i]
        if self.chroma_subsample > 1:
            YCrCb_img = self._subsample_chroma(YCrCb_img, self.chroma_subsample)
        if self.chroma_qss_scale != 1.0:
            for i in (1, 2):
                YCrCb_img[..., i] = np.round(YCrCb_img[..., i] / self.chroma_qss_scale).astype(np.int16)
        k = self.quantize(YCrCb_img)
        if self.args.debug:
            if np.max(k) > 255:
                logging.warning(f"k[{np.unravel_index(np.argmax(k),k.shape)}]={np.max(k)}")
            if np.min(k) < 0:
                logging.warning(f"k[{np.unravel_index(np.argmin(k),k.shape)}]={np.min(k)}")
        k = k.astype(np.uint16)        
        compressed_k = self.compress(k)
        output_size = self.encode_write(compressed_k)
        return output_size

    def decode(self):
        logging.debug("trace")
        compressed_k = self.decode_read()
        k = self.decompress(compressed_k)
        YCrCb_y = self.dequantize(k).astype(np.int16)
        for i in range(YCrCb_y.shape[2]):
             YCrCb_y[..., i] -= self.offset[i]
        if self.chroma_qss_scale != 1.0:
            for i in (1, 2):
                YCrCb_y[..., i] = np.round(YCrCb_y[..., i] * self.chroma_qss_scale).astype(np.int16)
        YCrCb_y = YCrCb_y.astype(np.uint8)
        y = to_RGB(YCrCb_y)
        if self.args.debug:
            if np.max(y) > 255:
                logging.warning(f"y[{np.unravel_index(np.argmax(y),y.shape)}]={np.max(y)}")
            if np.min(y) < 0:
                logging.warning(f"y[{np.unravel_index(np.argmin(y),y.shape)}]={np.min(y)}")
        y = np.clip(y, 0, 255).astype(np.uint8)
        y = Q.denoiser.CoDec.filter(self, y)
        output_size = self.decode_write(y)
        return output_size

if __name__ == "__main__":
    main.main(parser.parser, logging, CoDec)
