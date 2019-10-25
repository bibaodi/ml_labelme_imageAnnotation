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
        ('models/*', 'models')
    ],
    hiddenimports=['absl', 'wrapt', 'gast', 'astor', 'termcolor', 'keras_applications', 'keras_preprocessing', 'protobuf'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['matplotlib'],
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
    debug=False,
    strip=False,
    upx=True,
    console=False,
    icon='labelme/icons/icon.ico',
    version='version_windows.rc'
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    name='labelme.app',
)
