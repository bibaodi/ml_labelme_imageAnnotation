# encoding: utf-8
# date: 20190528
# function: 提供对图片进行指定模型的预测功能, 预测结果会在原始图片上面以轮廓线的形式显示

import os
import math
import cv2
import tensorflow as tf
import numpy as np
import copy
from labelme import logger
log = logger


def resize(img: np.ndarray, size: int=None, interpolation: int=cv2.INTER_AREA) -> np.ndarray:
    """
    Returns a square resized image using `cv2.resize`

    Args:
        img (ndarray): Single image array.
        size (int): Optional output size (otherwise uses minimum or rows and cols)
        interpolation (int): cv2 interpolation method (default cv2.INTER_AREA)

    Returns:
        ndarray: resized image array
    """
    img = img[..., None] if (len(img.shape) < 3) else img
    r, c, nch = img.shape
    if size is None:
        size = min(r, c)
    return cv2.resize(img, (size, size), interpolation=interpolation).reshape(size, size, nch)


def crop(img: np.ndarray, row_start: int, col_start: int, size: int) -> np.ndarray:
    """
    Crop image to size `size` starting from row `row_start` and column `col_start`.

    Args:
        img (ndarray): Single image array.
        row_start (int): Starting row for crop (new rows row_start:row_start+size)
        col_start (int): Starting column for crop (new cols col_start:col_start+size)
        size (int): Cropped image size (assumed square)

    Returns:
        ndarray: `size` x `size` cropped image
    """
    return img[row_start:row_start + size, col_start:col_start + size]


def crop_image(image: np.ndarray):
    """
    为了将图片裁剪成方的, 判断出图片是横向还是纵向,如果是横向的切掉水平方向两侧的黑边,以短边为size,然后进行裁剪.
    Args:
        image (ndarray): Single image array.
    Returns:
        ndarray: `size` x `size` cropped image
    """
    r, c = image.shape[:2]
    row_start = 0
    if r >= c:
        col_start = 0
        size = c
    else:
        s = np.mean(image, axis=0)
        ind = np.argwhere(s > 3)
        column_without_black_edge = ind.shape[0]
        size = r if r < column_without_black_edge else column_without_black_edge
        col_start = int(math.ceil((c - size) / 2))
    return crop(image, row_start, col_start, size)


class ImagePreProcess(object):
    """crop image to square multiple of 32 and then resize."""
    def __init__(self, image_data=None, model_size=96, do_clahe=False):
        self.image_origin = None
        self.image_processed = None
        self.image_size = model_size
        if image_data:
            image_binary = copy.deepcopy(image_data)
            img_array = np.asarray(bytearray(image_binary), dtype=np.uint8)
            self.image_origin = cv2.imdecode(img_array, cv2.IMREAD_GRAYSCALE)
            log.info(f"image shape:{self.image_origin.shape}")
            self.image_processed = crop_image(self.image_origin)
            log.info(f"ori:({self.image_origin.shape}), croped:({self.image_processed.shape})")
            self.image_processed = resize(self.image_processed, size=96)
            log.info(f"ori:({self.image_origin.shape}), resized:({self.image_processed.shape})")
            if do_clahe:
                clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(7, 7))
                self.image_processed = clahe.apply(self.image_processed)[..., None]

    def convert_image(self, ):
        pass


def load_graph(frozen_graph_filename):
    """ Load tensorflow graph from protobuffer file.

    Args:
        frozen_graph_filename (str): Full path to frozen pb file

    Returns:
        tensorflow graph
    """
    with tf.gfile.GFile(frozen_graph_filename, "rb") as f:
        graph_def = tf.GraphDef()
        graph_def.ParseFromString(f.read())
    with tf.Graph().as_default() as graph:
        tf.import_graph_def(graph_def, name="prefix")
    return graph


class SegmentationRunner(object):
    """
    Load model for predicting.
    `load_model` will load network model from proto buffer file.
    `predict` will predict on a single image
    """

    def __init__(self, output_type='mask'):
        """
        Initialize
        Args:
            output_type (str): 'classifier' for image-level probability, 'mask' for pixel-level probability
        """
        self.img_size = None
        self.sess = None
        self.graph = None
        self.x = None
        self.y = None
        if output_type not in ['mask', 'classifier']:
            raise ValueError(f'Unknown output_type {output_type}. Must be either mask or classifier')
        self.output_type = output_type

    def load_model(self, model_file, img_size=416):
        """
        Load model into memory.
        Args:
            model_file (str): Model file
            img_size (int): image size
        """
        self.img_size = img_size
        if not os.path.isfile(model_file):
            raise ValueError("Model file not exist!")
        if img_size % 32 != 0:
            raise ValueError('Input image shape must be divisible by 32')
        if img_size not in [96, 128, 160, 224, 416]:
            raise ValueError('Input size must be in [96, 128, 160, 224, 416] for segmentation')
        self.graph = load_graph(model_file)
        ops = self.graph.get_operations()
        self.x, self.y = ops[0].outputs[0], ops[-1].outputs[0]

    def predict(self, x_img):
        """
        Predict on a array of images
        Args:
            x_img (np.ndarray): Input n_image x nrow x ncol x nch image
        Returns:
            np.ndarray: nrow x ncol x nch mask prediction probability
        """
        with tf.Session(graph=self.graph) as sess:
            ypred = sess.run(self.y, feed_dict={self.x: x_img[None]})[0]
        if self.output_type == 'classifier':
            return ypred.flatten()
        return ypred

def threshold(imgs, thresh):
    """
    Digitizes image based on probability threshold.

    Args:
        imgs (ndarray): Full (n_image, n_row, n_col, n_channel) image array
        thresh (float): Threshold value between 0 and 1

    Returns:
        ndarray: Digitized mask array
    """
    ret = np.zeros(imgs.shape)
    nch = imgs.shape[-1]
    for ct, img in enumerate(imgs):
        if nch == 1:
            ret[ct, :, :, 0] = cv2.threshold(img, thresh, 1, cv2.THRESH_BINARY)[1].astype(np.uint8)
        else:
            ret[ct, :, :, :] = cv2.threshold(img, thresh, 1, cv2.THRESH_BINARY)[1].astype(np.uint8)
    return ret


def threshold_on_pixel_count(imgs, pc=0.005):
    """
    Threshold images on percentage of non-zero pixels. Zero out masks with
    pixel_percentage < pc.

    Args:
        imgs (ndarray): Full (n_image, n_row, n_col, n_channel) image array
        pc (float): Percentage of non-zero pixels

    Returns:
        ndarray: Filtered masks based on pixel count.
    """
    if not 0 < pc < 1:
        raise ValueError('pc must be in [0,1]')

    pixel_per = np.array([np.sum(y)/y.size for y in imgs])
    imgs[pixel_per<pc] = 0
    return imgs


def prune_components(img, min_area_per=0.002, deep_prune=True):
    """
    Post processing step to prune away small patches and ouput a convex
    hull of (at most) the two largest patches

    Args:
        img (np.ndarray): nrow x ncol x nchan thresholded input mask
        min_area_per (float): Minimum area percentage (i.e. patch area / image area) to be kept
        deep_prune : False - only reomve area smaller than min_area

    Returns:
        np.ndarray: Output mask
    """

    nch = img.shape[-1]
    masks = np.zeros_like(img)
    for ct in range(nch):
        # get contours from image
        image, contours, hier = cv2.findContours(img[:, :, ct].astype(np.uint8), cv2.RETR_EXTERNAL,
                                                 cv2.CHAIN_APPROX_SIMPLE)

        # for each contour
        mask = np.zeros(image.shape, dtype=np.uint8)

        min_area = mask.size * min_area_per

        # sort contours by area
        areas = np.array([cv2.contourArea(c) for c in contours])
        area_idx = np.argsort(areas)[::-1]
        areas = areas[area_idx]
        sorted_contours = np.array([c for c in contours])[area_idx]

        # get rid of small contours
        sorted_contours = np.array(sorted_contours)[areas >= min_area]

        if deep_prune:
            # keep no more than two boxes
            if len(sorted_contours) > 1:
                keep_areas = areas[areas > min_area]
                ratio = keep_areas[1] / keep_areas[0]
                sorted_contours = sorted_contours[:2] if ratio > 0.3 else [sorted_contours[0]]

            for cnt in sorted_contours:
                # get convex hull
                hull = cv2.convexHull(cnt)
                cv2.drawContours(mask, [hull], -1, 1, -1)

        else:
            for cnt in sorted_contours:
                cv2.drawContours(mask, [cnt], -1, 1, -1)

        masks[..., ct] = mask

    return masks

def get_labels_from_mask(masks):
    """
    Get binary labels from input segmentation masks.
    Masks must be 0's and 1's only
    """
    return np.array(np.sum(masks, axis=(1, 2, 3)) > 0, dtype=np.uint8)


class ImagePostProcess(object):
    def __init__(self, thresh, pc, cc):
        """
        Initialization
        Args:
            thresh :Threshold based on probability value (thresh)
            pc: Threshold on pixel percentage (pc)
            cc: Remove small connected components (cc)
        """
        self.thresh = None
        self.pc = None
        self.cc = None
        if thresh and isinstance(thresh, float):
            self.thresh = thresh
        if pc and isinstance(pc, float):
            self.pc = pc
        if cc and isinstance(cc, bool):
            self.cc = cc
        pass

    def apply_all_thresholds(self, img, thresh=0.26, pc=0.01, cc=True):
        """
        Apply post processing to images.
        Args:
            img (ndarray): the image's predict array. nrow x xcol x nchannel
            thresh :Threshold based on probability value (thresh)
            pc: Threshold on pixel percentage (pc)
            cc: Remove small connected components (cc)
        Returns:
            ndarray: processed image array by threshold
        """
        Y_pred_thresh = threshold(img, thresh)
        Y_pred_thresh = threshold_on_pixel_count(Y_pred_thresh, pc)
        if cc:
            Y_pred_thresh = np.array(
                list(map(lambda x: prune_components(img=x, min_area_per=0.002, deep_prune=False).reshape(x.shape),
                         Y_pred_thresh)))
        y_thresh_labels = get_labels_from_mask(Y_pred_thresh)

        return Y_pred_thresh, y_thresh_labels

    def resize_masks(self):
        pass

    def transfer_mask2contour(self):
        pass
    