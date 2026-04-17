# -*- mode: python -*-
# vim: ft=python


block_cipher = None


a = Analysis(
    ['labelme/app.py'],
    pathex=['labelme'],
    binaries=[],
    datas=[
        ('labelme/config/default_config.yaml', 'labelme/config'),
        ('labelme/icons/*', 'labelme/icons'),
    ],
    hiddenimports=[
        'numpy',
        'matplotlib',
        'PIL',
        'yaml',
        'qtpy',
        'PyQt5',
        'shapely',
        'cv2',
        'tensorflow',
        'labelme.utils',
        'labelme.lib',
        'labelme.shape',
        'labelme.canvas',
        'labelme.labelDialog',
        'labelme.labelFile',
        'labelme.colorDialog',
        'labelme.toolBar',
        'labelme.zoomWidget',
        'labelme.ai',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name='labelme',
    debug=True,
    strip=False,
    upx=False,
    console=True,
    icon='labelme/icons/icon.ico',
    version='version_windows.rc'
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    name='labelme.debug',
)