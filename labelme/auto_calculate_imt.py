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
    roi_height, roi_weight = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_weight/2)]
    conv_kernel_gradient = np.array([1, -1])
    conv_kernel_filter = np.array([0.1,0.4,0,0.4,0.1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)
    
    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_weight) # 内膜内沿线
    media_line = np.zeros(roi_weight) # 中膜外沿线
    for i in range(roi_weight):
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
    roi_height, roi_weight = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_weight/2)]
    conv_kernel_gradient = np.array([1, -1])
    conv_kernel_filter = np.array([0.1,0.4,0,0.4,0.1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)
    
    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_weight) # 内膜内沿线
    media_line = np.zeros(roi_weight) # 中膜外沿线
    for i in range(roi_weight):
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
    def line2coordinate(lines:list):
        imt_contour = []
        for i , v in enumerate(lines[0]):
            imt_contour.append(np.array([(i, int(v))]))
            imt_contour.append(np.array([(i, int(lines[1][i]))]))
        return np.array(imt_contour)
    intima_contour = line2coordinate([intima_line, media_line])
    def line2contour4img(lines:list, img_shape):
        #只划线是没办法使用轮廓的方法进行线条平滑的, 这个算法是针对色块进行的.
        _img = np.zeros(img_shape).astype(np.uint8)
        for i , v in enumerate(lines[0]):
            _x1 = int(v)
            _y = i
            _x2 = int(lines[1][i])
            _img[_x1][_y] = 255
            _img[_x2][_y] = 255
        contours, hierarchy = cv2.findContours(_img, cv2.RETR_TREE, cv2.CHAIN_APPROX_TC89_KCOS)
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



def calculate_imt_edge_v002(img_roi: np.ndarray):
    """
    input:
        img_roi: 原始图片中包含IMT的ReginOfInterest矩形区域
    output:
        list of ndarry: imt的两条像素线(intima, media)
        int: 最大垂直距离(像素数)
    """
    #考虑滤波，以优化效果? 目前来看blur效果不明显而且导致了第二个上升沿消失
    img_roi_blured = img_roi #cv2.blur(img_roi, (15,5)) 
    roi_height, roi_weight = img_roi.shape
    img = img_roi_blured.astype(np.float32)
    print(f"1.mean={np.mean(img):0.2f}; std={np.std(img):0.2f}; sum={np.sum(img):0.2f}")
    std_normal_dist_img = ((img - np.mean(img)) /np.std(img)) #standard normal distribution
    print(f"2. mean={np.mean(std_normal_dist_img):0.2f}; std={np.std(std_normal_dist_img):0.2f}; sum={np.sum(std_normal_dist_img):0.2f}")
    vertical_middle_line = std_normal_dist_img[:, int(roi_weight/2)]
    conv_kernel_gradient = np.array([1, -1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)
    
    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(roi_weight) # 内膜内沿线
    media_line = np.zeros(roi_weight) # 中膜外沿线
    for i in range(roi_weight):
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
        """
        _mean = np.mean(line)
        _std = np.std(line)
        print(f"_mean={_mean}, std={_std}")
        print(f"line50-90={line[50:90]}")
        _max1 = abs(np.max(line) - _mean)
        _max2 = abs(np.min(line) - _mean)
        if max(_max1, _max2) > _std and _std > 2:
            line[(abs(line - _mean) > _std)] = _mean
            return remove_wrong_value(line)
        return line

    intima_line = remove_wrong_value(intima_line)
    media_line = remove_wrong_value(media_line)
    def line2coordinate(lines:list):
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
    
    #平滑曲线 intima_line, media_line
    b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    intima_line = scipy.signal.filtfilt(b,a,intima_line)
    media_line = scipy.signal.filtfilt(b,a,media_line)

    return line2coordinate([intima_line, media_line])


def test():
    filename="IMT/IMT-input4.jpg"
    if not os.path.isfile(filename) or not os.path.exists(filename):
        print(f"file not exist:{filename}")

    im = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
    imt, imt_thickness = calculate_imt_edge_v002(im)

    plt.title('origin')
    print(f"img.shape: {im.shape} imt: {imt.shape}, thickness={imt_thickness}")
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

if __name__ == "__main__":
    test()