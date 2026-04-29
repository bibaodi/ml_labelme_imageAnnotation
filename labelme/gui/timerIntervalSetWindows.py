from qtpy import QtWidgets


class TimerIntervalSetWindows(QtWidgets.QDialog):
    def __init__(self, interval):
        super(TimerIntervalSetWindows, self).__init__()
        self.interval = interval
        self.initUI()

    def initUI(self):
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(3)
        self.initIntervalUI(grid)
        self.btn = QtWidgets.QPushButton(u"确定")
        self.btn.clicked.connect(self.apply_interval)
        grid.addWidget(self.btn, 8, 1)
        self.setLayout(grid)
        self.resize(500, 350)
        self.setWindowTitle(u'播放时间间隔设置')
        self.setModal(True)
        self.show()

    def initIntervalUI(self, grid):
        label_name = QtWidgets.QLabel(u"时间间隔")
        label_unit = QtWidgets.QLabel("ms")
        self.spinbox = QtWidgets.QSpinBox()
        self.spinbox.setRange(100, 5000)
        self.spinbox.setValue(self.interval)
        grid.addWidget(label_name, 2, 0)
        grid.addWidget(self.spinbox, 2, 1)
        grid.addWidget(label_unit, 2, 2)

    def apply_interval(self):
        self.interval = self.spinbox.value()
        self.close()
