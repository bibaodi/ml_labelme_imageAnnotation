**背景**

因为标注工具(labelme)在给使用windowsXP的医生演示的时候出现不能运行的问题, 为了解决这个问题, 需要解决XP中的程序兼容性.下面按照问题出现的过程将问题以及解决方法进行记录.

**过程**

1. xp目前支持的python最高版本为 python3.4  , 需要下载并本地安装x86版本的python3.4 . 因为找到的版本是python3.4.4 因此就直接安装了这个版本. 选择安装的路径是默认的路径"c:\python34"
2. python程序安装完成后, 如果没有将python所在路径添加到环境变量PATH的话,需要手动添加.
3. 安装x86版本的git 方面后面代码的下载. git版本 <=2.10.0
4. 到下载的目录下按照labelme的指导进行程序的编译过程, 这个时候会出现一个问题提示matplotlib安装失败, 这是因为pip的版本太久, 通过执行 python -m pip install --upgrade pip 可以解决问题. 然后重新执行 pip install . 
5. 继续执行后面的工作, 在安装pyinstaller的时候, 会出现pywin32相关的错误, 通过手动下载 pypi-219-cp34-none-win32.whl 可以解决问题. [参考链接](https://superuser.com/questions/1300163/how-to-install-pyinstaller-in-python-3-4-3) , [pypi-219](https://pypi.org/project/pypiwin32/219/#files)
6. 因为pyqt5在pip中不能支持python3.4, 因此需要手动安装pyqt5. 下载PyQt5-5.4.1-gpl-Py3.4-Qt5.4.1-x32.exe 然后直接按照下一步的方式进行安装.[参考链接](https://stackoverflow.com/questions/37150509/how-to-install-pyqt5-for-python-3-4-version), [pyqt5-5.4.1](https://sourceforge.net/projects/pyqt/files/PyQt5/PyQt-5.4.1/)
7. 截止到现在, 编译环境算是搭建完成. 下面是程序不能够正常运行的问题. 因为labelme.spec默认将程序打包为一个单一程序exe这样的话就会导致调试困难, 因为文件缺失等问题难以查看, 这里需要将labelme.spec文件修改一下, 将程序打包到一个目录下. 其他内容不变只是将exe;app内容进行修改,修改后的内容如下:
```
exe = EXE(
    pyz,
    a.scripts,
    name='labelme',
    exclude_binaries=True,
    debug=True,
    strip=False,
    upx=True,
    runtime_tmpdir='temp',
    console=True,
    icon='labelme/icons/icon.ico',
)
app = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
	strip=False,
    upx=True,
    name='labelme.app'
)
```

8. 这样, 执行 pyinstaller labelme.spec 后, 在dist目录下就会出现文件夹 labelme.app ,这就是我们的目标文件夹. 此文件夹下有一个程序文件 labelme.exe . 这个时候执行此程序会出现一个错误: This application failed to start because it could not find ot load the qt platform plugin windows 解决这个问题的方法是:在labelme.exe同级目录添加一个文件, 文件名为 qt.conf 文件内容为:
```
[Paths]
Prefix = ./PyQt5/Qt
```
	- 说明1: qt.conf文件的内容其实是为了告诉labelme.exe报告的那个错误中描述的plugin的路径也就是Pyqt5文件夹下的plugins文件夹的路径. 
	- 说明2: 文件路径需要使用linux格式,目录之间用斜杠"/"连接, 不能用windows里面的反斜杠"\\"

9. 完成上述修改后, 程序就可正常执行了.
