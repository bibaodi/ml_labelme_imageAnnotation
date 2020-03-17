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
def calculate_imt_edge_v001(sub_img: np.ndarray, edge_type:int):
    """
    input:
        sub_img: 原始图片中包含IMT的矩形区域
        edge_type: 想要获取的轮廓的类型
    output:
        ndarray: imt的轮廓点集 
    """
    #必须进行滤波，否则会导致曲线太曲折
    sub_img_processesed = cv2.blur(sub_img, (15,5)) 
    img = sub_img_processesed.astype(np.float32)
    std_normal_dist_img = (img - np.mean(img) /np.std(img)) #standard normal distribution
    vertical_middle_line = img[:, int(img.shape[1]/2)]
    conv_kernel_gradient = np.array([1, -1])
    conv_kernel_filter = np.array([0.1,0.4,0,0.4,0.1])
    vertical_middle_line_gradient = scipy.signal.convolve(vertical_middle_line, conv_kernel_gradient)
    
    # 从左到右对每条垂直线进行梯度计算
    thre_hi = 0.15
    thre_low = 0.0
    intima_line = np.zeros(img.shape[1]) # 内膜内沿线
    media_line = np.zeros(img.shape[1]) # 中膜外沿线
    for i in range(img.shape[1]):
        vertical_line = img[:, i]
        line_gradient = scipy.signal.convolve(vertical_line, conv_kernel_gradient, mode='same') 

        line_gradient_cliped = line_gradient.clip(0.0, 0.4)

        trigger = True # 初始化
        trigger_timer = 0 # 记录第几次上升沿，第一次为内膜内沿，第二次为中膜外沿（外膜内沿）
        for j in range(img.shape[0]):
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
        img[:, i] = line_gradient_cliped
    #  过滤 intima_line, media_line
    intima_line_s = scipy.signal.convolve(intima_line, conv_kernel_filter, mode='same')
    media_line_s = scipy.signal.convolve(media_line, conv_kernel_filter, mode='same')
    b, a = scipy.signal.butter(1, 0.1, 'lowpass')
    intima_line2 = scipy.signal.filtfilt(b,a,intima_line_s)
    media_line2 = scipy.signal.filtfilt(b,a,media_line_s)
##
    height = img.shape[0]
    plt.subplot(331), plt.imshow(sub_img),plt.title('origin')
    plt.subplot(332), plt.imshow(img), plt.title('filtered')
    plt.subplot(333), plt.imshow(img,'gray'),plt.title('edge')

    plt.subplot(334), plt.plot(vertical_line,'r',line_gradient_cliped,'b'),plt.title('Project/Grad')
    plt.subplot(335), plt.plot(intima_line,'r',media_line,'b'),plt.ylim((height,0)),plt.title('intima/media')
    plt.subplot(336), plt.plot(intima_line_s, 'r', media_line_s, 'b'), plt.ylim((height, 0)), plt.title('intimaS/mediaS')

    plt.subplot(337), plt.plot(intima_line2, 'r', media_line2, 'b'), plt.ylim((height, 0)), plt.title('intima1/media1')
###
    if 2 == edge_type:
        return (intima_line2, media_line2)
    elif 1 == edge_type:
        return (intima_line_s, media_line_s)
    else:
        return (intima_line, media_line)


def test():
    filename="IMT/IMT-RCA9.jpg"
    if not os.path.isfile(filename) or not os.path.exists(filename):
        print(f"file not exist:{filename}")

    im = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
    imt = calculate_imt_edge_v001(im, 0)

    plt.title('origin')
    plt.imshow(im)
    #plt.subplot(332), plt.imshow(imt[0]), plt.title('filtered')
    #plt.subplot(333), plt.imshow(img,'gray'),plt.title('edge')
    plt.plot(imt[0],'r',imt[1],'b'),plt.ylim((im.shape[0],0)),plt.title('intima/media')