from qtpy import QtWidgets

from labelme import __appname__


class FunctionButtonModifyWindow(QtWidgets.QDialog):
    def __init__(self):
        super().__init__()
        self.content = None
        self.initUI()

    def initUI(self):
        self.setFixedSize(440, 320)
        self.setWindowTitle(__appname__)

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
