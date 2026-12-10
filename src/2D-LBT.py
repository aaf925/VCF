'''Exploiting spatial redundancy with a 2D Learned Block Transform (LBT) of constant block size.

The separable transform is Y = A X A^T and X_hat = C Y C^T, with A and C of
size B x B. A and C are trained for each image, minimizing the reconstruction
error plus (with -L) a coding-gain term. Only C is sent to the decoder.
'''

import io
#from skimage import io as skimage_io # pip install scikit-image
import numpy as np
#import pywt # pip install pywavelets
import os
import math
import torch
import torch.nn as nn
import torch.optim as optim
import logging
import main
import parser
import importlib
import struct

#from DWT import color_dyadic_DWT as DWT
from DCT2D.block_DCT import get_subbands
from DCT2D.block_DCT import get_blocks


import color_transform_functions # from_RGB() and to_RGB() depend on -t

from information_theory import distortion # pip install "information_theory @ git+https://github.com/vicente-gonzalez-ruiz/information_theory"

default_block_size = 8
default_CT = "YCoCg"
disable_subbands = False

#_parser, parser_encode, parser_decode = parser.create_parser(description=__doc__)

parser.parser_encode.add_argument("-B", "--block_size_DCT", type=parser.int_or_str, help=f"Block size (default: {default_block_size})", default=default_block_size)
parser.parser_encode.add_argument("--side_info", type=str, help="File where the trained weights are saved (default: <encoded>.weights.pth)", default=None)
parser.parser_encode.add_argument("--epochs", type=int, help="Number of training epochs (default: %(default)s)", default=1000)
parser.parser_encode.add_argument("--lr", type=float, help="Learning rate (default: %(default)s)", default=1e-3)
parser.parser_encode.add_argument("-t", "--color_transform", type=parser.int_or_str, help=f"Color transform (default: \"{default_CT}\")", default=default_CT)
parser.parser_encode.add_argument("-L", "--Lambda", type=parser.int_or_str, help="Relative weight between the rate and the distortion. If provided (float), the block size is RD-optimized between {2**i; i=1,2,3,4,5,6,7}. For example, if Lambda=1.0, then the rate and the distortion have the same weight. (default: 1e-6)", default=None)
parser.parser_encode.add_argument("-x", "--disable_subbands", action='store_true', help=f"Disable the coefficients reordering in subbands (default: \"{disable_subbands}\")", default=disable_subbands)

parser.parser_decode.add_argument("-B", "--block_size_DCT", type=parser.int_or_str, help=f"Block size (default: {default_block_size})", default=default_block_size)
parser.parser_decode.add_argument("--side_info", type=str, help="File from which the trained weights are loaded (default: <encoded>.weights.pth)", default=None)
parser.parser_decode.add_argument("-t", "--color_transform", type=parser.int_or_str, help=f"Color transform (default: \"{default_CT}\")", default=default_CT)
parser.parser_decode.add_argument("-x", "--disable_subbands", action='store_true', help=f"Disable the coefficients reordering in subbands (default: \"{disable_subbands}\")", default=disable_subbands)

args = parser.parser.parse_known_args()[0]
CT = importlib.import_module(args.color_transform)
# Color transform selected with -t (before, YCoCg was always used).
from_RGB, to_RGB = color_transform_functions.get(args.color_transform, CT)

class LBTModel(nn.Module):
    def __init__(self, block_size):
        super(LBTModel, self).__init__()
        self.block_size = block_size
        self.analysis = nn.Parameter(torch.empty(block_size, block_size))
        self.synthesis = nn.Parameter(torch.empty(block_size, block_size))
        self.reset_weights()

    def reset_weights(self):
        nn.init.normal_(self.analysis, std=0.02)
        nn.init.normal_(self.synthesis, std=0.02)

    def transform(self, x):
        return torch.matmul(torch.matmul(self.analysis, x), self.analysis.t())

    def inverse(self, y):
        return torch.matmul(torch.matmul(self.synthesis, y), self.synthesis.t())

    def forward(self, x):
        y = self.transform(x)
        x_hat = self.inverse(y)
        return x_hat, y

class LearnedBlockTransform:
    def __init__(self, block_size: int, epochs: int = 100, lr: float = 1e-3, lambda_gain: float = 1e-6, qss: float = 1.0):
        self.B = block_size
        self.model = LBTModel(block_size)
        self.mean_val = 0.0
        self.qss = max(float(qss), 1e-6)

        self.epochs = epochs
        self.lr = lr
        self.lambda_gain = lambda_gain

    def encode_image(self, img, side_info_file):
        """
        1. Trains the model with 'img'.
        2. Saves the weights in 'side_info_file'.
        3. Returns the transformed image.
        """
        # --- Step 1: prepare the data ---
        self.model.reset_weights() # Reset the weights to train from scratch
        self.model.train()

        blocks = self._extract_blocks(img)
        X = torch.from_numpy(blocks).float()

        # Mean, to center the data
        self.mean_val = X.mean().item()
        X = X - self.mean_val

        # --- Step 2: training ---
        optimizer = optim.Adam(self.model.parameters(), lr=self.lr)

        for epoch in range(self.epochs):
            optimizer.zero_grad()
            x_hat, y = self.model(X)

            # Loss: MSE + Coding Gain
            mse_loss = torch.mean((x_hat - X)**2)

            if self.lambda_gain > 0:
                variances = torch.var(y, dim=0, unbiased=False) + 1e-6
                rate = 0.5 * torch.log2(2.0 * math.pi * math.e * variances / (self.qss ** 2) + 1e-12)
                coding_gain_loss = torch.mean(torch.clamp(rate, min=0.0))
                loss = mse_loss + self.lambda_gain * coding_gain_loss
            else:
                loss = mse_loss

            loss.backward()
            optimizer.step()

            if (epoch + 1) % max(1, self.epochs // 10) == 0 or epoch == 0:
                if self.lambda_gain > 0:
                    logging.info(f"Epoch [{epoch+1}/{self.epochs}] - Loss {loss.item():.6f} (MSE + Lambda * Bit Rate = {mse_loss.item():.6f} + {self.lambda_gain} * {coding_gain_loss.item():.6f})")
                else:
                    logging.info(f"Epoch [{epoch+1}/{self.epochs}] - Loss {loss.item():.6f} (MSE: {mse_loss.item():.6f})")

        # --- Step 3: save the side information (only the decoder) ---
        # Only the synthesis matrix (inverse transform) and the mean are saved.
        # With the separable transform the side information is B x B instead of
        # B^2 x B^2.
        torch.save({
            'synthesis': self.model.synthesis.detach().cpu(),
            'mean_val': self.mean_val
        }, side_info_file)

        # --- Step 4: encoding (inference) ---
        self.model.eval()
        with torch.no_grad():
            y_coeffs = self.model.transform(X)
            y_numpy = y_coeffs.numpy()

        H, W, C = img.shape
        return self._reconstruct_map(y_numpy, (H, W, C))

    def decode_image(self, coeffs_img, shape, side_info_file):
        """
        1. Loads the weights from 'side_info_file'.
        2. Returns the reconstructed image.
        """
        # --- Step 1: load the model (only the decoder) ---
        if not os.path.exists(side_info_file):
            raise FileNotFoundError(f"Weights file not found: {side_info_file}")

        checkpoint = torch.load(side_info_file)
        with torch.no_grad():
            self.model.synthesis.copy_(checkpoint['synthesis'])
        self.mean_val = checkpoint['mean_val']

        self.model.eval()

        # --- Step 2: decoding ---
        H, W, C = shape
        coeffs = self._extract_blocks(coeffs_img)

        with torch.no_grad():
            Y = torch.from_numpy(coeffs).float()
            x_recon = self.model.inverse(Y)
            # Add the saved mean
            x_recon = x_recon + self.mean_val
            x_numpy = x_recon.numpy()

        return self._reconstruct_map(x_numpy, (H, W, C))

    def _extract_blocks(self, img):
        if img.ndim == 2: img = img[:, :, np.newaxis]
        H, W, C = img.shape
        blocks = []
        for ch in range(C):
            for y in range(0, H, self.B):
                for x in range(0, W, self.B):
                    block = img[y:y+self.B, x:x+self.B, ch]
                    if block.shape[0] < self.B or block.shape[1] < self.B:
                        padded = np.zeros((self.B, self.B))
                        padded[:block.shape[0], :block.shape[1]] = block
                        blocks.append(padded)
                    else:
                        blocks.append(block)
        return np.array(blocks)

    def _reconstruct_map(self, flat_blocks, shape):
        H, W, C = shape
        out = np.zeros(shape, dtype=np.float32)
        idx = 0
        for ch in range(C):
            for y in range(0, H, self.B):
                for x in range(0, W, self.B):
                    ph, pw = min(self.B, H - y), min(self.B, W - x)
                    block_flat = flat_blocks[idx]
                    out[y:y+ph, x:x+pw, ch] = block_flat.reshape(self.B, self.B)[:ph, :pw]
                    idx += 1
        return out

class CoDec(CT.CoDec):

    def __init__(self, args):
        logging.debug("trace")
        super().__init__(args)
        self.block_size = args.block_size_DCT
        logging.debug(f"block_size = {self.block_size}")

        if self.encoding:
            if args.Lambda is not None:
                self.Lambda = float(args.Lambda)
        if args.quantizer == "deadzone":
            self.offset = 128 # Be careful with this
        else:
            self.offset = 0

        epochs = getattr(args, 'epochs', 1000)
        lr = getattr(args, 'lr', 1e-3)
        lambda_gain = 1e-6
        if hasattr(args, 'Lambda') and args.Lambda is not None:
            try:
                lambda_gain = float(args.Lambda)
            except ValueError:
                logging.warning("Invalid Lambda value, using 1e-6")

        # 3. LBT with these parameters
        self.lbt = LearnedBlockTransform(
            self.block_size,
            epochs=epochs,
            lr=lr,
            lambda_gain=lambda_gain,
            qss=getattr(args, "QSS", 1.0)
        )


    def pad_and_center_to_multiple_of_block_size(self, img):
        """
        Pads a 3D NumPy array (RGB image) to the next multiple of a given
        block size in both dimensions, centering the input image in the padded image.

        Parameters:
            img (numpy.ndarray): The input 3D image (height x width x channels).

        Returns:
            numpy.ndarray: The padded 3D image with dimensions as multiples of the block size.
        """
        logging.debug("trace")
        if img.ndim != 3:
            raise ValueError("Input image must be a 3D array (height, width, channels).")

        # Save original shape for later use in removing padding
        self.original_shape = img.shape

        height, width, channels = img.shape

        # Calculate the target dimensions (next multiples of the block size)
        target_height = (height + self.block_size - 1) // self.block_size * self.block_size
        target_width = (width + self.block_size - 1) // self.block_size * self.block_size

        # Calculate padding amounts
        pad_height = target_height - height
        pad_width = target_width - width

        # Distribute the padding equally on both sides (add extra to bottom/right if odd)
        pad_top = pad_height // 2
        pad_bottom = pad_height - pad_top
        pad_left = pad_width // 2
        pad_right = pad_width - pad_left

        # Pad the image with zeros (constant value of 0 for RGB)
        padded_img = np.pad(
            img,
            ((pad_top, pad_bottom), (pad_left, pad_right), (0, 0)),  # No padding for channels
            mode='constant',
            constant_values=0
        )

        return padded_img

    def remove_padding(self, padded_img):
        """
        Removes the padding from a padded 3D image, returning the original centered image.

        Parameters:
            padded_img (numpy.ndarray): The padded 3D image (height x width x channels).

        Returns:
            numpy.ndarray: The original 3D image with padding removed.
        """
        logging.debug("trace")
        if padded_img.ndim != 3:
            raise ValueError("Padded image must be a 3D array (height, width, channels).")

        if self.original_shape is None:
            raise ValueError("Original shape is not set. Pad the image first.")

        original_height, original_width, _  = self.original_shape
        padded_height, padded_width, _ = padded_img.shape

        # Calculate the padding amounts
        pad_height = padded_height - original_height
        pad_width = padded_width - original_width

        # Calculate the slices to extract the original image
        pad_top = pad_height // 2
        pad_left = pad_width // 2

        # Slice to remove padding and recover the original image
        unpadded_img = padded_img[
            pad_top:pad_top + original_height,
            pad_left:pad_left + original_width,
            :
        ]

        return unpadded_img

    def encode_fn(self, in_fn, out_fn):
        logging.debug("trace")
        logging.debug(f"in_fn = {in_fn}")
        logging.debug(f"out_fn = {out_fn}")

        #
        # Read the image.
        #
        img = self.encode_read_fn(in_fn).astype(np.float64)

        #
        # Images must have a size multiple of 8.
        #
        self.original_shape = img.shape
        padded_img = self.pad_and_center_to_multiple_of_block_size(img)
        if padded_img.shape != img.shape:
            logging.debug(f"Padding image from dimensions {img.shape} to new dimensions: {padded_img.shape}")
        with open(f"{out_fn}_shape.bin", "wb") as file:
            file.write(struct.pack("iii", *self.original_shape))
        img = padded_img

        #
        # Provides numerical stability to the DCT.
        #
        img -= self.offset
        logging.debug(f"Input to color-DCT with range [{np.min(img)}, {np.max(img)}]")

        #
        # Color transform.
        #
        CT_img = from_RGB(img)

        #
        # Spatial transform (LBT).
        #
        if self.args.side_info is not None:
            side_info_path = self.args.side_info
        else:
            side_info_path = f"{out_fn}.weights.pth"

        logging.debug(f"Saving the LBT weights in: {side_info_path}")

        DCT_img = self.lbt.encode_image(CT_img, side_info_path)


        #
        # Coefficients reordering in subbands. Improves entropy
        # coding.
        if args.disable_subbands:
            decom_img = DCT_img
        else:
            decom_img = get_subbands(DCT_img, self.block_size, self.block_size)

        #
        # Quantization.
        #
        #decom_k = self.quantize_DCT(decom_img)
        #print("----------------->", self.QSS)
        decom_k = self.quantize_decom(decom_img, out_fn)

        #
        # Make the quantization indexes positive.
        #
        decom_k += self.offset
        logging.debug(f"decom_k[{np.unravel_index(np.argmax(decom_k),decom_k.shape)}]={np.max(decom_k)}")
        logging.debug(f"decom_k[{np.unravel_index(np.argmin(decom_k),decom_k.shape)}]={np.min(decom_k)}")
        if self.args.debug:
            if np.max(decom_k) > 255:
                logging.warning(f"decom_k[{np.unravel_index(np.argmax(decom_k),decom_k.shape)}]={np.max(decom_k)}")
            if np.min(decom_k) < 0:
                logging.warning(f"decom_k[{np.unravel_index(np.argmin(decom_k),decom_k.shape)}]={np.min(decom_k)}")
        #decom_k[0:subband_y_size, 0:subband_x_size, 0] -= 128

        #
        # Compress in memory.
        #
        decom_k = np.clip(decom_k, 0, 255)
        decom_k = decom_k.astype(np.uint8)
        #print("----------_", decom_k, decom_k.shape)
        #decom_k = np.clip(decom_k, 0, 255).astype(np.uint8)
        decom_k = self.compress(decom_k)

        #
        # Write the code-stream.
        #
        output_size = self.encode_write_fn(decom_k, out_fn)
        #self.BPP = (self.total_output_size*8)/(img.shape[0]*img.shape[1])
        #return rate
        return output_size

    def encode(self, in_fn=None, out_fn=None):
        # By default, -o and -e.
        if in_fn is None:
            in_fn = self.args.original
        if out_fn is None:
            out_fn = self.args.encoded
        return self.encode_fn(in_fn, out_fn)

    def decode_fn(self, in_fn, out_fn):
        logging.debug("trace")
        logging.debug(f"in_fn = {in_fn}")
        logging.debug(f"out_fn = {out_fn}")

        #
        # Read the code-stream.
        #
        decom_k = self.decode_read_fn(in_fn)
        with open(f"{in_fn}_shape.bin", "rb") as file:
            self.original_shape = struct.unpack("iii", file.read(12))

        #
        # Decompress the indexes.
        #
        decom_k = self.decompress(decom_k)
        logging.debug(f"original_shape={self.original_shape}, current_shape={decom_k.shape}")

        #
        # Restore original range of the quantization indexes.
        #
        decom_k = decom_k.astype(np.int16)
        #print("----------_", decom_k, decom_k.shape)
        #subband_y_size = int(decom_k.shape[0]/self.block_size)
        #subband_x_size = int(decom_k.shape[1]/self.block_size)
        decom_k -= self.offset

        #
        # Dequantize the indexes to generate the coefficients (by
        # subbands).
        #
        #decom_k[0:subband_y_size, 0:subband_x_size, 0] += 128
        #decom_y = self.dequantize_DCT(decom_k)
        decom_y = self.dequantize_decom(decom_k, in_fn)

        #print(decom_y, decom_y.shape)
        if args.disable_subbands:
            DCT_y = decom_y
        else: # TO DO: replace it
            DCT_y = get_blocks(decom_y, self.block_size, self.block_size)

        #
        # Inverse spatial transform.
        if self.args.side_info is not None:
            side_info_path = self.args.side_info
        else:
            side_info_path = f"{in_fn}.weights.pth"

        logging.debug(f"Loading the LBT weights from: {side_info_path}")

        CT_y = self.lbt.decode_image(DCT_y, DCT_y.shape, side_info_path)

        #
        # Restore the original size of the image.
        #
        CT_y = self.remove_padding(CT_y)

        #
        # Restore the RGB domain.
        #
        y = to_RGB(CT_y)

        #
        # Restore the original range of values.
        #
        y += self.offset
        if self.args.debug:
            if np.max(y) > 255:
                logging.warning(f"y[{np.unravel_index(np.argmax(y),y.shape)}]={np.max(y)}")
            if np.min(y) < 0:
                logging.warning(f"y[{np.unravel_index(np.argmin(y),y.shape)}]={np.min(y)}")

        #
        # Write the image.
        #
        y = np.clip(y, 0, 255).astype(np.uint8)
        output_size = self.decode_write_fn(y, out_fn)
        return output_size

    def decode(self, in_fn=None, out_fn=None):
        # By default, -e and -d.
        if in_fn is None:
            in_fn = self.args.encoded
        if out_fn is None:
            out_fn = self.args.decoded
        return self.decode_fn(in_fn, out_fn)

    def quantize_decom(self, decom, fn="/tmp/encoded"):
        '''Quantize the coefficients. fn is the prefix of the files
        used by the quantizer (for example, the codebook).'''
        logging.debug("trace")
        decom_k = self.quantize_fn(decom, fn)
        return decom_k

    def dequantize_decom(self, decom_k, fn="/tmp/encoded"):
        logging.debug("trace")
        decom_y = self.dequantize_fn(decom_k, fn)
        return decom_y

if __name__ == "__main__":
    #parser.description = __doc__
    #parser.parser.description = __doc__
    #parser.description = "Description"
    main.main(parser.parser, logging, CoDec)
    #main.main(_parser, logging, CoDec)
