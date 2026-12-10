'''Exploiting color (perceptual) redundancy with the YCoCg transform.'''

import numpy as np
import logging
import main
import importlib
import parser
import cv2

from color_transforms.YCoCg import from_RGB # pip install "color_transforms @ git+https://github.com/vicente-gonzalez-ruiz/color_transforms"
from color_transforms.YCoCg import to_RGB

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
            self.offset = np.array([-128, 0, 0])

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
        img = img.astype(np.int16)
        #img -= self.offset
        YCoCg_img = from_RGB(img)
        #assert (YCoCg_img < 256).all()
        #assert (YCoCg_img >= 0).all()
        # Residues should be centered at zero if deadzone.
        for i in range(YCoCg_img.shape[2]):
             YCoCg_img[..., i] += self.offset[i]
        if self.chroma_subsample > 1:
            YCoCg_img = self._subsample_chroma(YCoCg_img, self.chroma_subsample)
        if self.chroma_qss_scale != 1.0:
            for i in (1, 2):
                YCoCg_img[..., i] = np.round(YCoCg_img[..., i] / self.chroma_qss_scale).astype(np.int16)
        k = self.quantize(YCoCg_img)
        logging.debug(f"k = {k}")
        #k += self.offset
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
        k = k.astype(np.int16)
        logging.debug(f"k.shape={k.shape}, k.type={k.dtype}")
        #k -= self.offset
        YCoCg_y = self.dequantize(k)
        for i in range(YCoCg_y.shape[2]):
             YCoCg_y[..., i] -= self.offset[i]
        if self.chroma_qss_scale != 1.0:
            YCoCg_y = YCoCg_y.astype(np.int16)
            for i in (1, 2):
                YCoCg_y[..., i] = np.round(YCoCg_y[..., i] * self.chroma_qss_scale).astype(np.int16)
        #YCoCg_y = k
        #assert (YCoCg_y < 256).all()
        #assert (YCoCg_y >= 0).all()
        y = to_RGB(YCoCg_y)
        #y += self.offset
        logging.debug(f"y.shape={y.shape}, y.type={y.dtype}")
        if self.args.debug:
            if np.max(y) > 255:
                logging.warning(f"y[{np.unravel_index(np.argmax(y),y.shape)}]={np.max(y)}")
            if np.min(y) < 0:
                logging.warning(f"y[{np.unravel_index(np.argmin(y),y.shape)}]={np.min(y)}")
        y = np.clip(y, 0, 255).astype(np.uint8)
        #print(dir(Q.denoiser.CoDec))
        y = Q.denoiser.CoDec.filter(self, y)
        output_size = self.decode_write(y)
        #self.BPP = (self.input_bytes*8)/(k.shape[0]*k.shape[1])
        #RMSE = distortion.RMSE(self.encode_read(), y)
        #logging.info(f"RMSE = {RMSE}")
        return output_size

if __name__ == "__main__":
    main.main(parser.parser, logging, CoDec)
