from math import sqrt
import os.path as osp

from qtpy import QtCore
from qtpy import QtGui
from qtpy import QtWidgets
import numpy as np

here = osp.dirname(osp.abspath(__file__))


def isKeywordInString(keyword, string):
    if not isinstance(keyword, list):
        return False
    if keyword and not isinstance(keyword[0], str):
        return False
    for k in keyword:
        if k in string:
            return True
    return False


def newIcon(icon):
    icons_dir = osp.join(here, 'icons')
    return QtGui.QIcon(osp.join(':/', icons_dir, '%s.png' % icon))


def newButton(text, icon=None, slot=None):
    b = QtWidgets.QPushButton(text)
    if icon is not None:
        b.setIcon(newIcon(icon))
    if slot is not None:
        b.clicked.connect(slot)
    return b


def newAction(parent, text, slot=None, shortcut=None, icon=None,
              tip=None, checkable=False, enabled=True):
    """Create a new action and assign callbacks, shortcuts, etc."""
    a = QtWidgets.QAction(text, parent)
    if icon is not None:
        a.setIcon(newIcon(icon))
    if shortcut is not None:
        if isinstance(shortcut, (list, tuple)):
            a.setShortcuts(shortcut)
        else:
            a.setShortcut(shortcut)
    if tip is not None:
        a.setToolTip(tip)
        a.setStatusTip(tip)
    if slot is not None:
        a.triggered.connect(slot)
    if checkable:
        a.setCheckable(True)
    a.setEnabled(enabled)
    return a


def addActions(widget, actions):
    for action in actions:
        if action is None:
            widget.addSeparator()
        elif isinstance(action, QtWidgets.QMenu):
            widget.addMenu(action)
        else:
            widget.addAction(action)


def labelValidator():
    return QtGui.QRegExpValidator(QtCore.QRegExp(r'^[^ \t].+'), None)


class struct(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def distance(p):
    return sqrt(p.x() * p.x() + p.y() * p.y())


def fmtShortcut(text):
    mod, key = text.split('+', 1)
    return '<b>%s</b>+<b>%s</b>' % (mod, key)

def compute_polygon_area(points):
    """
    计算任意多边形的面积，顶点按照顺时针或者逆时针方向排列
    :param points: all points in polygon
    :return: area
    """
    area = 0.0
    if points and isinstance(points, list):
        point_num = len(points)
        if point_num < 3:
            return area
        for i in range(point_num):
            area += points[i][0]*points[(i+1)%point_num] - points[i][1]*points[(i+1)%point_num][0]
    return area

class MultiColor:
    def __init__(self):
        self.cmap = self.create_color_map()
        self.label_name2color = {'default': QtGui.QColor(0, 0, 0)}

    def create_color_map(self, N=256):
        def getShadowColor(cmap):
            fixMap = []
            for item in cmap:
                rgb = [item[0], item[1], item[2]]
                import colorsys
                yiq = colorsys.rgb_to_yiq(*rgb)  # [0~221, -125~135, -117~110]
                if yiq[0] < 100.0 or abs(yiq[1]) < 40 or abs(yiq[2]) < 40:
                    continue
                if list(map(int, rgb)) in [[64, 64, 0], [128, 128, 64], [192, 0, 0]]:  # 排除指定颜色
                    continue
                fixMap.append([*rgb, item[3]])
            print("size of fixMap:", len(fixMap))
            return fixMap

        def bitget(byteval, idx):
            return ((byteval & (1 << idx)) != 0)

        cmap = np.zeros((N, 4))
        for i in range(0, N):
            id = i
            r, g, b = 0, 0, 0
            for j in range(0, 8):
                r = np.bitwise_or(r, (bitget(id, 0) << 7 - j))
                g = np.bitwise_or(g, (bitget(id, 1) << 7 - j))
                b = np.bitwise_or(b, (bitget(id, 2) << 7 - j))
                id = (id >> 3)
            cmap[i, 0] = r
            cmap[i, 1] = g
            cmap[i, 2] = b
            cmap[i, 3] = 255
        cmap = cmap.astype(np.uint8)
        return getShadowColor(cmap)

    def add_label(self, label=""):
        if label and label not in self.label_name2color:
            index = len(self.label_name2color)
            if index < len(self.cmap):
                rgb = self.cmap[index]
            else:
                rgb = [0, 238, 0, 255]  # green
            self.label_name2color[label] = QtGui.QColor(*rgb)

    def add_labels(self, labels=[]):
        if labels and type(labels) == list:
            for label in labels:
                self.add_label(label)

    def get_color(self, label=""):
        if label and label not in self.label_name2color:
            self.add_label(label)
        return self.label_name2color[label]


class HotKeys:
    prefix = u"快捷键"
    def __init__(self):
        self.readme = u"用于支持快捷键动态与labels绑定"

    def hotkeyStr(sequexce):
        return "{0}:{1}".format(HotKeys.prefix, sequexce)

    def combineLabelStr(sequence, text):
        return "{1}({0}:{2})".format(HotKeys.prefix, text, sequence)

    def split(combineText):
        return combineText.split('(')[0]
