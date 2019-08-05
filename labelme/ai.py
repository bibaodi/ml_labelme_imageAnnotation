# encoding: utf-8
# date: 20190528
# function: 提供对图片进行指定模型的预测功能, 预测结果会在原始图片上面以轮廓线的形式显示

import os
import math
import time
import cv2
import tensorflow as tf
import numpy as np
import copy
from labelme import logger
from labelme import lib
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
    def __init__(self, image_data=None, model_image_size=96, do_clahe=False):
        self.image_origin = None
        self.image_processed = None
        self.image_size = model_image_size
        self.croped_size = None
        self.origin_size = None
        if image_data:
            image_binary = copy.deepcopy(image_data)
            img_array = np.asarray(bytearray(image_binary), dtype=np.uint8)
            self.image_origin = cv2.imdecode(img_array, cv2.IMREAD_GRAYSCALE)
            self.origin_size = self.image_origin.shape
            log.info(f"image origin shape:{self.origin_size}")
            self.image_processed = crop_image(self.image_origin)
            self.croped_size = self.image_processed.shape
            log.info(f"ori:({self.origin_size}), croped:({self.croped_size})")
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

    def prepare_session(self):
        self.sess = tf.Session(graph=self.graph)

    def predict(self, x_img):
        """
        Predict on a array of images
        Args:
            x_img (np.ndarray): Input n_image x nrow x ncol x nch image
        Returns:
            np.ndarray: nrow x ncol x nch mask prediction probability
        """
        if self.sess:
            ypred = self.sess.run(self.y, feed_dict={self.x: x_img[None]})[0]
        if self.output_type == 'classifier':
            return ypred.flatten()
        return ypred


def threshold(img, thresh):
    """
    Digitizes image based on probability threshold.

    Args:
        img (ndarray): (n_row, n_col, n_channel) image data array
        thresh (float): Threshold value between 0 and 1

    Returns:
        ndarray: Digitized mask array
    """
    log.info(f"img:{img.shape}, threshold:{thresh}")
    thresholded_img = np.zeros(img.shape)
    nch = img.shape[-1]
    if nch == 1:
        thresholded_img[:, :, 0] = cv2.threshold(img, thresh, 1, cv2.THRESH_BINARY)[1].astype(np.uint8)
    else:
        thresholded_img[:, :, :] = cv2.threshold(img, thresh, 1, cv2.THRESH_BINARY)[1].astype(np.uint8)
    return thresholded_img


def threshold_on_pixel_count(img, pc=0.005):
    """
    Threshold images on percentage of non-zero pixels. Zero out masks with
    pixel_percentage < pc.

    Args:
        img (ndarray): (n_row, n_col, n_channel) image array
        pc (float): Percentage of non-zero pixels

    Returns:
        ndarray: Filtered masks based on pixel count.
    """
    if not 0 < pc < 1:
        raise ValueError('pc must be in [0,1]')

    pixel_per = np.array(np.sum(img)/img.size)
    log.debug(f"pixel: {pixel_per.shape, pixel_per}")
    img[pixel_per < pc] = 0
    return img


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
    log.info(f"prune_components: img{img.shape}")
    nch = img.shape[-1]
    masks = np.zeros_like(img)
    for ct in range(nch):
        img_procssed, contours, _ = cv2.findContours(img[:, :, ct].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        # for each contour
        mask = np.zeros(img_procssed.shape, dtype=np.uint8)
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
    return np.array(np.sum(masks, axis=(0, 1, 2)) > 0, dtype=np.uint8)


def get_model_files_path(model_files):
    """
    将配置文件中的模型参数转化为绝对路径. 默认为放置到models文件夹中
    :param model_files: list类型, 包含两个字符串用于指定模型文件的名字
    :return: model_files: list类型, 变成绝对路径后的文件路径
    """
    valid_str = lambda x: (True if x and isinstance(x, str) else False)
    abs_exist_path = lambda x: True if os.path.isabs(x) and os.path.isfile(x) else False
    model_path = os.path.join(os.path.dirname(lib.here), "models")
    for i, x in enumerate(model_files):
        model_files[i] = x if valid_str(x) and abs_exist_path(x) else os.path.join(model_path, x)
    return model_files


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
        self.background = "_background_"
        if thresh and isinstance(thresh, float):
            self.thresh = thresh
        if pc and isinstance(pc, float):
            self.pc = pc
        if cc and isinstance(cc, bool):
            self.cc = cc
        pass

    def apply_all_thresholds(self, img, p_thresh=None, p_pc=None, p_cc=None):
        """
        Apply post processing to images.
        Args:
            img (ndarray): the image's predict array. nrow x xcol x nchannel
            p_thresh :Threshold based on probability value (thresh)
            p_pc: Threshold on pixel percentage (pc)
            p_cc: Remove small connected components (cc)
        Returns:
            ndarray: processed image array by threshold
        """

        thresh = p_thresh if p_thresh and isinstance(p_thresh, float) else self.thresh
        pc = p_pc if p_pc and isinstance(p_pc, float) else self.pc
        cc = p_cc if p_cc and isinstance(p_cc, float) else self.cc
        y_pred_thresh = threshold(img, thresh)
        y_pred_thresh = threshold_on_pixel_count(y_pred_thresh, pc)
        if cc:
            y_pred_thresh = np.array(prune_components(img=y_pred_thresh, min_area_per=0.002,
                                                      deep_prune=False).reshape(y_pred_thresh.shape))
        log.info(f"apply threshold: img={y_pred_thresh.shape}")

        return y_pred_thresh

    def scale_masks(self, masks, size, interpolation=cv2.INTER_NEAREST):
        """ Resize masks

        Args:
            masks (ndarray): Single image's masks array
            size (int): Targe output size
            interpolation (int): Interpolation method

        Returns:
            ndarray: Resized masks array
        """
        return np.dstack([resize(masks[..., ii][..., None], size=size, interpolation=interpolation)
                          for ii in range(masks.shape[-1])])

    def transfer_mask2contour(self, masks, labels, horizontal_displacement, epsilon: float):
        """ Get contours from masks
        Args:
            masks (ndarray): Single image's masks array
            labels (list): the list of labeles, order must equivalent to the model's output
            horizontal_displacement(float): the black edge in horizontal side
            epsilon: Parameter specifying the approximation accuracy.
        Returns:
            dict: The dict is all labels and contours, each label contain a list to contours
        """
        d = {key: [] for key in labels}
        log.info(f"masks={masks.shape}")
        for i, label in enumerate(labels):
            if self.background in label:
                continue
            _, contours, _ = cv2.findContours(masks[:, :, i].astype(np.uint8), cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                if epsilon > 0:
                    eps = epsilon * cv2.arcLength(contour, True)
                    approx = cv2.approxPolyDP(contour, eps, True)
                    approx[:, :, 0] += math.ceil(horizontal_displacement)
                    d[label].append(approx)
                else:
                    approx[:, :, 0] += math.ceil(horizontal_displacement)
                    d[label].append(contour)
        for key in d:
            log.info(f"contours: {key}:{len(d[key])}")
        return d
        pass


class PredictImage(object):
    def __init__(self, model_file, model_desc_file, model_image_size: int):
        valid_path = lambda x: (True if x and isinstance(x, str) and os.path.isfile(x) else False)
        self.model_file = model_file if valid_path(model_file) else None
        self.model_desc_file = model_desc_file if valid_path(model_desc_file) else None
        self.model_image_size = model_image_size if isinstance(model_image_size, int) and model_image_size > 0 else None
        self.contours = None
        self.runner = None
        if self.model_file and self.model_image_size:
            self.init_model()
        else:
            log.error(f"model file:'{model_file}' is not available!")

    def init_model(self):
        runner = SegmentationRunner()
        runner.load_model(self.model_file, self.model_image_size)
        runner.prepare_session()
        self.runner = runner

    def process_predict(self, image_data, epsilon=0.01):
        if not self.runner:
            log.error(f"runner is not available")
            return None
        t0 = time.perf_counter()
        pre = ImagePreProcess(image_data, model_image_size=self.model_image_size)
        delta = time.perf_counter() - t0
        t0 = time.perf_counter()
        log.debug(f"+++++++++++++++++++++++++++++ pre cost: {delta}")
        y = self.runner.predict(pre.image_processed)
        delta = time.perf_counter() - t0
        t0 = time.perf_counter()
        log.debug(f"+++++++++++++++++++++++++++++ predict cost: {delta}")
        post = ImagePostProcess(thresh=0.26, pc=0.005, cc=True)
        y_thre = post.apply_all_thresholds(y)
        y_resized = post.scale_masks(y_thre, pre.croped_size[0])
        labellist = ['颈动脉:CA', '颈静脉:JV', '斑块:Plaque', '_background_']
        contours = post.transfer_mask2contour(y_resized, labellist, (pre.origin_size[1] - pre.croped_size[1])/2,
                                              epsilon=epsilon)

        delta = time.perf_counter() - t0
        log.debug(f"+++++++++++++++++++++++++++++ post cost: {delta}")
        return contours

from PyQt5 import QtCore
import time

def get_doppler_point(contour, Shape, label, multicolor):
    t0 = time.perf_counter()
    s = []
    if 'CA' in label:  # rect
        rectangle_box2d = cv2.minAreaRect(contour)
        rectangle = cv2.boxPoints(rectangle_box2d)
        print("rectangle:", rectangle)
        sr = Shape(label=label + "rect", multi_color=multicolor)
        for point in rectangle:
            sr.addPoint(QtCore.QPointF(point[0], point[1]))
        sr.close()
        s.append(sr)
        if 1:  # center
            sc = Shape(label=label + "center", multi_color=multicolor)
            print("rectangle_box2d[0]", rectangle_box2d[0])
            for delta in range(4):
                sc.addPoint(QtCore.QPointF(rectangle_box2d[0][0] + delta - 2, rectangle_box2d[0][1] + delta - 2))
            sc.close()
            s.append(sc)
        if 1:  # direct
            sl = Shape(label=label + "line", multi_color=multicolor)
            line_temp = cv2.fitLine(contour, cv2.DIST_HUBER, 0, 0.1, 0.01)
            [vx, vy, cx, cy] = cv2.fitLine(contour, cv2.DIST_L2, 0, 0.01, 0.01)
            w = 600
            left = QtCore.QPointF(int(cx - vx * w), int(cy - vy * w))
            right = QtCore.QPointF(int(cx + vx * w), int(cy + vy * w))
            print("point", type(left.x), left.x)
            center = QtCore.QPointF(int(cx - vx * w + 1), int(cy - vy * w + 1))
            print("line:", left, right, center)
            sl.addPoint(left)
            sl.addPoint(center)
            sl.addPoint(right)
            sl.close()
            s.append(sl)
    delta = time.perf_counter() - t0
    print("time delta: ", delta)
    return s



