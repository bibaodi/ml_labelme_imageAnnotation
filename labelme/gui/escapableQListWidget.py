from qtpy.QtCore import Qt
from qtpy import QtGui
from qtpy import QtWidgets

from labelme import logger
from labelme import lib


class EscapableQListWidget(QtWidgets.QListWidget):
    def __init__(self, multicolor=None):
        super(EscapableQListWidget, self).__init__()
        self.multi_color = multicolor
        self.isColored = False
        self._labels = []

    @property
    def labels(self):
        return self._labels

    def addItem(self, *__args):
        if __args[0] and __args[0] not in self._labels:
            self._labels.append(__args[0])
        else:
            logger.debug("{0} already exists!".format(__args[0]))
            return
        count = self.count()
        combine = lib.HotKeys.combineLabelStr(((count + 1) % 10), __args[0])
        if count <= 9:
            super().addItem(combine)
        else:
            super().addItem(*__args)

    def addItems(self, Iterable, p_str=None):
        if isinstance(Iterable, list):
            for i in Iterable:
                if isinstance(i, str):
                    self.addItem(i)
        else:
            super().addItem(Iterable)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.clearSelection()

    def update_color(self):
        if not self.isColored:
            for i in range(self.count()):
                icon = QtGui.QIcon()
                self.item(i).setIcon(icon)
        else:
            for i in range(self.count()):
                pixmap = QtGui.QPixmap(10, 10)
                pixmap.fill(self.multi_color.get_color(self.item(i).text()))
                icon = QtGui.QIcon(pixmap)
                self.item(i).setIcon(icon)

    def toggle_colored(self, iscolored=False):
        self.isColored = iscolored
