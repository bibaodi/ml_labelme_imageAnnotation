import os

from qtpy import QtWidgets

from labelme import logger


class AiParameterWindow(QtWidgets.QDialog):
    def __init__(self, config):
        super(AiParameterWindow, self).__init__()
        self.model_is_plaque = False
        self.config = config
        self.initUI()

    def initUI(self):
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(10)
        self.initVideoFileUI(grid)
        self.initThresholdsUI(grid)
        self.labelstartButton = QtWidgets.QPushButton(u"确定")
        self.labelstartButton.clicked.connect(self.apply_ai_parameter)
        grid.addWidget(self.labelstartButton, 8, 1)
        self.setLayout(grid)
        self.resize(500, 350)
        self.setWindowTitle(u'AI参数设置')
        self.setModal(True)
        self.show()

    def initVideoFileUI(self, grid):
        videoLabel = QtWidgets.QLabel(u'模型文件')
        self.videoEdit = QtWidgets.QLineEdit()
        self.videoEdit.setText(self.config['model_file'])
        self.videoEdit.setReadOnly(True)
        videofileButton = QtWidgets.QPushButton(u"选择")
        grid.addWidget(videoLabel, 1, 0)
        grid.addWidget(self.videoEdit, 1, 1, 1, 3)
        grid.addWidget(videofileButton, 1, 4)
        videofileButton.clicked.connect(self.videofileButtonClicked)

    def createThresholdSpinbox(self):
        spinbox_threshold = QtWidgets.QDoubleSpinBox()
        spinbox_threshold.setRange(0.000001, 0.999999)
        spinbox_threshold.setDecimals(6)
        return spinbox_threshold

    def initThresholdsUI(self, grid):
        str_ca, str_plaque, suffix = 'CA', 'Plaque', u'阈值'
        thresh_ca = 0
        thresh_plaque = 0
        for label_str, label_thresh in zip(self.config['labellist'], self.config['thresholds']):
            if 'background' in label_str:
                continue
            if str_ca in label_str:
                thresh_ca = label_thresh
            elif str_plaque in label_str:
                thresh_plaque = label_thresh
        if thresh_ca * thresh_plaque > 0:
            self.model_is_plaque = True
        label_threshold_ca = QtWidgets.QLabel(str_ca+suffix)
        label_threshold_plaque = QtWidgets.QLabel(str_plaque+suffix)
        self.spinbox_threshold_ca = self.createThresholdSpinbox()
        self.spinbox_threshold_ca.setValue(thresh_ca)
        self.spinbox_threshold_plaque = self.createThresholdSpinbox()
        self.spinbox_threshold_plaque.setValue(thresh_plaque)

        grid.addWidget(label_threshold_ca, 2, 0)
        grid.addWidget(self.spinbox_threshold_ca, 2, 1)
        grid.addWidget(label_threshold_plaque, 3, 0)
        grid.addWidget(self.spinbox_threshold_plaque, 3, 1)
        if not self.model_is_plaque:
            label_threshold_ca.setVisible(self.model_is_plaque)
            label_threshold_plaque.setVisible(self.model_is_plaque)
            self.spinbox_threshold_ca.setVisible(self.model_is_plaque)
            self.spinbox_threshold_plaque.setVisible(self.model_is_plaque)

    def videofileButtonClicked(self):
        fname = QtWidgets.QFileDialog.getOpenFileName(self, 'TFLite模型文件', '', 'TFLite Files(*.tflite);;All Files(*.*)')
        if fname[0]:
            if os.path.exists(fname[0]):
                self.videoEdit.setText(fname[0])
        return fname[0]

    def apply_ai_parameter(self):
        v = self.spinbox_threshold_ca.value()
        p = self.spinbox_threshold_plaque.value()
        msg = f"CA: {type(v)}, {v}; Plaque: {p}"
        logger.debug(msg)
        str_ca, str_plaque, suffix = 'CA', 'Plaque', u'阈值'
        for i in range(len(self.config['labellist'])):
            label_str = self.config['labellist'][i]
            if 'background' in label_str:
                continue
            if str_ca in label_str:
                self.config['thresholds'][i] = v
            elif str_plaque in label_str:
                self.config['thresholds'][i] = p
        if self.videoEdit.text() and os.path.isfile(self.videoEdit.text()):
            self.config['model_file'] = self.videoEdit.text()
        self.close()
        return
