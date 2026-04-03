#!/bin/bash
# Fix Qt plugin conflict between cv2 and PyQt5
export QT_QPA_PLATFORM_PLUGIN_PATH=/mnt/datas/miniconda3/lib/python3.13/site-packages/PyQt5/Qt5/plugins/platforms
export QT_QPA_PLATFORM=xcb
exec labelme "$@"
