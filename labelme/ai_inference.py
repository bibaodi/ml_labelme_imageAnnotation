# encoding: utf-8
# date: 20190528
# function: 提供对图片进行指定模型的预测功能, 预测结果会在原始图片上面以轮廓线的形式显示
#

import os
import math
import time
import cv2
import os as _os
# cv2 hijacks QT_QPA_PLATFORM_PLUGIN_PATH at import time — restore it to PyQt6's plugins
_qt_plugins = None
for _pkg, _subdir in [('PyQt6', 'Qt6'), ('PyQt5', 'Qt5')]:
    try:
        _qt_plugins = _os.path.join(
            _os.path.dirname(__import__(_pkg).__file__), _subdir, 'plugins', 'platforms'
        )
        if _os.path.isdir(_qt_plugins):
            break
        _qt_plugins = None
    except ImportError:
        pass
if _qt_plugins and _os.path.isdir(_qt_plugins):
    _os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = _qt_plugins
del _os, _qt_plugins, _pkg, _subdir
from ai_edge_litert.interpreter import Interpreter
import numpy as np
import copy
from qtpy import QtCore
from labelme import logger
from labelme import lib
log = logger

ai_config = {
    "use_predictor": False,
    "use_approximate": True,
    "auto_doppler": False,
    "clahe_on_show_image": False,
    "show_heatmap": False
}
ai_label_suffix = "-ai"
human_label_tag = "humanLabeled"


def imagedata_binary2ndarray(image_binary: bytes):
    """
    将以file.read()方式读取的图片数据转化为ndarray格式
    :param image_binary: 图片文件的二进制流
    :return: numpy格式图片
    """
    if image_binary is None:
        return None
    img_array = np.asarray(bytearray(image_binary), dtype=np.uint8)
    image_ndarray = cv2.imdecode(img_array, cv2.IMREAD_UNCHANGED)
    if image_ndarray is None:
        return None
    if len(image_ndarray.shape) == 3:
        image_ndarray = cv2.cvtColor(image_ndarray, cv2.COLOR_BGR2GRAY)
    if image_ndarray.dtype != np.uint8:
        image_ndarray = cv2.normalize(image_ndarray, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return image_ndarray


def imagedata_ndarray2binary(image_ndarray):
    """
    将ndarray的图片转化为文件流
    :param image_ndarray: ndarray格式的图片
    :return: 二进制流图片
    """
    if image_ndarray is None:
        return None
    if image_ndarray.dtype != np.uint8:
        image_ndarray = cv2.normalize(image_ndarray, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    ret, image_binary = cv2.imencode('.png', image_ndarray)
    if ret == True:
        return image_binary
    else:
        return None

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
    img2 = img[..., None] if (len(img.shape) < 3) else img
    r, c, nch = img2.shape
    if size is None:
        size = min(r, c)
    imgr = cv2.resize(img, (size, size), interpolation=interpolation)
    imgr2 = imgr.reshape(size, size, nch)
    return imgr2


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


def image_do_clahe(ori_img):
    """
    对图片进行直方图均衡化, 参数与训练中处理保持一致
    :param ori_img: 原始图片 ndarray
    :return: 均衡化处理后的图片 ndarray
    """
    if ori_img is None:
        return None
    if ori_img.dtype != np.uint8:
        ori_img = cv2.normalize(ori_img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(7, 7))
    img = clahe.apply(ori_img)
    return img


class ImagePreProcess(object):
    """crop image to square multiple of 32 and then resize."""
    def __init__(self, image_data: bytes=None):
        self.image_origin = None
        self.image_processed = None
        self.image_size = None
        self.croped_size = None
        self.origin_size = None
        if image_data is not None:
            self.image_origin = imagedata_binary2ndarray(image_data)
            if self.image_origin is not None:
                self.origin_size = self.image_origin.shape
                log.info(f"image origin shape:{self.origin_size}")

    def crop_image(self, ori_img):
        img = crop_image(ori_img)
        self.croped_size = img.shape
        log.info(f"ori:({self.origin_size}), croped:({self.croped_size})")
        return img

    def resize_image(self, ori_img, dsize):
        img = resize(ori_img, size=dsize)
        log.info(f"ori:({self.image_origin.shape}), resized:({img.shape})")
        return img

    def process_image(self, ori_img=None, do_clahe=True, model_input_size=96):
        if ori_img is None:
            ori_img = self.image_origin
        if ori_img is None:
            log.error("original Image can not be None!")
            return None
        img = self.resize_image(self.crop_image(ori_img), model_input_size)
        if do_clahe:
            img = image_do_clahe(img)[..., None]  # 为了与模型输入一致, 保留最后一维
        self.image_processed = img
        return img


def threshold_on_multi_channel(img, threshs):
    """
    Digitizes image based on probability threshold, each label has invidual threshold.
    Args:
        img (ndarray): Full (n_row, n_col, n_channel) image array
        threshs (list of float): Threshold value between 0 and 1 for multi-mask
    Returns:
        ndarray: Digitized mask array
    """
    ret = np.zeros(img.shape)
    nch = img.shape[-1]
    label_channel_thresh = np.array(threshs)
    if nch == 1:
        ret[:, :, 0] = cv2.threshold(img, threshs[0], 1, cv2.THRESH_BINARY)[1].astype(np.uint8)
    else:
        ret[:, :, :] = np.greater(img, label_channel_thresh).astype(np.uint8)
    return ret


def threshold(img, thresh):
    """
    Digitizes image based on probability threshold.

    Args:
        img (ndarray): (n_row, n_col, n_channel) image data array
        thresh (float): Threshold value between 0 and 1

    Returns:
        ndarray: Digitized mask array
    """
    log.debug(f"img:{img.shape}, threshold:{thresh}")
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
        contours, _ = cv2.findContours(img[:, :, ct].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        img_procssed = img[:, :, ct]
        # for each contour
        mask = np.zeros(img[:, :, ct].shape, dtype=np.uint8)
        min_area = mask.size * min_area_per

        # sort contours by area
        areas = np.array([cv2.contourArea(c) for c in contours])
        if len(areas) == 0:
            continue
        area_idx = np.argsort(areas)[::-1]
        areas = areas[area_idx]
        sorted_contours = [contours[i] for i in area_idx]
        # get rid of small contours
        sorted_contours = [c for c, a in zip(sorted_contours, areas) if a >= min_area]

        if deep_prune:
            # keep no more than two boxes
            if len(sorted_contours) > 1:
                keep_areas = [a for a in areas if a >= min_area]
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

def transfer_mask_from_1d_to_nd(mask_1d, label_dict):
    """
    make mask from 1d(96,96) to nd (96, 96, n)
    """
    for i in range(4):
        print(f"count for {i}={np.sum(mask_1d==i)}")
    ct = 0
    log.debug(f"transfer_mask_from_1d_to_nd: mask_1d.shape={mask_1d.shape}")
    mask_nd = np.zeros(mask_1d.shape[:2] + (len(label_dict), ),
                    dtype=np.uint8)  
    for (key, val) in label_dict.items():  
        if key != 'UncertainZone':
            mask_nd[mask_1d == val, ct] = 1
            ct += 1
    return mask_nd


class ImagePostProcess(object):
    def __init__(self, thresh: dict=None, pc: float=None, cc: bool=None):
        """
        Initialization
        Args:
            thresh :Threshold based on probability value (thresh).dict for label's threshold. e.g({'plaque': 1e-3, 'CA': 0.26})
            pc: Threshold on pixel percentage (pc)
            cc: Remove small connected components (cc)
        """
        self.thresh = None
        self.pc = None
        self.cc = None
        self.background = "_background_"
        labellist = ['CA', 'JV', 'Plaque', '_background_']
        threshs = [0.1, 0.26, 1e-4, 0.26]
        self.default_labels_thresholds = {i: j for i, j in zip(labellist, threshs)}
        if thresh:
            self.thresh = list(thresh.values())
        if pc:
            self.pc = pc
        if cc:
            self.cc = cc
        pass

    def apply_all_thresholds(self, img, p_thresh: dict=None, p_pc: float=None, p_cc: bool=None):
        """
        Apply post processing to images.
        Args:
            img (ndarray): the image's predict array. nrow x xcol x nchannel
            p_thresh :Threshold based on probability value (thresh).dict for label's threshold. e.g({'plaque': 1e-3, 'CA': 0.26})
            p_pc: Threshold on pixel percentage (pc)
            p_cc: Remove small connected components (cc)
        Returns:
            ndarray: processed image array by threshold
        """
        log.debug(f"thresholds dict is :param={p_thresh}, self.param={self.thresh}")
        thresh = list(p_thresh.values()) if p_thresh and isinstance(p_thresh, dict) else self.thresh
        pc = p_pc if p_pc and isinstance(p_pc, float) else self.pc
        cc = p_cc if p_cc and isinstance(p_cc, float) else self.cc
        y_pred_thresh = threshold_on_multi_channel(img, thresh)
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
        log.debug(f"transfer_mask2contour: masks={masks.shape}")
        for i, label in enumerate(labels):
            log.info(f"transfer_mask2contour: order={i, label}")
            if self.background in label:
                continue
            contours, _ = cv2.findContours(masks[:, :, i].astype(np.uint8), cv2.RETR_TREE, cv2.CHAIN_APPROX_TC89_KCOS)
            for contour in contours:
                if epsilon > 0:
                    eps = epsilon * cv2.arcLength(contour, True)
                    approx = cv2.approxPolyDP(contour, eps, True)
                    approx[:, :, 0] += math.ceil(horizontal_displacement)
                    d[label].append(approx)
                else:
                    contour[:, :, 0] += math.ceil(horizontal_displacement)
                    d[label].append(contour)
        for key in d:
            log.info(f"contours: {key}:{len(d[key])}")
        return d


class PredictImage(object):
    def __init__(self, model_file, model_desc_file, labellist, threshs, heatmap_target=None):
        valid_path = lambda x: (True if x and isinstance(x, str) and os.path.isfile(x) else False)
        self.model_file = model_file if valid_path(model_file) else None
        self.model_desc_file = model_desc_file if valid_path(model_desc_file) else None
        self.contours = None
        self.interpreter = None
        self.labellist = None
        self.thresholds = None
        self.output_data = None
        self.img_pre_obj = None
        self.img_post_obj = None
        self.heatmap_target = heatmap_target
        if self.model_file:
            self.interpreter = self.init_model(self.model_file)
            output_details = self.interpreter.get_output_details()
            output_channels = int(output_details[0]['shape'][-1])
            labellist = list(labellist) if isinstance(labellist, list) else []
            threshs = list(threshs) if isinstance(threshs, list) else []
            if len(labellist) < output_channels:
                missing_count = output_channels - len(labellist)
                labellist.extend([f'class_{i}' for i in range(missing_count)])
            if len(threshs) < output_channels:
                missing_count = output_channels - len(threshs)
                threshs.extend([0.2] * missing_count)
            labellist = labellist[:output_channels]
            threshs = threshs[:output_channels]
            if len(threshs) != output_channels:
                log.error("threshs' count  must be equal to output channels' count!")
                return
        else:
            log.error(f"model file:'{model_file}' is not available!")
        self.labellist = labellist if isinstance(labellist, list) else None
        self.thresholds = {i: j for i, j in zip(labellist, threshs)}

    def init_model(self, modelfile):
        # Load TFLite model and allocate tensors.
        interpreter = Interpreter(model_path=modelfile)
        interpreter.allocate_tensors()
        return interpreter

    def process_predict(self, image_data, do_clahe, epsilon=0.01):
        t0 = time.perf_counter()
        interpreter = self.interpreter
        labellist = self.labellist
        # Get input and output tensors.
        input_details = interpreter.get_input_details()
        output_details = interpreter.get_output_details()

        # process image to fit model
        input_shape = input_details[0]['shape']  # [1,96,96,1]
        img_pre_obj = ImagePreProcess(image_data)
        self.img_pre_obj = img_pre_obj
        img = img_pre_obj.process_image(do_clahe=do_clahe, model_input_size=input_shape[1])
        if img is None:
            return -1, "invalid image data for preprocess"
        input_data = img
        try:
            interpreter.set_tensor(input_details[0]['index'], input_data[None].astype(np.float32))
        except Exception as e:
            log.error(str(e))
            return -1, str(e)
        interpreter.invoke()
        # The function `get_tensor()` returns a copy of the tensor data.
        # Use `tensor()` in order to get a pointer to the tensor.
        output_data = interpreter.get_tensor(output_details[0]['index'])[0]  # [1,96,96,4]
        self.output_data = output_data

        log.debug(f"+++++++++++++++++++++++++++++ predict cost: {time.perf_counter() - t0}")
        if not isinstance(self.thresholds, dict):
            errmsg = f"thresholds error: {self.thresholds}"
            log.error(errmsg)
            return -2, errmsg
        if not self.img_post_obj:
            img_post_obj = ImagePostProcess(thresh=self.thresholds, pc=0.005, cc=True)
            self.img_post_obj = img_post_obj
        else:
            img_post_obj = self.img_post_obj
        ##for softmax-begin
        label_dict = {k: labellist.index(k) for k in labellist}
        log.debug(f'use softmax!\nmodel_label_names:{label_dict}')
        output_data = transfer_mask_from_1d_to_nd(np.argmax(output_data, axis=-1), label_dict)
        ##for softmax-end
        y_thre = img_post_obj.apply_all_thresholds(output_data)
        y_resized = img_post_obj.scale_masks(y_thre, img_pre_obj.croped_size[0])
        contours = img_post_obj.transfer_mask2contour(y_resized, labellist,
                                                      (img_pre_obj.origin_size[1] - img_pre_obj.croped_size[1]) / 2,
                                                      epsilon=epsilon)
        log.debug(f"+++++++++++++++++++++++++++++all cost: {time.perf_counter() - t0}")
        return 0, contours

    def get_heatmap(self, target="Plaque"):
        output_data = self.output_data
        img_pre_obj = self.img_pre_obj
        if output_data is None or img_pre_obj is None:
            return None
        if self.heatmap_target:
            target = self.heatmap_target

        base_img = img_pre_obj.crop_image(img_pre_obj.image_origin)
        base_img = cv2.cvtColor(base_img, cv2.COLOR_GRAY2BGR)
        heatmap_image = base_img
        channel_index = 0
        for idx, label in enumerate(self.labellist or []):
            if target in label or label in target:
                channel_index = idx
                break
        if channel_index >= output_data.shape[-1]:
            channel_index = output_data.shape[-1] - 1
        try:
            plaque_predict_data = output_data[:, :, channel_index]
            plaque_predict_data[plaque_predict_data < 0.001] = 0
            plaque_predict_thresholded = plaque_predict_data
            plaque_predict_mask = resize(plaque_predict_thresholded, img_pre_obj.croped_size[0])
            devided = np.max(plaque_predict_mask)
            devided = 1 if 0 == devided else devided
            plaque_predict_mask = (plaque_predict_mask / devided * 255).astype(np.uint8)
            plaque_predict_heatmap = cv2.applyColorMap(plaque_predict_mask, cv2.COLORMAP_HOT)
            plaque_predict_judge = plaque_predict_heatmap > 0
            base_img[plaque_predict_judge] = 0
            #heatmap_image = cv2.addWeighted(base_img, 0.5, plaque_predict_heatmap, 0.5, 125)
            heatmap_image = cv2.add(plaque_predict_heatmap, base_img)
        except Exception as e:
            print(e)
        return heatmap_image


def get_doppler_point(contour, Shape, label, multicolor):
    t0 = time.perf_counter()
    s = []
    if 'CA' in label:  # rect
        rectangle_box2d = cv2.minAreaRect(contour)  # 根据轮廓获取最小矩形
        rectangle = cv2.boxPoints(rectangle_box2d)  # 为了在labelme中显示矩形, 获取矩形的关键点
        print("rectangle:", rectangle)
        sr = Shape(label=label + "rect", multi_color=multicolor)  # 为了显示构造labelme的Shape类型
        for point in rectangle:
            sr.addPoint(QtCore.QPointF(point[0], point[1]))
        sr.close()
        s.append(sr)
        if 1:  # center
            sc = Shape(label=label + "center", multi_color=multicolor)
            print("rectangle_box2d[0]", rectangle_box2d[0])  ## 这就是矩形的中心
            for delta in range(4):
                sc.addPoint(QtCore.QPointF(rectangle_box2d[0][0] + delta - 2, rectangle_box2d[0][1] + delta - 2))  # 为了显示构造labelme的Shape类型, 可以忽略
            sc.close()
            s.append(sc)
        if 1:  # direct
            sl = Shape(label=label + "line", multi_color=multicolor)
            line_temp = cv2.fitLine(contour, cv2.DIST_HUBER, 0, 0.1, 0.01) # 获取趋势曲线
            [vx, vy, cx, cy] = cv2.fitLine(contour, cv2.DIST_L2, 0, 0.01, 0.01) # 获取趋势曲线
            w = 600
            left = QtCore.QPointF(int(cx - vx * w), int(cy - vy * w))  # 曲线的左侧点
            right = QtCore.QPointF(int(cx + vx * w), int(cy + vy * w))  # 曲线的右侧点
            print("point", type(left.x), left.x)
            center = QtCore.QPointF(int(cx - vx * w + 1), int(cy - vy * w + 1))  # 曲线中点
            print("line:", left, right, center)
            sl.addPoint(left)
            sl.addPoint(center)
            sl.addPoint(right)
            sl.close()
            s.append(sl)
    delta = time.perf_counter() - t0
    print("time delta: ", delta)
    return s


def shape2rect(shape):
    try:
        points = [[(qt_points.x(), qt_points.y())] for qt_points in shape.points]
        p = np.array(points).astype(np.float32)
        rect = cv2.boundingRect(p)
    except Exception as e:
        print(str(e))
    return Rectangle(*rect)


class Rectangle(object):
    def __init__(self, x, y, w, h):
        self._x = x
        self._y = y
        self._w = w
        self._h = h

    @property
    def x(self):
        return self._x

    @property
    def y(self):
        return self._y

    @property
    def w(self):
        return self._w

    @property
    def h(self):
        return self._h

    def overlap(self, rect2):
        if (self.x > rect2.x + rect2.w) or (rect2.x > self.x + self.w):
            return 0.0
        if (self.y > rect2.y + rect2.h) or (rect2.y > self.y + self.h):
            return 0.0
        delta_x = min(self.x + self.w, rect2.x + rect2.w) - max(self.x, rect2.x)
        delta_y = min(self.y + self.h, rect2.y + rect2.h) - max(self.y, rect2.y)
        intersection = delta_x * delta_y
        self_area = self.w * self.h
        rect2_area = rect2.w * rect2.h
        return intersection / (self_area + rect2_area - intersection)


class Relation4AnnotaionAndAiPredict(object):
    def __init__(self, overlap_area=0.0):
        self._overlap_area = overlap_area

    @property
    def tn(self):
        return (0, f"正确识别: 没有目标")

    @property
    def tp(self):
        return (1, f"正确识别: 重合面积为{self._overlap_area*100:2.1f}%")

    @property
    def fn(self):
        return (2, f"漏识别?")  # 漏识别

    @property
    def fp(self):
        return (3, f"漏标注???")  # 漏标

    @property
    def fn_fp(self):
        return (4, f"错误识别: 没有识别到正确的位置, 假阳性+假阴性")

    @property
    def tp_part_fp(self):
        return (5, f"部分正确识别: 假阳性, 重合面积为{self._overlap_area*100:2.1f}%")  # 识别到多个, 不是全部都是TP, 存在FP

    @property
    def tp_part_fn(self):
        return (6, f"部分正确识别: 假阴性, 重合面积为{self._overlap_area*100:2.1f}%")  # 识别到一个TP, 存在漏识别FN
    
    @property
    def default(self):
        return (999, f"无意义")


def get_annotation_quality_info(shapes):
    """
    针对一张图片,对比标注与AI的预测, 得到四种情况:
        没标注+没预测=TN; 没标注+预测=FP或漏标; 标注但是没预测=FN; 标注且预测=TP;
    :param shapes: 图片中所有的shape的列表.
    :return: 情况说明
    """
    key_target = "Plaque"
    annotation = []
    ai_prediction = []
    for s in shapes:
        if s.is_generated_by_ai and key_target in s.label:
            ai_prediction.append(s)
        elif not s.is_generated_by_ai and key_target in s.label:
            annotation.append(s)
    count_ai, count_an = len(ai_prediction), len(annotation)
    if count_ai == 0 and count_an == 0:
        ret = Relation4AnnotaionAndAiPredict().tn
    elif count_ai == 0 and count_an != 0:
        ret = Relation4AnnotaionAndAiPredict().fn
    elif count_ai != 0 and count_an == 0:
        ret = Relation4AnnotaionAndAiPredict().fp
    elif count_ai != 0 and count_an != 0:
        if 1 == count_an and count_ai == 1:
            overlap_area = ai_prediction[0].rect.overlap(annotation[0].rect)
            if overlap_area:
                ret = Relation4AnnotaionAndAiPredict(overlap_area).tp
            else:
                ret = Relation4AnnotaionAndAiPredict().fn_fp
        if 1 == count_an and count_ai > 1:
            overlap_area = 0.0
            for s in ai_prediction:
                overlap_area += annotation[0].rect.overlap(s.rect)
            if overlap_area > 0.0:
                ret = Relation4AnnotaionAndAiPredict(overlap_area).tp_part_fp
            else:
                ret = Relation4AnnotaionAndAiPredict().fn_fp
        if 1 == count_ai and count_an > 1:
            overlap_area = 0.0
            for s in annotation:
                overlap_area += ai_prediction[0].rect.overlap(s.rect)
            if overlap_area > 0.0:
                ret = Relation4AnnotaionAndAiPredict(overlap_area).tp_part_fn
            else:
                ret = Relation4AnnotaionAndAiPredict().fn_fp
    return Relation4AnnotaionAndAiPredict().default