import os
import copy

from qtpy import QtWidgets


class AiParameterWindow(QtWidgets.QDialog):
    def __init__(self, whole_config):
        super(AiParameterWindow, self).__init__()
        self.whole_config = whole_config
        self.ai_models = self.whole_config.setdefault('ai_models', {})
        self.active_model_name = self.whole_config.get('active_ai_model', 'carotid')
        self._threshold_widgets = []
        self.initUI()

    def initUI(self):
        self.grid = QtWidgets.QGridLayout()
        self.grid.setSpacing(10)
        self.initModelSelectorUI(self.grid)
        self.initVideoFileUI(self.grid)
        self.modelCombo.currentTextChanged.connect(self.onModelChanged)
        self.initThresholdsUI(self.grid)
        self.labelstartButton = QtWidgets.QPushButton(u"确定")
        self.labelstartButton.clicked.connect(self.apply_ai_parameter)
        self.grid.addWidget(self.labelstartButton, 100, 1)
        self.setLayout(self.grid)
        self.resize(560, 420)
        self.setWindowTitle(u'AI参数设置')
        self.setModal(True)
        self.show()

    def initModelSelectorUI(self, grid):
        model_label = QtWidgets.QLabel(u'模型配置')
        self.modelCombo = QtWidgets.QComboBox()
        model_names = sorted(self.ai_models.keys())
        if not model_names:
            model_names = [self.active_model_name]
            self.ai_models[self.active_model_name] = copy.deepcopy(self.whole_config.get('ai_config', {}))
        self.modelCombo.addItems(model_names)
        if self.active_model_name in model_names:
            self.modelCombo.setCurrentText(self.active_model_name)
        grid.addWidget(model_label, 0, 0)
        grid.addWidget(self.modelCombo, 0, 1, 1, 3)

    def _get_current_model_config(self):
        model_name = self.modelCombo.currentText()
        if model_name not in self.ai_models:
            self.ai_models[model_name] = copy.deepcopy(self.whole_config.get('ai_config', {}))
        return self.ai_models[model_name]

    def onModelChanged(self, _text):
        model_cfg = self._get_current_model_config()
        self.videoEdit.setText(model_cfg.get('model_file', ''))
        self.rebuildThresholdsUI(model_cfg)

    def initVideoFileUI(self, grid):
        videoLabel = QtWidgets.QLabel(u'模型文件')
        self.videoEdit = QtWidgets.QLineEdit()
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

    def initThresholdsUI(self, _grid):
        self.thresholdRoot = QtWidgets.QWidget()
        self.thresholdLayout = QtWidgets.QFormLayout(self.thresholdRoot)
        self.grid.addWidget(self.thresholdRoot, 2, 0, 20, 5)
        self.onModelChanged(self.modelCombo.currentText())

    def rebuildThresholdsUI(self, model_cfg):
        while self.thresholdLayout.rowCount():
            self.thresholdLayout.removeRow(0)
        self._threshold_widgets = []
        labels = model_cfg.get('labellist', [])
        thresholds = list(model_cfg.get('thresholds', []))
        if len(thresholds) < len(labels):
            thresholds += [0.2] * (len(labels) - len(thresholds))
        for i, label_str in enumerate(labels):
            if 'background' in label_str.lower():
                continue
            spinbox = self.createThresholdSpinbox()
            spinbox.setValue(float(thresholds[i]))
            self._threshold_widgets.append((i, label_str, spinbox))
            self.thresholdLayout.addRow(QtWidgets.QLabel(f"{label_str}阈值"), spinbox)

    def videofileButtonClicked(self):
        fname = QtWidgets.QFileDialog.getOpenFileName(self, 'TFLite模型文件', '', 'TFLite Files(*.tflite);;All Files(*.*)')
        if fname[0] and os.path.exists(fname[0]):
            self.videoEdit.setText(fname[0])
        return fname[0]

    def apply_ai_parameter(self):
        model_name = self.modelCombo.currentText()
        model_cfg = self._get_current_model_config()
        thresholds = list(model_cfg.get('thresholds', []))
        labels = model_cfg.get('labellist', [])
        if len(thresholds) < len(labels):
            thresholds += [0.2] * (len(labels) - len(thresholds))
        for i, _label, spinbox in self._threshold_widgets:
            thresholds[i] = spinbox.value()
        model_cfg['thresholds'] = thresholds
        if self.videoEdit.text() and os.path.isfile(self.videoEdit.text()):
            model_cfg['model_file'] = self.videoEdit.text()
        self.ai_models[model_name] = model_cfg
        self.whole_config['active_ai_model'] = model_name
        self.whole_config['ai_config'].update(copy.deepcopy(model_cfg))
        self.close()
        return
