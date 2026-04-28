import argparse
import functools
import os.path
import re
import copy
import sys
import warnings
import webbrowser
import json

from qtpy import QtCore
from qtpy.QtCore import Qt
from qtpy import QtGui
from qtpy import QtWidgets

from labelme import __appname__
from labelme import __version__
from labelme.canvas import Canvas
from labelme.colorDialog import ColorDialog
from labelme.config import get_config
from labelme.labelDialog import LabelDialog
from labelme.labelFile import LabelFile
from labelme.labelFile import LabelFileError
from labelme.lib import addActions
from labelme.lib import fmtShortcut
from labelme.lib import newAction
from labelme.lib import newIcon
from labelme.lib import struct
from labelme.lib import MultiColor
from labelme import lib
from labelme import logger
from labelme.shape import DEFAULT_FILL_COLOR
from labelme.shape import DEFAULT_LINE_COLOR
from labelme.shape import Shape
from labelme.toolBar import ToolBar
from labelme.zoomWidget import ZoomWidget
import platform
arch = platform.architecture()[0]
if "32bit" == arch:
    ai = None
else:
    from labelme import ai_inference as ai

# FIXME
# - [medium] Set max zoom value to something big enough for FitWidth/Window

# TODO(unknown):
# - [high] Add polygon movement with arrow keys
# - [high] Deselect shape when clicking and already selected(?)
# - [low,maybe] Open images with drag & drop.
# - [low,maybe] Preview images on file dialogs.
# - Zoom is too "steppy".


# Utility functions and classes.


class WindowMixin(object):
    def menu(self, title, actions=None):
        menu = self.menuBar().addMenu(title)
        if actions:
            addActions(menu, actions)
        return menu

    def toolbar(self, title, actions=None):
        toolbar = ToolBar(title)
        toolbar.setObjectName('%sToolBar' % title)
        # toolbar.setOrientation(Qt.Vertical)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        if actions:
            addActions(toolbar, actions)
        self.addToolBar(Qt.LeftToolBarArea, toolbar)
        return toolbar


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


class LabelQListWidget(QtWidgets.QListWidget):

    def __init__(self, *args, **kwargs):
        super(LabelQListWidget, self).__init__(*args, **kwargs)
        self.canvas = None
        self.itemsToShapes = []

    def get_shape_from_item(self, item):
        for index, (item_, shape) in enumerate(self.itemsToShapes):
            if item_ is item:
                return shape

    def get_item_from_shape(self, shape):
        for index, (item, shape_) in enumerate(self.itemsToShapes):
            if shape_ is shape:
                return item

    def clear(self):
        super(LabelQListWidget, self).clear()
        self.itemsToShapes = []

    def setParent(self, parent):
        self.parent = parent

    def dropEvent(self, event):
        shapes = self.shapes
        super(LabelQListWidget, self).dropEvent(event)
        if self.shapes == shapes:
            return
        if self.canvas is None:
            raise RuntimeError('self.canvas must be set beforehand.')
        self.parent.setDirty()
        self.canvas.loadShapes(shapes)

    @property
    def shapes(self):
        shapes = []
        for i in range(self.count()):
            item = self.item(i)
            shape = self.get_shape_from_item(item)
            shapes.append(shape)
        return shapes


class ImageQListWidget(QtWidgets.QListWidget):
    def __init__(self):
        super().__init__()
        self._images = []

    def clear(self):
        super().clear()
        self._images.clear()

    @property
    def images(self):
        return self._images

    @images.setter
    def images(self, image):
        if not os.path.exists(image):
            return
        if image in self._images:
            return
        self._images.append(image)


class FunctionButtonModifyWindow(QtWidgets.QDialog):
    def __init__(self):
        super().__init__()
        self.content = None
        self.initUI()

    def initUI(self):
        self.setFixedSize(440, 320)
        self.setWindowTitle(__appname__)
        #self.setWindowIcon(QIcon(os.path.join(iconsDir, 'ico.png')))

        self.initLoginLabels()
        self.initLoginTextEdit()
        self.initLoginBtn()
        self.initLayout()

    def initLayout(self):
        self.hboxUN = QtWidgets.QHBoxLayout()
        self.hboxUN.addStretch(1)
        self.hboxUN.addWidget(self.lblName)
        self.hboxUN.addWidget(self.txteditName)
        self.hboxUN.addStretch(1)

        self.hboxPW = QtWidgets.QHBoxLayout()
        self.hboxPW.addStretch(1)
        self.hboxPW.addWidget(self.lblValue)
        self.hboxPW.addWidget(self.txteditValue)
        self.hboxPW.addStretch(1)

        self.hboxBtn = QtWidgets.QHBoxLayout()
        self.hboxBtn.addStretch(1)
        self.hboxBtn.addWidget(self.btnLogin)
        self.hboxBtn.addStretch(1)

        self.vbox = QtWidgets.QVBoxLayout()
        self.vbox.addLayout(self.hboxUN)
        self.vbox.addLayout(self.hboxPW)
        self.vbox.addLayout(self.hboxBtn)

        self.setLayout(self.vbox)

    def initLoginBtn(self):
        self.btnLogin = QtWidgets.QPushButton(u'确定')
        self.btnLogin.setToolTip(u'点击按钮执行确认修改')
        self.btnLogin.clicked.connect(self.commitChange)

    def initLoginLabels(self):
        self.lblName = QtWidgets.QLabel(u'按钮显示内容:')
        self.lblValue = QtWidgets.QLabel(u'标签字符串:')

    def initLoginTextEdit(self):
        self.txteditName = QtWidgets.QLineEdit("user002")
        self.txteditName.setToolTip(u"用汉字表达按钮操作的标签类型,\n例如:隐藏血管")
        self.txteditValue = QtWidgets.QLineEdit("123456")
        self.txteditValue.setToolTip(u"标签包含的英文部分, 多个标签以逗号分隔\n区分大小写\n例如: CA, CV")

    def commitChange(self):
        self.content = [self.txteditName.text()]
        self.labels = self.txteditValue.text().split(',')
        for i in range(len(self.labels)):
            self.labels[i].strip()
        self.content.append(self.labels)
        print(self.content)
        self.close()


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


class MainWindow(QtWidgets.QMainWindow, WindowMixin):
    FIT_WINDOW, FIT_WIDTH, MANUAL_ZOOM = 0, 1, 2

    def __init__(self, config=None, filename=None, output=None):
        # see labelme/config/default_config.yaml for valid configuration
        if config is None:
            config = get_config()
        self._config = config
        self.ensure_ai_model_profiles()
        self.multicolor = MultiColor()
        self.ai_config = ai.ai_config
        self.contours = None
        self.init_predictor()
        Shape.multi_color_object = self.multicolor
        Shape.label_text_on_polygon = self._config['labeltext_on_polygon']
        super(MainWindow, self).__init__()
        self.setWindowTitle(__appname__)

        # Whether we need to save or not.
        self.dirty = False

        self._noSelectionSlot = False
        self.timer_interval = 100
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.openNextImg)
        self.quick_edit_mode = False
        # Main widgets and related state.
        self.labelDialog = LabelDialog(
            parent=self,
            labels=self._config['labels'],
            sort_labels=self._config['sort_labels'],
            show_text_field=self._config['show_label_text_field'],
        )

        self.labelList = LabelQListWidget()
        self.lastOpenDir = None

        self.labelList.itemActivated.connect(self.labelSelectionChanged)
        self.labelList.itemClicked.connect(self.listItemClick)
        self.labelList.itemDoubleClicked.connect(self.editLabel)
        self.labelList.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        # Connect to itemChanged to detect checkbox changes.
        self.labelList.itemChanged.connect(self.labelItemChanged)
        self.labelList.setDragDropMode(
            QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.labelList.setParent(self)

        listLayout = QtWidgets.QVBoxLayout()
        listLayout.setContentsMargins(0, 0, 0, 0)
        self.editButton = QtWidgets.QToolButton()
        self.editButton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        listLayout.addWidget(self.editButton)  # 0, Qt.AlignCenter)
        listLayout.addWidget(self.labelList)
        self.labelListContainer = QtWidgets.QWidget()
        self.labelListContainer.setLayout(listLayout)

        self.uniqLabelList = EscapableQListWidget(self.multicolor)
        self.uniqLabelList.setToolTip(
            "Select label to start annotating for it. "
            "Press 'Esc' to deselect.")
        if self._config['labels']:
            self.uniqLabelList.addItems(self._config['labels'])
            self.multicolor.add_labels(self._config['labels'])
            self.uniqLabelList.update_color()
            if self._config['sort_labels']:
                self.uniqLabelList.sortItems()
        self.labelsdock = QtWidgets.QDockWidget(u'标签列表', self)
        self.labelsdock.setFeatures(
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable |
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetMovable |
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.labelsdock.setObjectName(u'Label List')
        self.labelsdock.setWidget(self.uniqLabelList)

        self.dock = QtWidgets.QDockWidget(u'多边形标签', self)
        self.dock.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.dock.setObjectName('Labels')
        self.dock.setWidget(self.labelListContainer)

        self.fileListWidget = ImageQListWidget()
        self.fileListWidget.itemSelectionChanged.connect(
            self.fileSelectionChanged)
        filelistLayout = QtWidgets.QVBoxLayout()
        filelistLayout.setContentsMargins(0, 0, 0, 0)
        filelistLayout.addWidget(self.fileListWidget)
        fileListContainer = QtWidgets.QWidget()
        fileListContainer.setLayout(filelistLayout)
        self.filedock = QtWidgets.QDockWidget(u'文件列表', self)
        self.filedock.setFeatures(
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable |
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetMovable |
            QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.filedock.setObjectName(u'Files')
        self.filedock.setWidget(fileListContainer)
        self.predict_result_dock = QtWidgets.QDockWidget(u'AI预测结果', self)
        self.predict_result_dock.setObjectName(u'predict_result')
        self.predict_result_edit = QtWidgets.QTextEdit(u"开启AI识别后会显示识别与标注信息")
        self.predict_result_edit.setReadOnly(True)
        self.predict_result_dock.setWidget(self.predict_result_edit)

        self.zoomWidget = ZoomWidget()
        self.colorDialog = ColorDialog(parent=self)

        self.canvas = self.labelList.canvas = Canvas()
        self.canvas.zoomRequest.connect(self.zoomRequest)

        scrollArea = QtWidgets.QScrollArea()
        scrollArea.setStyleSheet("color:green;background-color: black;") #bibaodi add for change background-color
        scrollArea.setWidget(self.canvas)
        scrollArea.setWidgetResizable(True)
        self.scrollBars = {
            Qt.Orientation.Vertical: scrollArea.verticalScrollBar(),
            Qt.Orientation.Horizontal: scrollArea.horizontalScrollBar(),
        }
        self.canvas.scrollRequest.connect(self.scrollRequest)

        self.canvas.newShape.connect(self.newShape)
        self.canvas.shapeMoved.connect(self.setDirty)
        self.canvas.selectionChanged.connect(self.shapesSelectionChanged)
        self.canvas.drawingPolygon.connect(self.toggleDrawingSensitive)
        self.canvas.deleteShapeRequested.connect(self.deleteSelectedShape)

        self.setCentralWidget(scrollArea)

        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.labelsdock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.filedock)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.predict_result_dock)

        self.dockFeatures = (QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetClosable |
                             QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.dock.setFeatures(self.dock.features() ^ self.dockFeatures)

        # Actions
        action = functools.partial(newAction, self)
        shortcuts = self._config['shortcuts']
        quit = action(u'退出', self.close, shortcuts['quit'], 'quit',
                      'Quit application')
        open_ = action(u'打开文件', self.openFile, shortcuts['open'], 'open',
                       'Open image or label file')
        opendir = action(u'打开目录', self.openDirDialog,
                         shortcuts['open_dir'], 'open', u'Open Dir')
        openNextImg = action(u'下一张图', self.openNextImg,
                             shortcuts['open_next'], 'next', u'Open Next', enabled=False)

        openPrevImg = action(u'上一张图', self.openPrevImg,
                             shortcuts['open_prev'], 'prev', u'Open Prev', enabled=False)

        toggleAutoPlay = action(
            u'播放/停止切换',
            self.toggleAutoPlay,
            shortcuts.get('toggle_play'),
            'start_play',
            'Toggle auto play',
            enabled=False
        )
        toggleAutoPlay.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.shortcutToggleAutoPlay = QtGui.QShortcut(QtGui.QKeySequence(shortcuts.get('toggle_play')), self)
        self.shortcutToggleAutoPlay.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcutToggleAutoPlay.activated.connect(self.handleToggleAutoPlayShortcut)

        save = action(u'保存', self.saveFile, shortcuts['save'], 'save',
                      'Save labels to file', enabled=False)
        saveAs = action(u'另存为', self.saveFileAs, shortcuts['save_as'],
                        'save-as', 'Save labels to a different file',
                        enabled=False)
        close = action(u'关闭', self.closeFile, shortcuts['close'], 'close',
                       'Close current file')
        color1 = action(u'多边形线条颜色', self.chooseColor1,
                        shortcuts['edit_line_color'], 'color_line',
                        'Choose polygon line color')
        color2 = action(u'多边形填充颜色', self.chooseColor2,
                        shortcuts['edit_fill_color'], 'color',
                        'Choose polygon fill color')

        createMode = action(u'标记多边形', self.setCreateMode,
                            shortcuts['create_polygon'], 'objects',
                            'Start drawing polygons', enabled=True)
        editMode = action(u'修改多边形', self.setEditMode,
                          shortcuts['edit_polygon'], 'edit',
                          'Move and edit polygons', enabled=True)

        delete = action(u'删除多边形', self.deleteSelectedByContext,
                        [shortcuts['delete_polygon'], 'Backspace'], 'cancel',
                        'Delete', enabled=False)
        delete.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        simplifyPoints = action(
            u'简化轮廓点',
            self.simplifySelectedPolygonPoints,
            shortcuts.get('simplify_points'),
            'apply',
            'Simplify selected polygon points',
            enabled=False
        )
        menu_copy = action(u'复制多边形', self.copySelectedShape,
                      shortcuts['duplicate_polygon'], 'copy',
                      'Create a duplicate of the selected polygon',
                      enabled=False)
        undoLastPoint = action(u'撤销上一个顶点', self.canvas.undoLastPoint,
                               shortcuts['undo_last_point'], 'undo',
                               'Undo last drawn point', enabled=False)

        undo = action(u'撤销', self.undoShapeEdit, shortcuts['undo'], 'undo',
                      'Undo last add and edit of shape', enabled=False)

        hideAll = action(u'隐藏所有标注',
                         functools.partial(self.togglePolygons, False), shortcuts['hide_all_polygons'],
                         icon='eye', tip='Hide all polygons', enabled=False)
        showAll = action(u'显示所有标注',
                         functools.partial(self.togglePolygons, True), shortcuts['show_all_polygons'],
                         icon='eye', tip='Show all polygons', enabled=False)

        hideOneType_AiPrediction = action(u'隐藏AI预测',
                         functools.partial(self.hideOneTypePolygons, Shape.show_hide_labels[0]), 'R',
                         icon='eye', tip='Hide AI-inference polygons', enabled=False)

        showOneType_AiPrediction = action(u'显示AI预测',
                         functools.partial(self.showOneTypePolygons, Shape.show_hide_labels[0]), 'F',
                         icon='eye', tip='Hide AI-inference polygons', enabled=False)

        hideOneType_humanLabel = action(u'隐藏人工标注',
                         functools.partial(self.hideOneTypePolygons, Shape.show_hide_labels[1]), 'T',
                         icon='eye', tip='Hide Mussel Vessel polygons', enabled=False)

        showOneType_humanLabel = action(u'显示人工标注',
                         functools.partial(self.showOneTypePolygons, Shape.show_hide_labels[1]), 'G',
                         icon='eye', tip='Hide Mussel Vessel polygons', enabled=False)

        hotkeys = []
        for i in range(10):
            _hotkey = action(u'快捷键{0}'.format(i), functools.partial(self.hideOrShow, i), str(i),
                         icon='eye', tip='Hide/Show', enabled=False)
            hotkeys.append(_hotkey)

        showLabelTextOnPolygons = action(
            u'显示标签名称',
            self.toggleTextOnPolygons,
            icon='text-on-polygon', tip='toggle Text On Polygons',
            checkable=True, enabled=True)

        changePolygonLine2Wide = action(
            u'边界审查',
            self.toggleWideLine, shortcuts['show_wide_line'],
            icon='ruler', tip=u'将线条宽度改为精度允许范围',
            checkable=True, enabled=False)

        multiColorShape = action(
            u'彩色图形',
            self.toggleMultiColor, shortcuts['multi_color_shape'],
            icon='rainbow', tip=u'线条颜色变成多种颜色',
            checkable=True, enabled=False)

        hideVertexes = action(
            u'取消顶点显示',
            self.hidePolygonVertexes, shortcuts['hide_vertex'],
            icon='hide_vertex', tip=u'多边形顶点取消着重显示',
            checkable=True, enabled=False)

        selectAllPolygons = action(
            u'全选', self.selectAllPolygons_, shortcuts['select_all_shapes'],
            icon='select_all', checkable=True, enabled=True
        )

        copyShapesToClipboard = action(u'复制',
                                       self.shapesCopy, shortcuts['copy_shape'],
                                       icon='copy2', enabled=True)
        pasteShapesFromClipboard = action(u'粘贴',
                                          self.shapesPaste, shortcuts['paste_shape'],
                                          icon='paste2', enabled=True)

        help = action(u'使用说明', self.tutorial, icon='help',
                      tip='Show tutorial page')

        modifyShowHide = action(u'修改显示(隐藏)功能', self.modifyShowHide, None, 'edit',
                       tip='change show or hide menu')

        useAiPredictor = action(
            u'AI预测功能',
            self.toggleAiPredictor,
            icon='Ai', tip='toggle Ai Predictor',
            checkable=True, enabled=True)
        useAiApproximate = action(
            u'显示原始轮廓',
            self.toggleAiApproximate,
            icon='approximate', tip='toggle Ai Approximate',
            checkable=True, enabled=False)
        usePredictionAsAnnotation = action(
            u'自动标注',
            self.transPrediction2Annotation,
            icon='apply', tip='将AI生成的预测轮廓转化为标注的多边形',
            checkable=False, enabled=False)
        useAiAutoDoppler = action(
            u'自动多普勒参数计算',
            self.toggleAiAutoDoppler,
            icon='apply', tip='根据血管轮廓计算血管中点, 走向以引用多普勒',
            checkable=False, enabled=False
        )
        useAiImageCLAHE = action(
            u'图片均衡化显示',
            self.toggleAiImageCLAHE,
            icon='apply', tip='将显示的图片应用均衡化处理后显示',
            checkable=False, enabled=False
        )
        showHeatMapImage = action(
            u'显示热图效果',
            self.toggleHeatMap,
            icon='apply', tip='将预测的效果显示为热图',
            checkable=False, enabled=False
        )

        ai_setting = action(
            u'设置',
            self.toggleAiSetting,
            icon='apply', tip='修改AI参数',
            checkable=False, enabled=True
        )

        timer_interval_setting = action(u'设置', self.toggleAutoPlaySetting, icon='apply', tip='修改AI参数',
                                        checkable=False, enabled=True)

        zoom = QtWidgets.QWidgetAction(self)
        zoom.setDefaultWidget(self.zoomWidget)
        self.zoomWidget.setWhatsThis(
            "Zoom in or out of the image. Also accessible with"
            " %s and %s from the canvas." %
            (fmtShortcut('%s,%s' % (shortcuts['zoom_in'],
                                    shortcuts['zoom_out'])),
             fmtShortcut("Ctrl+Wheel")))
        self.zoomWidget.setEnabled(False)

        zoomIn = action(u'放大', functools.partial(self.addZoom, 10),
                        shortcuts['zoom_in'], 'zoom-in',
                        'Increase zoom level', enabled=False)
        zoomOut = action(u'缩小', functools.partial(self.addZoom, -10),
                         shortcuts['zoom_out'], 'zoom-out',
                         'Decrease zoom level', enabled=False)
        zoomOrg = action(u'原始尺寸',
                         functools.partial(self.setZoom, 100),
                         shortcuts['zoom_to_original'], 'zoom',
                         'Zoom to original size', enabled=False)
        fitWindow = action(u'匹配窗口', self.setFitWindow,
                           shortcuts['fit_window'], 'fit-window',
                           'Zoom follows window size', checkable=True,
                           enabled=False)
        fitWidth = action(u'匹配宽度', self.setFitWidth,
                          shortcuts['fit_width'], 'fit-width',
                          'Zoom follows window width',
                          checkable=True, enabled=False)
        # Group zoom controls into a list for easier toggling.
        zoomActions = (self.zoomWidget, zoomIn, zoomOut, zoomOrg,
                       fitWindow, fitWidth)
        self.zoomMode = self.MANUAL_ZOOM
        self.scalers = {
            self.FIT_WINDOW: self.scaleFitWindow,
            self.FIT_WIDTH: self.scaleFitWidth,
            # Set to one to scale to 100% when loading files.
            self.MANUAL_ZOOM: lambda: 1,
        }

        edit = action(u'编辑标签', self.editLabel, shortcuts['edit_label'],
                      'edit', 'Modify the label of the selected polygon',
                      enabled=False)
        self.editButton.setDefaultAction(edit)
        editAssistMode = action(
            u'编辑模式',
            self.toggleEditingAssistMode,
            icon='edit',
            tip='启用后减少编辑过程中的确认步骤',
            checkable=True,
            enabled=True,
        )

        shapeLineColor = action(
            u'多边形线条颜色', self.chshapeLineColor, icon='color-line',
            tip='Change the line color for this specific shape', enabled=False)
        shapeFillColor = action(
            u'多边形填充颜色', self.chshapeFillColor, icon='color',
            tip='Change the fill color for this specific shape', enabled=False)

        labels = self.dock.toggleViewAction()
        labels.setText(u'显示/隐藏标签面板')

        # Lavel list context menu.
        labelMenu = QtWidgets.QMenu()
        addActions(labelMenu, (edit, delete))
        self.labelList.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.labelList.customContextMenuRequested.connect(
            self.popLabelListMenu)

        # Store actions for further handling.
        self.actions = struct(
            save=save, saveAs=saveAs, open=open_, close=close,
            lineColor=color1, fillColor=color2,
            delete=delete, edit=edit, copy=menu_copy,
            editAssistMode=editAssistMode,
            simplifyPoints=simplifyPoints,
            toggleAutoPlay=toggleAutoPlay,
            undoLastPoint=undoLastPoint, undo=undo,
            createMode=createMode, editMode=editMode,
            shapeLineColor=shapeLineColor, shapeFillColor=shapeFillColor,
            zoom=zoom, zoomIn=zoomIn, zoomOut=zoomOut, zoomOrg=zoomOrg,
            fitWindow=fitWindow, fitWidth=fitWidth,
            zoomActions=zoomActions,
            fileMenuActions=(open_, opendir, save, saveAs, close, quit),
            tool=(),
            editMenu=(editAssistMode, None, edit, menu_copy, delete, simplifyPoints, None,
                      undo, undoLastPoint, None,
                      copyShapesToClipboard, pasteShapesFromClipboard, selectAllPolygons, None,
                      color1, color2),
            menu=(
                createMode, editMode, edit, menu_copy,
                delete, simplifyPoints, shapeLineColor, shapeFillColor,
                undo, undoLastPoint,
            ),
            onLoadActive=(close, createMode, editMode,
                          openPrevImg, openNextImg,
                          toggleAutoPlay),

            onShapesPresent=(saveAs, hideAll, showAll, hideOneType_AiPrediction, showOneType_AiPrediction,
                             hideOneType_humanLabel, showOneType_humanLabel,
                             showLabelTextOnPolygons, hotkeys[0], hotkeys[1], hotkeys[2], hotkeys[3],hotkeys[4],
                             hotkeys[5], hotkeys[6], hotkeys[7], hotkeys[8], hotkeys[9],
                             changePolygonLine2Wide,
                             hideVertexes,
                             multiColorShape,
                             simplifyPoints,
                             usePredictionAsAnnotation, useAiApproximate, useAiAutoDoppler, useAiImageCLAHE, showHeatMapImage),
        )
        self.menu_ai = QtWidgets.QMenu(u'AI')
        self.menu_play = QtWidgets.QMenu(u'播放')

        self.menus = struct(
            file=self.menu(u'文件'),
            edit=self.menu(u'编辑'),
            view=self.menu(u'查看'),
            menu_play=self.menu_play,
            menu_ai=self.menu_ai,
            help=self.menu(u'帮助'),
            recentFiles=QtWidgets.QMenu(u'打开 最近'),
            labelList=labelMenu,
        )

        addActions(self.menus.file, (open_, opendir, self.menus.recentFiles,
                                     save, saveAs, close, None, quit))
        addActions(self.menus.help, (help, modifyShowHide))
        addActions(self.menus.view, (
            labels, None,
            hideVertexes, multiColorShape, None,
            zoomIn, zoomOut, zoomOrg, None,
            fitWindow, fitWidth, None,
            showLabelTextOnPolygons, changePolygonLine2Wide, None,
            hideAll, showAll, hideOneType_AiPrediction, showOneType_AiPrediction,
            hideOneType_humanLabel, showOneType_humanLabel, None,
            hotkeys[0], hotkeys[1], hotkeys[2], hotkeys[3], hotkeys[4], hotkeys[5], hotkeys[6], hotkeys[7], hotkeys[8],
            hotkeys[9], None))
        addActions(self.menus.menu_ai,
                   (useAiPredictor, useAiApproximate, useAiAutoDoppler, usePredictionAsAnnotation,
                    useAiImageCLAHE, showHeatMapImage, None, ai_setting, None))
        addActions(self.menus.menu_play, (openPrevImg, openNextImg, toggleAutoPlay,
                                          timer_interval_setting, None))
        self.menus.file.aboutToShow.connect(self.updateFileMenu)

        # Custom context menu for the canvas widget:
        addActions(self.canvas.menus[0], self.actions.menu)
        addActions(self.canvas.menus[1], (
            action('&Copy here', self.copyShape),
            action('&Move here', self.moveShape)))

        self.tools = self.toolbar('Tools')
        if self._config['ai_config']['available']:
            self.actions.tool = (
                open_, opendir, openNextImg, openPrevImg, save,
                None, createMode, menu_copy, delete, editMode, undo, None,
                zoomIn, zoom, zoomOut, fitWindow, fitWidth, None, usePredictionAsAnnotation, toggleAutoPlay)
        else:
            self.actions.tool = (
                open_, opendir, openNextImg, openPrevImg, save,
                None, createMode, menu_copy, delete, editMode, undo, None,
                zoomIn, zoom, zoomOut, fitWindow, fitWidth, None, toggleAutoPlay)

        self.statusBar().showMessage('%s started.' % __appname__)
        self.statusBar().show()
        self.editModeStatusLabel = QtWidgets.QLabel()
        self.statusBar().addPermanentWidget(self.editModeStatusLabel)
        self.updateEditingModeStatus()

        # Application state.
        self.image = QtGui.QImage()
        self.imagePath = None
        if self._config['auto_save'] and output is not None:
            warnings.warn('If `auto_save` argument is True, `output` argument '
                          'is ignored and output filename is automatically '
                          'set as IMAGE_BASENAME.json.')
        self.labeling_once = output is not None
        self.output = output
        self.recentFiles = []
        self.maxRecent = 7
        self.lineColor = None
        self.fillColor = None
        self.otherData = None
        self.zoom_level = 100
        self.fit_window = False

        if filename is not None and os.path.isdir(filename):
            self.importDirImages(filename, load=False)
        else:
            self.filename = filename

        # XXX: Could be completely declarative.
        # Restore application settings.
        self.settings = QtCore.QSettings('labelme', 'labelme')
        # FIXME: QSettings.value can return None on PyQt4
        self.recentFiles = self.settings.value('recentFiles', []) or []
        size = self.settings.value('window/size', QtCore.QSize(600, 500))
        position = self.settings.value('window/position', QtCore.QPoint(0, 0))
        self.resize(size)
        self.move(position)
        # or simply:
        # self.restoreGeometry(settings['window/geometry']
        self.restoreState(
            self.settings.value('window/state', QtCore.QByteArray()))
        self.lineColor = QtGui.QColor(
            self.settings.value('line/color', Shape.line_color))
        self.fillColor = QtGui.QColor(
            self.settings.value('fill/color', Shape.fill_color))
        Shape.line_color = self.lineColor
        Shape.fill_color = self.fillColor

        # Populate the File menu dynamically.
        self.updateFileMenu()
        # Since loading the file may take some time,
        # make sure it runs in the background.
        if self.filename is not None:
            self.queueEvent(functools.partial(self.loadFile, self.filename))

        # Callbacks:
        self.zoomWidget.valueChanged.connect(self.paintCanvas)

        self.populateModeActions()
        self.menuBar().addMenu(self.menu_play)
        if self._config['ai_config']['available'] and ai:
            self.menuBar().addMenu(self.menus.menu_ai)

    def ensure_ai_model_profiles(self):
        profile_fallback = copy.deepcopy(self._config.get('ai_config', {}))
        ai_models = self._config.get('ai_models')
        if not isinstance(ai_models, dict) or not ai_models:
            ai_models = {'carotid': profile_fallback}
            self._config['ai_models'] = ai_models
        active_model = self._config.get('active_ai_model', 'carotid')
        if active_model not in ai_models:
            active_model = next(iter(ai_models.keys()))
            self._config['active_ai_model'] = active_model
        self._config['ai_config'].update(copy.deepcopy(ai_models[active_model]))

    def get_active_ai_profile(self):
        self.ensure_ai_model_profiles()
        active_model = self._config['active_ai_model']
        return active_model, self._config['ai_models'][active_model]

    def init_predictor(self):
        if self.ai_config['use_predictor'] and ai:
            active_model, profile = self.get_active_ai_profile()
            model_files = ai.get_model_files_path([profile.get('model_file'),
                                                   profile.get('model_desc_file')])
            logger.info(f"ai: files:{model_files}")
            self.predictor = ai.PredictImage(model_file=model_files[0],
                                             model_desc_file=model_files[1],
                                             labellist=profile.get('labellist', []),
                                             threshs=profile.get('thresholds', []),
                                             heatmap_target=profile.get('heatmap_target'))
            logger.info(f"ai: active profile={active_model}")
        else:
            self.predictor = None
        self.contours = None
        return self.predictor

    def noShapes(self):
        return not self.labelList.itemsToShapes

    def populateModeActions(self):
        tool, menu = self.actions.tool, self.actions.menu
        self.tools.clear()
        addActions(self.tools, tool)
        self.canvas.menus[0].clear()
        addActions(self.canvas.menus[0], menu)
        self.menus.edit.clear()
        actions = (self.actions.createMode, self.actions.editMode)
        addActions(self.menus.edit, actions + self.actions.editMenu)

    def setDirty(self):
        if self._config['auto_save']:
            label_file = os.path.splitext(self.imagePath)[0] + '.json'
            self.saveLabels(label_file)
            return
        self.dirty = True
        self.actions.save.setEnabled(True)
        self.actions.undo.setEnabled(self.canvas.isShapeRestorable)
        title = __appname__
        if self.filename is not None:
            title = '{} - {}*'.format(title, self.filename)
        self.setWindowTitle(title)

    def setClean(self):
        self.dirty = False
        self.actions.save.setEnabled(False)
        self.actions.createMode.setEnabled(True)
        title = __appname__
        if self.filename is not None:
            title = '{} - {}'.format(title, self.filename)
        self.setWindowTitle(title)

    def toggleActions(self, value=True):
        """Enable/Disable widgets which depend on an opened image."""
        for z in self.actions.zoomActions:
            z.setEnabled(value)
        for action in self.actions.onLoadActive:
            action.setEnabled(value)

    def queueEvent(self, function):
        QtCore.QTimer.singleShot(0, function)

    def status(self, message, delay=5000):
        self.statusBar().showMessage(message, delay)

    def resetState(self):
        self.labelList.clear()
        self.filename = None
        self.imagePath = None
        self.imageData = None
        self.labelFile = None
        self.otherData = None
        self.canvas.resetState()

    def currentItem(self):
        items = self.labelList.selectedItems()
        if items:
            return items[0]
        return None

    def addRecentFile(self, filename):
        if filename in self.recentFiles:
            self.recentFiles.remove(filename)
        elif len(self.recentFiles) >= self.maxRecent:
            self.recentFiles.pop()
        self.recentFiles.insert(0, filename)

    # Callbacks

    def undoShapeEdit(self):
        self.canvas.restoreShape()
        self.labelList.clear()
        self.uniqLabelList.clear()
        self.loadShapes(self.canvas.shapes)
        self.actions.undo.setEnabled(self.canvas.isShapeRestorable)

    def tutorial(self):
        url = 'https://github.com/wkentaro/labelme/tree/master/examples/tutorial'  # NOQA
        webbrowser.open(url)

    def modifyShowHide(self):
        mbox = FunctionButtonModifyWindow()
        mbox.exec()
        showHideContent = mbox.content
        if not showHideContent:
            return
        else:
            Shape.show_hide_labels[0] = showHideContent[-1]
            print(Shape.show_hide_labels[0])
        return


    def toggleDrawingSensitive(self, drawing=True):
        """Toggle drawing sensitive.

        In the middle of drawing, toggling between modes should be disabled.
        """
        self.actions.editMode.setEnabled(not drawing)
        self.actions.undoLastPoint.setEnabled(drawing)
        self.actions.undo.setEnabled(not drawing)

    def simplifySelectedPolygonPoints(self):
        point_cfg = self._config.get('point_edit_config', {})
        min_point_distance = float(point_cfg.get('min_point_distance', 2.0))
        rdp_epsilon = float(point_cfg.get('rdp_epsilon', 1.5))
        max_passes = int(point_cfg.get('max_passes', 3))
        epsilon_scale = float(point_cfg.get('epsilon_scale', 1.6))
        changed, changed_shapes, reduced_total = self.canvas.simplifySelectedShapes(
            min_point_distance=min_point_distance,
            rdp_epsilon=rdp_epsilon,
            max_passes=max_passes,
            epsilon_scale=epsilon_scale,
        )
        if changed:
            self.setDirty()
            self.status(u"抽稀完成: {}个轮廓, 共减少{}个点".format(changed_shapes, reduced_total), 3000)
        else:
            self.status(u"当前选择无法继续抽稀，建议增大rdp_epsilon或min_point_distance", 3500)

    def deleteSelectedByContext(self):
        if self.canvas.deleteSelectedVertices():
            self.setDirty()
            return
        self.deleteSelectedShape()

    def toggleDrawMode(self, edit=True):
        self.canvas.setEditing(edit)
        self.actions.createMode.setEnabled(edit)
        self.actions.editMode.setEnabled(not edit)

    def setCreateMode(self):
        self.toggleDrawMode(False)

    def setEditMode(self):
        self.toggleDrawMode(True)

    def updateFileMenu(self):
        current = self.filename

        def exists(filename):
            return os.path.exists(str(filename))

        menu = self.menus.recentFiles
        menu.clear()
        files = [f for f in self.recentFiles if f != current and exists(f)]
        for i, f in enumerate(files):
            icon = newIcon('labels')
            action = QtWidgets.QAction(
                icon, '&%d %s' % (i + 1, QtCore.QFileInfo(f).fileName()), self)
            action.triggered.connect(functools.partial(self.loadRecent, f))
            menu.addAction(action)

    def popLabelListMenu(self, point):
        self.menus.labelList.exec_(self.labelList.mapToGlobal(point))

    def validateLabel(self, label):
        # no validation
        if self._config['validate_label'] is None:
            return True

        for i in range(len(self.uniqLabelList.labels)):
            l = self.uniqLabelList.labels[i]
            if self._config['validate_label'] in ['exact', 'instance']:
                if l == label:
                    return True
            if self._config['validate_label'] == 'instance':
                m = re.match(r'^{}-[0-9]*$'.format(l), label)
                if m:
                    return True
        return False

    def editLabel(self, item=None):
        if not self.canvas.editing():
            return
        item = item if item else self.currentItem()
        text = self.labelDialog.popUp(item.text())
        if text is None:
            return
        if not self.validateLabel(text):
            self.errorMessage('Invalid label',
                              "Invalid label '{}' with validation type '{}'"
                              .format(text, self._config['validate_label']))
            return
        item.setText(text)
        self.setDirty()
        if not self.uniqLabelList.findItems(text, Qt.MatchExactly):
            self.uniqLabelList.addItem(text)
            self.multicolor.add_label(text)
            if self._config['sort_labels']:
                self.uniqLabelList.sortItems()

    def fileSelectionChanged(self):
        items = self.fileListWidget.selectedItems()
        if not items:
            return
        item = items[0]

        if not self.mayContinue():
            return
        txt = item.text()
        currIndex = 0
        for i in self.imageList:
            if txt in i:
                currIndex = self.imageList.index(i)
        if currIndex < len(self.imageList):
            filename = self.imageList[currIndex]
            if filename:
                self.loadFile(filename)

    # React to canvas signals.
    def shapeSelectionChanged(self, selected=False):
        if self._noSelectionSlot:
            self._noSelectionSlot = False
        else:
            shape = self.canvas.selectedShape
            if shape:
                item = self.labelList.get_item_from_shape(shape)
                item.setSelected(True)
            else:
                self.labelList.clearSelection()
        self.actions.delete.setEnabled(selected)
        self.actions.copy.setEnabled(selected)
        self.actions.edit.setEnabled(selected)
        self.actions.shapeLineColor.setEnabled(selected)
        self.actions.shapeFillColor.setEnabled(selected)

    def shapesSelectionChanged(self, selected=False):
        for shape in self.canvas.shapes:
            item = self.labelList.get_item_from_shape(shape)
            try:
                if shape and shape.selected:
                    if not item.isSelected():
                        item.setSelected(True)
                else:
                    if item.isSelected():
                        item.setSelected(False)
            except Exception as e:
                print("shapesSelectionChanged:", e)
        if len(self.canvas.selectedShapes) > 0 or len(self.canvas.selectedVertices) > 0:
            self.actions.delete.setEnabled(True)
        else:
            self.actions.delete.setEnabled(False)
        if len(self.canvas.selectedShapes) > 1:
            selected = False
        self.actions.copy.setEnabled(selected)
        self.actions.edit.setEnabled(selected)
        self.actions.shapeLineColor.setEnabled(selected)
        self.actions.shapeFillColor.setEnabled(selected)

    def addLabel(self, shape):
        item = QtWidgets.QListWidgetItem(shape.label)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked)
        self.labelList.itemsToShapes.append((item, shape))
        self.labelList.addItem(item)
        self.labelList.sortItems()

        if not self.uniqLabelList.findItems(shape.label, Qt.MatchExactly):
            self.uniqLabelList.addItem(shape.label)
            self.multicolor.add_label(shape.label)
            self.uniqLabelList.update_color()
            if self._config['sort_labels']:
                self.uniqLabelList.sortItems()
        self.labelDialog.addLabelHistory(item.text())
        for action in self.actions.onShapesPresent:
            action.setEnabled(True)

    def remLabel(self, shape):
        item = self.labelList.get_item_from_shape(shape)
        self.labelList.takeItem(self.labelList.row(item))

    def loadShapes(self, shapes):
        if self.predictor:
            quality_info = ai.get_annotation_quality_info(shapes)
            self.predict_result_edit.setText(f"<斑块>标注信息提示: \n\t{quality_info[1]}")
        else:
            self.predict_result_edit.setText(f"开启AI识别后显示相关信息")
        for shape in shapes:
            self.addLabel(shape)

        for item, shape in self.labelList.itemsToShapes:
            item.setCheckState(Qt.Checked if Shape.show_all_polygon else Qt.Unchecked)
            for i in Shape.show_hide_labels:
                if lib.isKeywordInString(i, shape.label):
                    item.setCheckState(Qt.Checked if Shape.show_hide_global_state[str(i)] else Qt.Unchecked)
                if ai.ai_label_suffix in i and shape.is_generated_by_ai:  # 保持对ai预测polygon的隐藏与否的状态
                    item.setCheckState(Qt.Checked if Shape.show_hide_global_state[str(i)] else Qt.Unchecked)
                if ai.human_label_tag in i and not shape.is_generated_by_ai:  # 保持对人工标注polygon的隐藏与否的状态
                    item.setCheckState(Qt.Checked if Shape.show_hide_global_state[str(i)] else Qt.Unchecked)

        self.canvas.loadShapes(shapes)

    def loadLabels(self, shapes):
        s = []
        for label, points, line_color, fill_color in shapes:
            shape = Shape(label=label, multi_color=self.multicolor)
            for x, y in points:
                shape.addPoint(QtCore.QPointF(x, y))
            shape.close()
            s.append(shape)
            if line_color:
                shape.line_color = QtGui.QColor(*line_color)
            if fill_color:
                shape.fill_color = QtGui.QColor(*fill_color)
        if isinstance(self.contours, dict):  # 当数据已经标注的时候, 预测轮廓在这里加载20191010
            for label in self.contours:
                for contour in self.contours[label]:
                    shape = Shape(label=label+ai.ai_label_suffix, multi_color=self.multicolor)
                    shape.is_generated_by_ai = True
                    for point in contour:
                        shape.addPoint(QtCore.QPointF(point[0][0], point[0][1]))
                    shape.close()
                    s.append(shape)
                    if self.ai_config["auto_doppler"]:
                        s += ai.get_doppler_point(contour, Shape, label, self.multicolor)
        self.loadShapes(s)

    def saveLabels(self, filename):
        lf = LabelFile()

        def format_shape(s):
            return dict(label=str(s.label),
                        line_color=s.line_color.getRgb()
                        if s.line_color != self.lineColor else None,
                        fill_color=s.fill_color.getRgb()
                        if s.fill_color != self.fillColor else None,
                        points=[(p.x(), p.y()) for p in s.points])

        shapes = [format_shape(shape) for shape in self.labelList.shapes if not shape.is_generated_by_ai]
        try:
            imagePath = os.path.relpath(
                self.imagePath, os.path.dirname(filename))
            imageData = self.imageData if self._config['store_data'] else None
            lf.save(filename, shapes, imagePath, imageData,
                    self.lineColor.getRgb(), self.fillColor.getRgb(),
                    self.otherData)
            self.labelFile = lf
            # disable allows next and previous image to proceed
            # self.filename = filename
            return True
        except LabelFileError as e:
            self.errorMessage('Error saving label data', '<b>%s</b>' % e)
            return False

    def copySelectedShape(self):
        try:
            self.addLabel(self.canvas.copySelectedShape())
        except Exception as e:
            print("function[copySelectedShape] error:", e)
        else:
            self.shapeSelectionChanged(True)

    def labelSelectionChanged(self):
        item = self.currentItem()
        if item and self.canvas.editing():
            self._noSelectionSlot = True
            shape = self.labelList.get_shape_from_item(item)
            self.canvas.selectShape(shape)

    def listItemClick(self, item):
        self.canvas.clearSelectedShapes()
        items = self.labelList.selectedItems()
        for i in items:
            shape = self.labelList.get_shape_from_item(i)
            shape.selected = True
            if shape not in self.canvas.selectedShapes:
                self.canvas.selectedShapes.append(shape)
            self.canvas.selectedShape = shape

        self.canvas.selectionChanged.emit(True)
        self.canvas.repaint()
        return

    def labelItemChanged(self, item):
        shape = self.labelList.get_shape_from_item(item)
        label = str(item.text())
        if label != shape.label:
            shape.label = str(item.text())
            self.setDirty()
        else:  # User probably changed item visibility
            self.canvas.setShapeVisible(shape, item.checkState() == Qt.Checked)

    # Callback functions:

    def newShape(self):
        """Pop-up and give focus to the label editor.

        position MUST be in global coordinates.
        """
        items = self.uniqLabelList.selectedItems()
        text = None
        if items:
            text = items[0].text()
        text = self.labelDialog.popUp(text)
        if text is not None and not self.validateLabel(text):
            self.errorMessage('Invalid label',
                              "Invalid label '{}' with validation type '{}'"
                              .format(text, self._config['validate_label']))
            text = None
        if text is None:
            self.canvas.undoLastLine()
            self.canvas.shapesBackups.pop()
        else:
            self.addLabel(self.canvas.setLastLabel(text))
            self.actions.editMode.setEnabled(True)
            self.actions.undoLastPoint.setEnabled(False)
            self.actions.undo.setEnabled(True)
            self.setDirty()

    def scrollRequest(self, delta, orientation):
        units = - delta * 0.1  # natural scroll
        vertical = Qt.Orientation.Vertical
        horizontal = Qt.Orientation.Horizontal
        bar = self.scrollBars.get(orientation)
        if bar is None:
            incoming_value = getattr(orientation, 'value', orientation)
            vertical_value = getattr(vertical, 'value', vertical)
            horizontal_value = getattr(horizontal, 'value', horizontal)
            if incoming_value == vertical_value:
                bar = self.scrollBars.get(vertical)
            elif incoming_value == horizontal_value:
                bar = self.scrollBars.get(horizontal)
        if bar is None:
            return
        bar.setValue(bar.value() + bar.singleStep() * units)

    def setZoom(self, value):
        self.actions.fitWidth.setChecked(False)
        self.actions.fitWindow.setChecked(False)
        self.zoomMode = self.MANUAL_ZOOM
        self.zoomWidget.setValue(value)

    def addZoom(self, increment=10):
        self.setZoom(self.zoomWidget.value() + increment)

    def zoomRequest(self, delta, pos):
        canvas_width_old = self.canvas.width()

        units = delta * 0.1
        self.addZoom(units)

        canvas_width_new = self.canvas.width()
        if canvas_width_old != canvas_width_new:
            canvas_scale_factor = canvas_width_new / canvas_width_old

            x_shift = round(pos.x() * canvas_scale_factor) - pos.x()
            y_shift = round(pos.y() * canvas_scale_factor) - pos.y()

            self.scrollBars[Qt.Orientation.Horizontal].setValue(
                self.scrollBars[Qt.Orientation.Horizontal].value() + x_shift)
            self.scrollBars[Qt.Orientation.Vertical].setValue(
                self.scrollBars[Qt.Orientation.Vertical].value() + y_shift)

    def setFitWindow(self, value=True):
        if value:
            self.actions.fitWidth.setChecked(False)
        self.zoomMode = self.FIT_WINDOW if value else self.MANUAL_ZOOM
        self.adjustScale()

    def setFitWidth(self, value=True):
        if value:
            self.actions.fitWindow.setChecked(False)
        self.zoomMode = self.FIT_WIDTH if value else self.MANUAL_ZOOM
        self.adjustScale()

    def togglePolygons(self, value):
        Shape.show_all_polygon = value
        for i in Shape.show_hide_labels:
            Shape.show_hide_global_state[str(i)] = value

        for item, shape in self.labelList.itemsToShapes:
            item.setCheckState(Qt.Checked if value else Qt.Unchecked)

    def hideOneTypePolygons(self, keyword):
        Shape.show_hide_global_state[str(keyword)] = False
        for item, shape in self.labelList.itemsToShapes:
            if lib.isKeywordInString(keyword=keyword, string=shape.label) or \
                    (ai.ai_label_suffix in keyword and shape.is_generated_by_ai) or \
                    (ai.human_label_tag in keyword and not shape.is_generated_by_ai):
                item.setCheckState(Qt.Unchecked)

    def showOneTypePolygons(self, keyword):
        Shape.show_hide_global_state[str(keyword)] = True
        for item, shape in self.labelList.itemsToShapes:
            if lib.isKeywordInString(keyword=keyword, string=shape.label) or\
                    (ai.ai_label_suffix in keyword and shape.is_generated_by_ai) or \
                    (ai.human_label_tag in keyword and not shape.is_generated_by_ai):
                item.setCheckState(Qt.Checked)

    def hideOrShow(self, shortcut):
        logger.info("shortcut is >{0}. {1}".format(shortcut, Shape.show_hide_global_state))
        keystr = lib.HotKeys.hotkeyStr(shortcut)
        string = None
        for i in range(self.uniqLabelList.count()):
            combineText = self.uniqLabelList.item(i).text()
            if keystr in combineText:
                string = lib.HotKeys.split(combineText)
                break
        for item, shape in self.labelList.itemsToShapes:
            if lib.isKeywordInString(keyword=[string], string=shape.label):
                if item.checkState() == Qt.Checked:
                    item.setCheckState(Qt.Unchecked)
                    Shape.show_hide_global_state[shape.label] = True
                else:
                    item.setCheckState(Qt.Checked)
                    Shape.show_hide_global_state[shape.label] = False
        logger.info("shortcut is <{0}. {1}".format(shortcut, Shape.show_hide_global_state))

    def _startTimer(self):
        self.timer.start(self.timer_interval)

    def _stopTimer(self):
        self.timer.stop()

    def toggleAutoPlay(self, _value=False):
        if self.timer.isActive():
            self._stopTimer()
            return
        self._startTimer()

    def handleToggleAutoPlayShortcut(self):
        if hasattr(self, 'actions') and not self.actions.toggleAutoPlay.isEnabled():
            return
        self.toggleAutoPlay()

    def updateEditingModeStatus(self):
        if self.quick_edit_mode:
            self.editModeStatusLabel.setText(u'编辑模式: 开启(自动保存)')
        else:
            self.editModeStatusLabel.setText(u'编辑模式: 关闭')

    def toggleEditingAssistMode(self, checked=False):
        checked = bool(checked)
        if checked:
            yes = QtWidgets.QMessageBox.StandardButton.Yes
            no = QtWidgets.QMessageBox.StandardButton.No
            msg = u'开启后，修改将自动保存修改，无法撤回。是否继续？'
            answer = QtWidgets.QMessageBox.warning(
                self,
                u'编辑模式确认',
                msg,
                yes | no,
                no,
            )
            if answer != yes:
                self.actions.editAssistMode.blockSignals(True)
                self.actions.editAssistMode.setChecked(False)
                self.actions.editAssistMode.blockSignals(False)
                self.quick_edit_mode = False
                self.updateEditingModeStatus()
                return
        self.quick_edit_mode = checked
        self.updateEditingModeStatus()

    def toggleTextOnPolygons(self):
        Shape.label_text_on_polygon = not Shape.label_text_on_polygon
        self.repaint()

    def toggleMultiColor(self):
        Shape.shape_multi_color = not Shape.shape_multi_color
        self.uniqLabelList.toggle_colored(Shape.multi_color_object)
        self.uniqLabelList.update_color()
        self.repaint()

    def toggleWideLine(self):
        Shape.show_wide_line = not Shape.show_wide_line
        self.repaint()

    def toggleAiPredictor(self):
        self.ai_config['use_predictor'] = not self.ai_config['use_predictor']
        self.init_predictor()
        self.reloadCurrentImg()

    def toggleAiApproximate(self):
        if not self.ai_config['use_predictor']:
            self.errorMessage(u"温馨提示", u"AI识别开启后, 按钮才能有效")
            return
        self.ai_config['use_approximate'] = not self.ai_config['use_approximate']
        self.reloadCurrentImg()

    def toggleAiAutoDoppler(self):
        if not self.ai_config['use_predictor']:
            self.errorMessage(u"温馨提示", u"AI识别开启后, 按钮才能有效")
            return
        self.ai_config['auto_doppler'] = not self.ai_config['auto_doppler']
        self.reloadCurrentImg()

    def toggleAiImageCLAHE(self):
        self.ai_config['clahe_on_show_image'] = not self.ai_config['clahe_on_show_image']
        self.reloadCurrentImg()

    def toggleHeatMap(self):
        if not self.ai_config['use_predictor']:
            self.errorMessage(u"温馨提示", u"AI识别开启后, 按钮才能有效")
            return
        self.ai_config['show_heatmap'] = not self.ai_config['show_heatmap']
        self.togglePolygons(not self.ai_config['show_heatmap'])
        self.reloadCurrentImg()

    def toggleAiSetting(self):
        wd = AiParameterWindow(self._config)
        wd.exec()
        self.ensure_ai_model_profiles()
        self.init_predictor()
        self.reloadCurrentImg()

    def toggleAutoPlaySetting(self):
        wd = TimerIntervalSetWindows(self.timer_interval)
        wd.exec()
        self.timer_interval = wd.interval
        self._stopTimer()

    def transPrediction2Annotation(self):
        count = self.canvas.transferShape2Annotation()
        if count:
            self.setDirty()
            self.reloadCurrentImg()

    def hidePolygonVertexes(self):
        Shape.show_vertexes = not Shape.show_vertexes
        self.repaint()

    def format_shape(self, shapes):
        if (not isinstance(shapes, list)) or (len(shapes) < 1):
            return False, ""
        lst = []
        for s in shapes:
            d = dict(label=str(s.label),
                     points=[(p.x(), p.y()) for p in s.points])
            lst.append(d)
        j = json.dumps(lst)
        return True, j

    def shapesCopy(self):
        if len(self.canvas.shapes) < 1:
            return
        shapes = []
        for s in self.canvas.shapes:
            if s.selected:
                shapes.append(s)
        ret, s = self.format_shape(shapes)
        if ret:
            cb = QtWidgets.QApplication.clipboard()
            cb.setText(s)

    def shapesPaste(self):
        text = QtWidgets.QApplication.clipboard().text()
        try:
            dl = json.loads(text)
            for d in dl:
                s = Shape(label=d['label'], multi_color=self.multicolor)
                for x, y in d['points']:
                    s.addPoint(QtCore.QPointF(x, y))
                s.close()
                self.addLabel(self.canvas.addOneShape(s))
        except Exception as e:
            print("function[shapesPaste]:", e)
        else:
            self.shapesSelectionChanged(True)
            self.setDirty()
            self.repaint()

    def selectAllPolygons_(self):
        self.canvas.selectedShapes.clear()
        for s in self.canvas.shapes:
            if s not in self.canvas.selectedShapes:
                s.selected = True
                self.canvas.selectedShapes.append(s)

        if len(self.canvas.selectedShapes) > 0:
            self.canvas.selectedShape = self.canvas.selectedShapes[0]
            self.canvas.selectionChanged.emit(True)
            self.repaint()

    def loadFile(self, filename=None):
        """Load the specified file, or the last opened file if None."""
        # changing fileListWidget loads file
        if (filename in self.imageList and
                self.fileListWidget.currentRow() !=
                self.imageList.index(filename)):
            self.fileListWidget.setCurrentRow(self.imageList.index(filename))
            return

        self.resetState()
        self.canvas.setEnabled(False)
        if filename is None:
            filename = self.settings.value('filename', '')
        filename = str(filename)
        if not QtCore.QFile.exists(filename):
            self.errorMessage(
                'Error opening file', 'No such file: <b>%s</b>' % filename)
            return False
        # assumes same name, but json extension
        self.status("Loading %s..." % os.path.basename(str(filename)))
        label_file = os.path.splitext(filename)[0] + '.json'
        if QtCore.QFile.exists(label_file) and \
                LabelFile.isLabelFile(label_file):
            loaded_from_label_file = False
            try:
                self.labelFile = LabelFile(filename=label_file)
                #for i in self.labelFile.shapes:
                    #print("labelFile:", type(i), type(i[1]), i)
                # FIXME: PyQt4 installed via Anaconda fails to load JPEG
                # and JSON encoded images.
                # https://github.com/ContinuumIO/anaconda-issues/issues/131
                if QtGui.QImage.fromData(self.labelFile.imageData).isNull():
                    raise LabelFileError(
                        'Failed loading image data from label file.')
                loaded_from_label_file = True
            except LabelFileError as e:
                logger.warn(f"label file load failed, fallback to image only: {e}")
                self.status(u"标注文件异常，已降级为仅加载图像", 5000)
                self.imageData, read_error = read(filename, None)
                if self.imageData is None:
                    self.errorMessage(
                        'Error opening file',
                        "<p><b>%s</b></p>"
                        "<p>标签文件无效且原图读取失败: <i>%s</i></p>"
                        % (e, read_error))
                    self.status("Error reading %s" % label_file)
                    return False
                self.imagePath = filename
                self.labelFile = None
            if loaded_from_label_file:
                self.imageData = self.labelFile.imageData
                self.imagePath = os.path.join(os.path.dirname(label_file),
                                              self.labelFile.imagePath)
                self.lineColor = QtGui.QColor(*self.labelFile.lineColor)
                self.fillColor = QtGui.QColor(*self.labelFile.fillColor)
                self.otherData = self.labelFile.otherData
        else:
            # Load image:
            # read data first and store for saving into label file.
            self.imageData, read_error = read(filename, None)
            if self.imageData is not None:
                self.imagePath = filename  # the filename is image not JSON
            elif read_error:
                self.errorMessage(
                    'Error opening file',
                    "<p><b>读取图像文件失败</b></p><p>{}</p>".format(read_error))
                self.status("Error reading %s" % filename)
                return False
            self.labelFile = None
        image = decode_image_data_with_fallback(self.imageData)
        if self.ai_config["clahe_on_show_image"] and self.imageData is not None:
            image_copy = copy.deepcopy(self.imageData)
            try:
                image_clahe = ai.image_do_clahe(ai.imagedata_binary2ndarray(image_copy))
                image = QtGui.QImage.fromData(ai.imagedata_ndarray2binary(image_clahe))
            except Exception as e:
                logger.warn(f"CLAHE preview fallback: {e}")
        if self.predictor:
            _active_model, profile = self.get_active_ai_profile()
            epsilon = float(profile.get('epsilon', 0.01)) if self.ai_config['use_approximate'] else 0.0
            self.contours = None
            try:
                ret, val = self.predictor.process_predict(self.imageData, True, epsilon)  # 因为模型训练均采用了均衡化处理, 所以所有的预测也支持均衡化, 与显示的逻辑分开
            except Exception as e:
                logger.warn(f"AI predict exception, fallback to image only: {e}")
                self.status(u"AI预测异常，已降级为仅显示图像", 5000)
                ret, val = -1, None
            if ret:
               logger.warn(f"AI predict error, fallback to image only: {val}")
               self.status(u"AI预测失败，已降级为仅显示图像", 5000)
               self.contours = None
            else:
                self.contours = val

        if image.isNull():
            formats = ['*.{}'.format(fmt.data().decode())
                       for fmt in QtGui.QImageReader.supportedImageFormats()]
            self.errorMessage(
                'Error opening file',
                '<p>Make sure <i>{0}</i> is a valid image file.<br/>'
                'Supported image formats: {1}</p>'
                .format(filename, ','.join(formats)))
            self.status("Error reading %s" % filename)
            return False
        self.image = image
        self.filename = filename
        if self.predictor and self.ai_config["show_heatmap"]:
            heatmap_binary = ai.imagedata_ndarray2binary(self.predictor.get_heatmap())
            heatmap_image = QtGui.QImage.fromData(heatmap_binary) if heatmap_binary is not None else QtGui.QImage()
            if not heatmap_image.isNull():
                image = heatmap_image

        self.canvas.loadPixmap(QtGui.QPixmap.fromImage(image))
        if self.labelFile:
            self.loadLabels(self.labelFile.shapes)
        elif self.contours and isinstance(self.contours, dict):   # 当数据没有标注json的时候, 预测轮廓在这里加载20191010
            s = []
            for label in self.contours:
                for contour in self.contours[label]:
                    shape = Shape(label=label+ai.ai_label_suffix, multi_color=self.multicolor)
                    shape.is_generated_by_ai = True
                    for point in contour:
                        shape.addPoint(QtCore.QPointF(point[0][0], point[0][1]))
                    shape.close()
                    s.append(shape)
                    if self.ai_config['auto_doppler']:
                        s += ai.get_doppler_point(contour, Shape, label, self.multicolor)
            self.loadShapes(s)
        self.setClean()
        self.canvas.setEnabled(True)
        self.adjustScale(initial=True)
        self.paintCanvas()
        self.addRecentFile(self.filename)
        self.toggleActions(True)
        self.status("Loaded %s" % os.path.basename(str(filename)))
        return True

    def resizeEvent(self, event):
        if self.canvas and not self.image.isNull()\
           and self.zoomMode != self.MANUAL_ZOOM:
            self.adjustScale()
        super(MainWindow, self).resizeEvent(event)

    def paintCanvas(self):
        assert not self.image.isNull(), "cannot paint null image"
        self.canvas.scale = 0.01 * self.zoomWidget.value()
        self.canvas.adjustSize()
        self.canvas.update()

    def adjustScale(self, initial=False):
        value = self.scalers[self.FIT_WINDOW if initial else self.zoomMode]()
        self.zoomWidget.setValue(int(100 * value))

    def scaleFitWindow(self):
        """Figure out the size of the pixmap to fit the main widget."""
        e = 2.0  # So that no scrollbars are generated.
        w1 = self.centralWidget().width() - e
        h1 = self.centralWidget().height() - e
        a1 = w1 / h1
        # Calculate a new scale value based on the pixmap's aspect ratio.
        w2 = self.canvas.pixmap.width() - 0.0
        h2 = self.canvas.pixmap.height() - 0.0
        a2 = w2 / h2
        return w1 / w2 if a2 >= a1 else h1 / h2

    def scaleFitWidth(self):
        # The epsilon does not seem to work too well here.
        w = self.centralWidget().width() - 2.0
        return w / self.canvas.pixmap.width()

    def closeEvent(self, event):
        if not self.mayContinue():
            event.ignore()
        self.settings.setValue(
            'filename', self.filename if self.filename else '')
        self.settings.setValue('window/size', self.size())
        self.settings.setValue('window/position', self.pos())
        self.settings.setValue('window/state', self.saveState())
        self.settings.setValue('line/color', self.lineColor)
        self.settings.setValue('fill/color', self.fillColor)
        self.settings.setValue('recentFiles', self.recentFiles)
        # ask the use for where to save the labels
        # self.settings.setValue('window/geometry', self.saveGeometry())

    # User Dialogs #

    def loadRecent(self, filename):
        if self.mayContinue():
            self.loadFile(filename)

    def openPrevImg(self, _value=False):
        if not self.mayContinue():
            return

        if len(self.imageList) <= 0:
            return

        if self.filename is None:
            return

        currIndex = self.imageList.index(self.filename)
        filename = self.imageList[currIndex - 1]
        if filename:
            self.loadFile(filename)

    def openNextImg(self, _value=False, load=True):
        if not self.mayContinue():
            return
        total = len(self.imageList)
        if total <= 0:
            return

        if self.filename is None:
            filename = self.imageList[0]
        else:
            currIndex = self.imageList.index(self.filename)
            filename = self.imageList[(currIndex + 1) % total]
        self.filename = filename

        if self.filename and load:
            self.loadFile(self.filename)

    def reloadCurrentImg(self):
        if not self.mayContinue():
            return
        if self.filename:
            self.loadFile(self.filename)

    def openFile(self, _value=False):
        if not self.mayContinue():
            return
        path = os.path.dirname(str(self.filename)) if self.filename else '.'
        formats = ['*.{}'.format(fmt.data().decode())
                   for fmt in QtGui.QImageReader.supportedImageFormats()]
        filters = "Image & Label files (%s)" % ' '.join(
            formats + ['*%s' % LabelFile.suffix])
        filename = QtWidgets.QFileDialog.getOpenFileName(
            self, '%s - Choose Image or Label file' % __appname__,
            path, filters)
        filename, _ = filename
        filename = str(filename)
        if filename:
            self.loadFile(filename)

    def saveFile(self, _value=False):
        assert not self.image.isNull(), "cannot save empty image"
        if self.hasLabels():
            if self.labelFile:
                # DL20180323 - overwrite when in directory
                self._saveFile(self.labelFile.filename)
            elif self.output:
                self._saveFile(self.output)
            else:
                self._saveFile(self.saveFileDialog())

    def saveFileAs(self, _value=False):
        assert not self.image.isNull(), "cannot save empty image"
        if self.hasLabels():
            self._saveFile(self.saveFileDialog())

    def saveFileDialog(self):
        caption = '%s - Choose File' % __appname__
        filters = 'Label files (*%s)' % LabelFile.suffix
        dlg = QtWidgets.QFileDialog(self, caption, self.currentPath(), filters)
        dlg.setDefaultSuffix(LabelFile.suffix[1:])
        dlg.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
        dlg.setOption(QtWidgets.QFileDialog.Option.DontConfirmOverwrite, False)
        dlg.setOption(QtWidgets.QFileDialog.Option.DontUseNativeDialog, False)
        basename = os.path.splitext(self.filename)[0]
        default_labelfile_name = os.path.join(
            self.currentPath(), basename + LabelFile.suffix)
        filename = dlg.getSaveFileName(
            self, 'Choose File', default_labelfile_name,
            'Label files (*%s)' % LabelFile.suffix)
        filename, _ = filename
        filename = str(filename)
        return filename

    def _saveFile(self, filename):
        if filename and self.saveLabels(filename):
            self.addRecentFile(filename)
            self.setClean()
            if self.labeling_once:
                self.close()

    def closeFile(self, _value=False):
        if not self.mayContinue():
            return
        self.resetState()
        self.setClean()
        self.toggleActions(False)
        self.canvas.setEnabled(False)
        self.actions.saveAs.setEnabled(False)

    # Message Dialogs. #
    def hasLabels(self):
        if not self.labelList.itemsToShapes:
            self.errorMessage(
                'No objects labeled',
                'You must label at least one object to save the file.')
            return False
        return True

    def mayContinue(self):
        if not self.dirty:
            return True
        if self.quick_edit_mode:
            self.saveFile()
            return not self.dirty
        mb = QtWidgets.QMessageBox
        msg = 'Save annotations to "{}" before closing?'.format(self.filename)
        answer = mb.question(self,
                             'Save annotations?',
                             msg,
                             mb.StandardButton.Save | mb.StandardButton.Discard | mb.StandardButton.Cancel,
                             mb.StandardButton.Save)
        if answer == mb.StandardButton.Discard:
            return True
        elif answer == mb.StandardButton.Save:
            self.saveFile()
            return True
        else:  # answer == mb.StandardButton.Cancel
            return False

    def errorMessage(self, title, message):
        return QtWidgets.QMessageBox.critical(
            self, title, '<p><b>%s</b></p>%s' % (title, message))

    def currentPath(self):
        return os.path.dirname(str(self.filename)) if self.filename else '.'

    def chooseColor1(self):
        color = self.colorDialog.getColor(
            self.lineColor, 'Choose line color', default=DEFAULT_LINE_COLOR)
        if color:
            self.lineColor = color
            # Change the color for all shape lines:
            Shape.line_color = self.lineColor
            self.canvas.update()
            self.setDirty()

    def chooseColor2(self):
        color = self.colorDialog.getColor(
            self.fillColor, 'Choose fill color', default=DEFAULT_FILL_COLOR)
        if color:
            self.fillColor = color
            Shape.fill_color = self.fillColor
            self.canvas.update()
            self.setDirty()

    def deleteSelectedShape(self):
        yes, no = QtWidgets.QMessageBox.StandardButton.Yes, QtWidgets.QMessageBox.StandardButton.No
        msg = 'You are about to permanently delete this polygon, ' \
              'proceed anyway?'
        if not self.quick_edit_mode:
            if yes != QtWidgets.QMessageBox.warning(self, 'Attention', msg, yes | no):
                return
        count = len(self.canvas.selectedShapes)
        for i in range(count):
            logger.info("item in i={0} is going to be deleted".format(i))
            self.canvas.selectedShape = self.canvas.selectedShapes[0]
            self.remLabel(self.canvas.deleteSelected())
        self.setDirty()
        self.shapeSelectionChanged(False)  # disable delete/copy button
        if self.noShapes():
            for action in self.actions.onShapesPresent:
                action.setEnabled(False)

    def chshapeLineColor(self):
        color = self.colorDialog.getColor(
            self.lineColor, 'Choose line color', default=DEFAULT_LINE_COLOR)
        if color:
            self.canvas.selectedShape.line_color = color
            self.canvas.update()
            self.setDirty()

    def chshapeFillColor(self):
        color = self.colorDialog.getColor(
            self.fillColor, 'Choose fill color', default=DEFAULT_FILL_COLOR)
        if color:
            self.canvas.selectedShape.fill_color = color
            self.canvas.update()
            self.setDirty()

    def copyShape(self):
        self.canvas.endMove(copy=True)
        self.addLabel(self.canvas.selectedShape)
        self.setDirty()

    def moveShape(self):
        self.canvas.endMove(copy=False)
        self.setDirty()

    def openDirDialog(self, _value=False, dirpath=None):
        if not self.mayContinue():
            return

        defaultOpenDirPath = dirpath if dirpath else '.'
        if self.lastOpenDir and os.path.exists(self.lastOpenDir):
            defaultOpenDirPath = self.lastOpenDir
        else:
            defaultOpenDirPath = os.path.dirname(self.filename) \
                if self.filename else '.'

        targetDirPath = str(QtWidgets.QFileDialog.getExistingDirectory(
            self, '%s - Open Directory' % __appname__, defaultOpenDirPath,
            QtWidgets.QFileDialog.Option.ShowDirsOnly |
            QtWidgets.QFileDialog.Option.DontResolveSymlinks))
        self.importDirImages(targetDirPath)

    @property
    def imageList(self):
        #lst = []
        lst = self.fileListWidget.images
        #for i in range(self.fileListWidget.count()):
        #    item = self.fileListWidget.item(i)
        #    lst.append(item.text())
        return lst

    def importDirImages(self, dirpath, load=True):
        if not self.mayContinue() or not dirpath:
            return

        self.lastOpenDir = dirpath
        self.filename = None
        self.fileListWidget.clear()
        for imgPath in self.scanAllImages(dirpath):
            item = QtWidgets.QListWidgetItem(os.path.basename(imgPath))
            self.fileListWidget.addItem(item)
            self.fileListWidget.images = imgPath
        self.openNextImg(load=load)

    def scanAllImages(self, folderPath):
        extensions = ['.%s' % fmt.data().decode("ascii").lower()
                      for fmt in QtGui.QImageReader.supportedImageFormats()]
        images = []

        for root, dirs, files in os.walk(folderPath):
            for file in files:
                if file.lower().endswith(tuple(extensions)):
                    relativePath = os.path.join(root, file)
                    images.append(relativePath)
        images.sort(key=lambda x: x.lower())
        return images


def inverted(color):
    return QtGui.QColor(*[255 - v for v in color.getRgb()])


def read(filename, default=None):
    try:
        with open(filename, 'rb') as f:
            return f.read(), None
    except Exception as e:
        return default, str(e)


def decode_image_data_with_fallback(image_data):
    image = QtGui.QImage.fromData(image_data) if image_data else QtGui.QImage()
    if not image.isNull():
        return image
    if not image_data or not ai:
        return image
    try:
        decoded = ai.imagedata_binary2ndarray(image_data)
        image_binary = ai.imagedata_ndarray2binary(decoded)
        return QtGui.QImage.fromData(image_binary)
    except Exception as e:
        logger.warn(f"decode fallback failed: {e}")
        return image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', '-V', action='store_true',
                        help='show version')
    parser.add_argument('filename', nargs='?', help='image or label filename')
    parser.add_argument('--output', '-O', '-o', help='output label name')
    parser.add_argument('--config', dest='config_file', help='config file')
    # config
    parser.add_argument('--nodata', dest='store_data', action='store_false',
                        help='stop storing image data to JSON file')
    parser.add_argument('--autosave', dest='auto_save', action='store_true',
                        help='auto save')
    parser.add_argument('--labels',
                        help='comma separated list of labels OR file '
                        'containing one label per line')
    parser.add_argument('--nosortlabels', dest='sort_labels',
                        action='store_false', help='stop sorting labels')
    parser.add_argument('--validatelabel', dest='validate_label',
                        choices=['exact', 'instance'],
                        help='label validation types')
    args = parser.parse_args()

    if args.version:
        print('{0} {1}'.format(__appname__, __version__))
        sys.exit(0)

    if args.labels is None:
        if args.validate_label is not None:
            logger.error('--labels must be specified with --validatelabel or '
                         'validate_label: true in the config file '
                         '(ex. ~/.labelmerc).')
            sys.exit(1)
    else:
        if os.path.isfile(args.labels):
            args.labels = [l.strip() for l in open(args.labels, 'r', encoding='utf-8-sig')
                           if l.strip()]
        else:
            args.labels = [l for l in args.labels.split(',') if l]

    config_from_args = args.__dict__
    config_from_args.pop('version')
    filename = config_from_args.pop('filename')
    output = config_from_args.pop('output')
    config_file = config_from_args.pop('config_file')
    config = get_config(config_from_args, config_file)

    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(__appname__)
    app.setWindowIcon(newIcon('icon'))
    win = MainWindow(config=config, filename=filename, output=output)
    win.show()
    win.raise_()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
