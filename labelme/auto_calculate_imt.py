# encoding: utf-8
# date: 20200317
# function: 针对CA的下壁存在IMT的情况，进行自动IMT的轮廓标注。在Rectangle中自动收缩。
# algorithm:
#   1. 图片以灰度图(GrayScale)进行展示，在整个图片中选区rectangle，要求rectangle中包含明亮连续的IMT;
#   2. 水平方向计算梯度;
#   3. 垂直方向采用两个magic-number进行判断记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
#   4. 连接获取的上升沿的各个点为曲线， 得到内膜曲线+中膜曲线
#   5. 将获取的内模曲线的点+中膜曲线的点组合为多边形。可以得到厚度以及边界。
import os
import cv2
import matplotlib.pyplot as plt
import numpy as np
import scipy.signal
import math


def _getDistance(pointX, pointY, lineX1, lineY1, lineX2, lineY2):
    """
        点到直线距离
    """
    a = lineY2 - lineY1
    b = lineX1 - lineX2
    c = lineX2 * lineY1 - lineX1 * lineY2
    dis = (math.fabs(a * pointX + b * pointY + c)) / (math.pow(
        a * a + b * b, 0.5))
    return dis


def getDistance(point, line):
    return _getDistance(point[0], point[1], line[0][0], line[0][1], line[1][0], line[1][1])

def calculate_imt_edge_v001(img_roi: np.ndarray, edge_type:int):
    """
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
        edge_type: 想要获取的轮廓的类型
    output:
        ndarray: imt的轮廓点集 
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5))
    roi_height, roi_width = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_width/2)]
    conv_kernel_gradient = np.array([1, -1])
    conv_kernel_filter = np.array([0.1,0.4,0,0.4,0.1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)

    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_width) # 内膜内沿线
    media_line = np.zeros(roi_width) # 中膜外沿线
    for i in range(roi_width):
        vertical_line = std_normal_dist_img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same')

        line_gradient_cliped = line_gradient #line_gradient.clip(0.0, 0.4)

        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(roi_height):
            grad_value = line_gradient_cliped[j]
            if (grad_value > thre_hi and trigger):
                line_gradient_cliped[j] = 1.0
                trigger = False
                if 0 == trigger_timer:
                    intima_line[i] = j
                elif 1 == trigger_timer:
                    media_line[i] = j
                trigger_timer += 1
            else:
                if grad_value <= thre_low:
                    trigger = True
                line_gradient_cliped[j] = 0.0
        #TODO 下面将原图进行再写,为了查看叠加效果的代码是可以去掉的.
        std_normal_dist_img[:, i] = line_gradient_cliped
    #print(f"int={intima_line}; media={media_line}")
    #  过滤 intima_line, media_line
    intima_line_s = scipy.signal.convolve(intima_line, conv_kernel_filter, mode='same')
    media_line_s = scipy.signal.convolve(media_line, conv_kernel_filter, mode='same')
    b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    intima_line2 = scipy.signal.filtfilt(b,a,intima_line_s)
    media_line2 = scipy.signal.filtfilt(b,a,media_line_s)
    #TODO 将intima 转化为opencv 的contours
    ##
    height = roi_height
    std_normal_dist_img *=255
    contour_mask = cv2.cvtColor(std_normal_dist_img.astype(np.uint8), cv2.COLOR_GRAY2BGR)
    contour_mask[..., 0] = 0
    result_img = cv2.add(cv2.cvtColor(img_roi, cv2.COLOR_GRAY2BGR), contour_mask)

    ret_img2 = np.zeros(img_roi.shape).astype(np.uint8)
    for i , v in enumerate(intima_line):
        #print(f"i={i}, v={v}")
        ret_img2[int(v)][i] = 255
    for i,v in enumerate(media_line):
        ret_img2[int(v)][i] = 255
    ret_img2_mask = cv2.cvtColor(ret_img2, cv2.COLOR_GRAY2BGR)
    ret_img2_mask[..., 0] = 0
    result_img2 = cv2.add(cv2.cvtColor(img_roi, cv2.COLOR_GRAY2BGR), ret_img2_mask)

    plt.subplot(331), plt.imshow(img_roi, 'gray'),plt.title('origin')
    plt.subplot(332), plt.imshow(img_roi_blured, 'gray'), plt.title('filtered')
    plt.subplot(333), plt.imshow(result_img), plt.title('diejia')

    plt.subplot(334), plt.plot(vertical_line,'r',line_gradient_cliped,'b'),plt.title('Project/Grad')
    plt.subplot(335), plt.plot(intima_line,'r',media_line,'b'),plt.ylim((height,0)),plt.title('intima/media')
    plt.subplot(336), plt.plot(intima_line_s, 'r', media_line_s, 'b'), plt.ylim((height, 0)), plt.title('intimaS/mediaS')

    plt.subplot(337), plt.plot(intima_line2, 'r', media_line2, 'b'), plt.ylim((height, 0)), plt.title('intima1/media1')
    plt.subplot(338), plt.imshow(result_img2), plt.title('diejia2')
    plt.show()
    ###
    if 2 == edge_type:
        return (intima_line2, media_line2)
    elif 1 == edge_type:
        return (intima_line_s, media_line_s)
    else:
        return (intima_line, media_line)


def calculate_imt_edge_v002_debug(img_roi: np.ndarray, edge_type:int):
    """
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
        edge_type: 想要获取的轮廓的类型
    output:
        list of ndarry: imt的两条像素线(intima, media)
        int: 最大厚度的像素数量 
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5))
    roi_height, roi_width = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_width/2)]
    conv_kernel_gradient = np.array([1, -1])
    conv_kernel_filter = np.array([0.1,0.4,0,0.4,0.1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)

    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_width) # 内膜内沿线
    media_line = np.zeros(roi_width) # 中膜外沿线
    for i in range(roi_width):
        vertical_line = std_normal_dist_img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same')

        line_gradient_cliped = line_gradient #line_gradient.clip(0.0, 0.4)

        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(roi_height):
            grad_value = line_gradient_cliped[j]
            if (grad_value > thre_hi and trigger):
                line_gradient_cliped[j] = 1.0
                trigger = False
                if 0 == trigger_timer:
                    intima_line[i] = j
                elif 1 == trigger_timer:
                    media_line[i] = j
                trigger_timer += 1
            else:
                if grad_value <= thre_low:
                    trigger = True
                line_gradient_cliped[j] = 0.0
    intima_contour = line2contour([intima_line, media_line])
    def line2contour4img(lines:list, img_shape):
        #只划线是没办法使用轮廓的方法进行线条平滑的, 这个算法是针对色块进行的.
        _img = np.zeros(img_shape).astype(np.uint8)
        for i , v in enumerate(lines[0]):
            _x1 = int(v)
            _y = i
            _x2 = int(lines[1][i])
            _img[_x1][_y] = 255
            _img[_x2][_y] = 255
        _, contours, hierarchy = cv2.findContours(_img, cv2.RETR_TREE, cv2.CHAIN_APPROX_TC89_KCOS)
        return contours, _img
        #print(f"contour.shape={intima_contour[i].shape}")
    #outimg = cv2.drawContours(image=cv2.cvtColor(img_roi, cv2.COLOR_GRAY2BGR), contours=[np.array(intima_contour)], contourIdx=0, color=(255, 0, 0), thickness=1)
    contours, _img = line2contour4img([intima_line, media_line], img_roi.shape)
    outimg = cv2.drawContours(image=cv2.cvtColor(img_roi, cv2.COLOR_GRAY2BGR), contours=contours, contourIdx=-1, color=(255, 0, 0), thickness=1)
    #_, contours, hierarchy = cv2.findContours(
    #    outimg, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    #print(f"new contours len={len(contours)}")

    #  过滤 intima_line, media_line
    intima_line_s = scipy.signal.convolve(intima_line, conv_kernel_filter, mode='same')
    media_line_s = scipy.signal.convolve(media_line, conv_kernel_filter, mode='same')
    b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    intima_line2 = scipy.signal.filtfilt(b,a,intima_line_s)
    media_line2 = scipy.signal.filtfilt(b,a,media_line_s)
    #TODO 将intima 转化为opencv 的contours
    ##--for-debug
    height = roi_height

    ret_img2 = np.zeros(img_roi.shape).astype(np.uint8)
    for i , v in enumerate(intima_line):
        #print(f"i={i}, v={v}")
        ret_img2[int(v)][i] = 255
    for i,v in enumerate(media_line):
        ret_img2[int(v)][i] = 255
    ret_img2_mask = cv2.cvtColor(ret_img2, cv2.COLOR_GRAY2BGR)
    ret_img2_mask[..., 0] = 0
    result_img2 = cv2.add(cv2.cvtColor(img_roi, cv2.COLOR_GRAY2BGR), ret_img2_mask)

    plt.subplot(331), plt.imshow(img_roi, 'gray'),plt.title('origin')
    plt.subplot(332), plt.imshow(outimg), plt.title('filtered')
    plt.subplot(333), plt.imshow(_img), plt.title('for_contour')

    plt.subplot(334), plt.plot(vertical_line,'r',line_gradient_cliped,'b'),plt.title('Project/Grad')
    plt.subplot(335), plt.plot(intima_line,'r',media_line,'b'),plt.ylim((height,0)),plt.title('intima/media')
    plt.subplot(336), plt.plot(intima_line_s, 'r', media_line_s, 'b'), plt.ylim((height, 0)), plt.title('intimaS/mediaS')

    plt.subplot(337), plt.plot(intima_line2, 'r', media_line2, 'b'), plt.ylim((height, 0)), plt.title('intima1/media1')
    plt.subplot(338), plt.imshow(result_img2), plt.title('diejia-')
    plt.show()
    ###--for-debug-end
    if 2 == edge_type:
        return (intima_line2, media_line2)
    elif 1 == edge_type:
        return (intima_line_s, media_line_s)
    else:
        return (intima_line, media_line)


def remove_wrong_point(line):
    """
    这个方法只能将错误的点删除
    >使用卷积其实也不行, 因为这种错误的点一旦连续较多, 那么会直接对卷积造成干扰, 实际这种干扰是应该在卷积中去掉的, 但是卷积只能去掉噪声但是不能去掉错误.
    >这个问题的原罪是, 初始的线条就导致的这个错误.需要从根上去掉. 而不是在这里去掉.
    >>>>todo: 因为组织不是水平的， 因此所有的数值不能够以0为基准， 所以使用所有数值的绝对值是错误的。。。
    """
    _mean = np.median(line)
    _std = np.std(line)
    print(f"_mean={_mean}, std={_std}")
    print(f"line50-90={line[50:90]}")
    _max1 = abs(np.max(line) - _mean)
    _max2 = abs(np.min(line) - _mean)
    if max(_max1, _max2) > _std and _std > 10:
        pass
    else:
        pass
    return line


def line2contour(lines:list):
    """
        2 line to a closed contour
    """
    imt_contour = []
    _max = 0
    for i , v in enumerate(lines[0]):
        y1 = int(v)
        y2 = int(lines[1][i])
        x = i
        _max = _max if _max > (abs(y1-y2)) else abs(y1-y2)
        imt_contour.append(np.array([(x, y1)]))
        imt_contour.append(np.array([(x, y2)]))
    return np.array(imt_contour), _max


def points2coordinates(points: list, drop_zero: bool=False):
    """
        points 2 coordinates
    """
    coordinates = []
    for c, r in enumerate(points):
        if drop_zero and 0 == r:
            continue
        coordinates.append((c, r))
    return np.array(coordinates).astype(np.float32)


def calculate_imt_edge_v002(img_roi: np.ndarray):
    """
    work for it...
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
        edge_type: 想要获取的轮廓的类型
    output:
        list of ndarry: imt的两条像素线(intima, media)
        int: 最大厚度的像素数量 
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5))
    roi_height, roi_width = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_width/2)]
    conv_kernel_gradient = np.array([1, -1])
    conv_kernel_filter = np.array([0.1,0.4,0,0.4,0.1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)

    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_width) # 内膜内沿线
    media_line = np.zeros(roi_width) # 中膜外沿线
    for i in range(roi_width):
        vertical_line = std_normal_dist_img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same')
        line_gradient_cliped = line_gradient #line_gradient.clip(0.0, 0.4)
        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(roi_height):
            grad_value = line_gradient_cliped[j]
            if (grad_value > thre_hi and trigger):
                line_gradient_cliped[j] = 1.0
                trigger = False
                if 0 == trigger_timer:
                    intima_line[i] = j
                elif 1 == trigger_timer:
                    media_line[i] = j
                trigger_timer += 1
            else:
                if grad_value <= thre_low:
                    trigger = True
                line_gradient_cliped[j] = 0.0

    def line2contour4img(lines:list, img_shape):
        #只划线是没办法使用轮廓的方法进行线条平滑的, 这个算法是针对色块进行的.
        _img = np.zeros(img_shape).astype(np.uint8)
        for i , v in enumerate(lines[0]):
            _x1 = int(v)
            _y = i
            _x2 = int(lines[1][i])
            _img[_x1][_y] = 255
            _img[_x2][_y] = 255
        _, contours, hierarchy = cv2.findContours(_img, cv2.RETR_TREE, cv2.CHAIN_APPROX_TC89_KCOS)
        return contours, _img
    contours, _img = line2contour4img([intima_line, media_line], img_roi.shape)
    outimg = cv2.drawContours(image=cv2.cvtColor(img_roi, cv2.COLOR_GRAY2BGR), contours=contours, contourIdx=-1, color=(255, 0, 0), thickness=1)

    #  过滤 intima_line, media_line
    intima_line_s = scipy.signal.convolve(intima_line, conv_kernel_filter, mode='same')
    media_line_s = scipy.signal.convolve(media_line, conv_kernel_filter, mode='same')
    b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    intima_line2 = scipy.signal.filtfilt(b,a,intima_line_s)
    media_line2 = scipy.signal.filtfilt(b,a,media_line_s)

    return line2contour([intima_line2, media_line2])


def calculate_imt_edge_v003(img_roi: np.ndarray):
    """
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
    output:
        list of ndarry: imt的两条像素线(intima, media)
        int: 最大垂直距离(像素数)
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5))
    roi_height, roi_width = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_width/2)]
    conv_kernel_gradient = np.array([1, -1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)

    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_width) # 内膜内沿线
    media_line = np.zeros(roi_width) # 中膜外沿线
    for i in range(roi_width):
        vertical_line = std_normal_dist_img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same')

        line_gradient_cliped = line_gradient #line_gradient.clip(0.0, 0.4)

        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(roi_height):
            grad_value = line_gradient_cliped[j]
            if (grad_value > thre_hi and trigger):
                line_gradient_cliped[j] = 1.0
                trigger = False
                if 0 == trigger_timer:
                    intima_line[i] = j
                elif 1 == trigger_timer:
                    media_line[i] = j
                trigger_timer += 1
            else:
                if grad_value <= thre_low:
                    trigger = True
                line_gradient_cliped[j] = 0.0

    def remove_wrong_value(line):
        """
        这个方法只能将错误的点尽量拉回平均位置, 但是这种点其实应该算为错误, 完全不考虑, 但是当前的方法只是将此不断磨平, 向均值靠近而已.
        >使用卷积其实也不行, 因为这种错误的点一旦连续较多, 那么会直接对卷积造成干扰, 实际这种干扰是应该在卷积中去掉的, 但是卷积只能去掉噪声但是不能去掉错误.
        >这个问题的原罪是, 初始的线条就导致的这个错误.需要从根上去掉. 而不是在这里去掉.
        >>>>todo: 因为组织不是水平的， 因此所有的数值不能够以0为基准， 所以使用所有数值的绝对值是错误的。。。
        """
        _mean = np.median(line)
        _std = np.std(line)
        print(f"_mean={_mean}, std={_std}")
        print(f"line50-90={line[50:90]}")
        _max1 = abs(np.max(line) - _mean)
        _max2 = abs(np.min(line) - _mean)
        if max(_max1, _max2) > _std and _std > 10:
            line[(abs(line - _mean) > _std)] = np.median(line)
            return remove_wrong_value(line)
        return line

    intima_line = remove_wrong_value(intima_line)
    media_line = remove_wrong_value(media_line)

    #平滑曲线 intima_line, media_line
    b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    intima_line = scipy.signal.filtfilt(b,a,intima_line)
    media_line = scipy.signal.filtfilt(b,a,media_line)

    return line2contour([intima_line, media_line])


def calculate_imt_edge_v004(img_roi: np.ndarray):
    """
    curve fitting use approxPolyDP
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
    output:
        list of ndarry: imt的两条像素线(intima, media)
        int: 最大垂直距离(像素数)
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5))
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(7, 7))
    img_roi_blured = clahe.apply(img_roi)
    img_roi_blured = cv2.bilateralFilter(img_roi_blured,9,75,75)
    roi_height, roi_width = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_width/2)]
    conv_kernel_gradient = np.array([1, -1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)

    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_width) # 内膜内沿线
    media_line = np.zeros(roi_width) # 中膜外沿线
    for i in range(roi_width):
        vertical_line = std_normal_dist_img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same')

        line_gradient_cliped = line_gradient #line_gradient.clip(0.0, 0.4)

        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(roi_height):
            grad_value = line_gradient_cliped[j]
            if (grad_value > thre_hi and trigger):
                line_gradient_cliped[j] = 1.0
                trigger = False
                if 0 == trigger_timer:
                    intima_line[i] = j
                elif 1 == trigger_timer:
                    media_line[i] = j
                trigger_timer += 1
            else:
                if grad_value <= thre_low:
                    trigger = True
                line_gradient_cliped[j] = 0.0

    intima_points = points2coordinates(intima_line)
    media_points = points2coordinates(media_line)
   
    #intima_line = np.squeeze(intima_line)
    #media_line = np.squeeze(media_line)

    #print(f"intima_line approxPolyDp ret.shape={intima_curve.shape}, len={len(intima_line)}")
    #平滑曲线 intima_line, media_line
    #b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    #intima_line = scipy.signal.filtfilt(b,a,intima_line)
    #media_line = scipy.signal.filtfilt(b,a,media_line)
    def get_fitlines(point_sets: list):
        fitlines = []
        for points in point_sets:
            [vx,vy,x,y] = cv2.fitLine(points, cv2.DIST_L2, 0, 0.1 , 0.1)
            lefty = int((-x*vy/vx) + y)
            righty = int(((roi_width-x)*vy/vx)+y)
            line = ((roi_width-1,righty),(0,lefty))
            fitlines.append(line)
        return fitlines
    fitlines = get_fitlines([intima_points, media_points])

    def remove_outliers(point_sets: list):
        trim_sets = []
        fitlines = get_fitlines(point_sets)
        for i, origin_points in enumerate(point_sets):
            points_distance = []
            for p in origin_points:
                points_distance.append(getDistance(p, fitlines[i]))
            distance_mean = np.mean(np.array(points_distance))
            print(f"distance mean={distance_mean}")

            keep_points = []
            for p in origin_points:
                if getDistance(p, fitlines[0]) < distance_mean:
                    keep_points.append(p)
            print(f"before: intima={len(origin_points)}, after={len(keep_points)}")
            trim_sets.append(np.array(keep_points))
        return trim_sets
    for i in range(1):
        intima_points, media_points = remove_outliers([intima_points, media_points])
    if 0:
        intima_curve = cv2.approxPolyDP(curve=np.array(intima_points), epsilon=9, closed=False)
        media_curve = cv2.approxPolyDP(curve=np.array(media_points), epsilon=0.9, closed=False)
    else:
        intima_curve = intima_points
        media_curve = media_points
    
    #img = cv2.line(img,(roi_width-1,righty),(0,lefty),(0,255,0),2)
    return intima_curve.astype(np.int32), media_curve.astype(np.int32)



def calculate_imt_edge_v005(img_roi: np.ndarray):
    """
    curve fitting use approxPolyDP
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
    output:
        list of ndarry: imt的两条像素线(intima, media)
        int: 最大垂直距离(像素数)
    >>因为整个ROI中存在噪声影响曲线， 所以如果直接将所有点进行曲线拟合， 那么噪声会导致拟合的曲线错误， 需要能够将点分段拟合。（这个时候就有问题： 怎样确保分段中哪一个部分是正确的？）
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5))
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(7, 7))
    img_roi_blured = clahe.apply(img_roi)
    img_roi_blured = cv2.bilateralFilter(img_roi_blured,3,75,75)
    #img_roi_blured = cv2.Sobel(img_roi_blured, cv2.CV_8U, 0, 1, ksize=-1)
    roi_height, roi_width = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    #plt.imshow(img, cmap='gray')

    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_width/2)]
    conv_kernel_gradient = np.array([1, -1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)

    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_width) # 内膜内沿线
    media_line = np.zeros(roi_width) # 中膜外沿线
    for i in range(roi_width):
        vertical_line = std_normal_dist_img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same')
        line_gradient_cliped = line_gradient #line_gradient.clip(0.0, 0.4)

        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(roi_height):
            grad_value = line_gradient_cliped[j]
            if (grad_value > thre_hi and trigger):
                line_gradient_cliped[j] = 1.0
                trigger = False
                if 0 == trigger_timer:
                    intima_line[i] = j
                elif 1 == trigger_timer:
                    media_line[i] = j
                trigger_timer += 1
            else:
                if grad_value <= thre_low:
                    trigger = True
                line_gradient_cliped[j] = 0.0
    
    intima_points = points2coordinates(intima_line, True)
    media_points = points2coordinates(media_line, True)
    ## delete wrong positon points by compare two lines
    def drop_wrong_points(intima_points, media_points):
        #通过对比双线的对应点，删除重合+只有单线+位置错误（不是中膜大于内膜）的点,只保留同时两个坐标存在并中膜比内膜更低的点。
        #input: the array of coordinates
        #output: the array of coordinates droped wrong points
        intimas, medias = [], []
        for pi in intima_points:
            pi_x = pi[0]
            pi_y = pi[1]
            for pm in media_points:
                if pm[0] == pi_x:
                    if pm[1] > pi_y:
                        medias.append(pm)
                        intimas.append(pi)
        return np.array(intimas), np.array(medias)
    intima_points, media_points = drop_wrong_points(intima_points, media_points)
    def get_fitlines(point_sets: list):
        fitlines = []
        for points in point_sets:
            [vx,vy,x,y] = cv2.fitLine(points, cv2.DIST_L2, 0, 0.1 , 0.1)
            lefty = int((-x*vy/vx) + y)
            righty = int(((roi_width-x)*vy/vx)+y)
            line = ((roi_width-1,righty),(0,lefty))
            fitlines.append(line)
        return fitlines
    fitlines = get_fitlines([intima_points, media_points])

    def remove_outliers(point_sets: list):
        trim_sets = []
        fitlines = get_fitlines(point_sets)
        for i, origin_points in enumerate(point_sets):
            points_distance = []
            for p in origin_points:
                points_distance.append(getDistance(p, fitlines[i]))
            distance_mean = np.mean(np.array(points_distance))
            print(f"distance mean={distance_mean}")

            keep_points = []
            for p in origin_points:
                if getDistance(p, fitlines[0]) < distance_mean:
                    keep_points.append(p)
            print(f"before: intima={len(origin_points)}, after={len(keep_points)}")
            trim_sets.append(np.array(keep_points))
        return trim_sets
    def get_middle_line(intima_points, media_points):
        #"""
        #根据两条线的位置关系， 删除位置错乱的点。外膜线y1要大于内膜线y2. 考虑可能存在倾斜， 采用与拟合的中线的位置关系进行判断
        #"""
        all_points = np.concatenate((intima_points, media_points), axis=0)
        print(f"1.{intima_points.shape}\n2.{media_points.shape}\n3.{all_points.shape}")
        [middle_line] = get_fitlines([all_points])
        print(f"middle line={middle_line}")
        for i in intima_points:
            d_i = getDistance(i, middle_line)
        for m in media_points:
            d_m = getDistance(m, middle_line)
        return middle_line

    for i in range(0):
        intima_points, media_points = remove_outliers([intima_points, media_points])

    if 0:
        intima_curve = cv2.approxPolyDP(curve=np.array(intima_points), epsilon=9, closed=False)
        media_curve = cv2.approxPolyDP(curve=np.array(media_points), epsilon=0.9, closed=False)
    else:
        intima_curve = intima_points
        media_curve = media_points
    ##--debug for middle line.begin
    if 0:
        middle_line = get_middle_line(intima_points, media_points)
        cv2.line(img, fitlines[0][0], fitlines[0][1], (255, 0, 0), 1)
        plt.imshow(img)
        plt.show()
    ##--debug for middle line.begin.end

    return intima_curve.astype(np.int32), media_curve.astype(np.int32)


def test3():
    filename=r"d:\imt54r01.jpg"
    if not os.path.isfile(filename) or not os.path.exists(filename):
        print(f"file not exist:{filename}")

    im = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
    #imt, imt_thickness = calculate_imt_edge_v003(im)

    imt, imt_thickness = calculate_imt_edge_v004(im)

    plt.title('origin')
    print(f"img.shape: {im.shape} imt: {imt.shape}, thickness={imt2}")
    def draw_imt2img(img, imt):
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        for point in imt:
            x = point[0][0]
            y = point[0][1]
            img[y][x] = (255, 0, 255)
        return img
    out_img = draw_imt2img(im, imt)
    #out_img = cv2.drawContours(image=cv2.cvtColor(im, cv2.COLOR_GRAY2BGR), contours=[np.array(imt)], contourIdx=0, color=(255, 0, 0), thickness=1)
    plt.imshow(out_img)
    plt.show()


def test4():
    filename=r"d:\imt54r01.jpg"
    if not os.path.isfile(filename) or not os.path.exists(filename):
        print(f"file not exist:{filename}")

    im = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
    imts = calculate_imt_edge_v004(im)
    imt, imt2 = imts[0], imts[1]

    print(f"img.shape: {im.shape} imt: {imt.shape}, thickness={imt2.shape}")
    plt.title('origin')
    img_show = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    def draw_points2img():
        """
            img_show is 3 channel
        """
        img_mask = np.zeros(img_show.shape)
        img_mask = img_mask.astype(np.uint8)
        for p in imt:
            print(f"img_mask.shape={img_mask.shape}, p={p[0][1],p[0][0]}")
            img_mask[int(p[0][1]), int(p[0][0])] = (200, 255, 50)
        for p in imt2:
            print(f"img_mask.shape={img_mask.shape}, p={p[0][1],p[0][0]}")
            img_mask[int(p[0][1]), int(p[0][0])] = (200, 255, 50)

    #out_img = cv2.add(img_show, img_mask)
    imt_shape = (imt.shape[0],1, imt.shape[1])
    #print(f"imt_shape={imt.shape}, imt={imt}")
    #imt = imt.reshape(imt_shape)
    out_img = cv2.polylines(img_show, [imt.astype(np.int32), imt2.astype(np.int32)], False, (255, 200, 0), 1)
    #out_img = cv2.polylines(out_img, [imt2.astype(np.int32)], False, (255, 200, 10), 1)
    #out_img = cv2.drawContours(image=out_img, contours=[imt.astype(np.int)], contourIdx=-1, color=(255, 0, 0), thickness=1)
    #out_img = cv2.drawContours(image=out_img, contours=[imt2.astype(np.int)], contourIdx=0, color=(0, 255, 0), thickness=1)

    plt.imshow(out_img)
    plt.show()


def test_polyline():
    img = np.zeros((256, 256, 3), np.uint8)
    img.fill(200)

    cv2.line(img, (0, 0), (255, 255), (0, 0, 255), 5)
    cv2.rectangle(img, (20, 60), (120, 160), (0, 255, 0), 2)
    cv2.rectangle(img, (40, 80), (100, 140), (0, 255, 0), -1)
    cv2.circle(img,(90, 210), 30, (0, 255, 255), 3)
    cv2.circle(img,(140, 170), 15, (255, 0, 0), -1)
    cv2.ellipse(img, (180, 200), (25, 55), 45, 0, 360, (205, 0, 255), 2)
    cv2.ellipse(img, (180, 200), (20, 50), 45, 0, 180, (255, 0, 255), -1)

    # 設定多邊形頂點座標
    pts = np.array([[170, 55], [165, 75], [220, 80], [200, 60]], np.int32)

    # 將座標轉為 (頂點數量, 1, 2) 的陣列
    pts = pts.reshape((-1, 1, 2))

    # 繪製多邊形
    cv2.polylines(img, [pts], True, (255, 255, 0), 4)
    print(f"img.{img.shape}, pts.{pts.shape}")
    cv2.imshow('My Image', img)
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def test5():
    filename = "imt_rect2.png"
    if not os.path.isfile(filename) or not os.path.exists(filename):
        print(f"file not exist:{filename}")

    im = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
    imts = calculate_imt_edge_v005(im)
    imt, imt2 = imts[0], imts[1]

    print(f"img.shape: {im.shape} imt: {imt.shape}, thickness={imt2.shape}")
    plt.title('origin')
    img_show = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    imt_shape = (imt.shape[0],1, imt.shape[1])
    #print(f"imt_shape={imt.shape}, imt={imt}")
    #imt = imt.reshape(imt_shape)
    out_img = cv2.polylines(img_show, [imt.astype(np.int32)], False, (255, 100, 0), 1)
    out_img = cv2.polylines(img_show, [imt2.astype(np.int32)], False, (255, 200, 0), 1)
    plt.imshow(out_img)
    plt.show()


if __name__ == "__main__":
    #test_polyline()
    #test4()
    test5()