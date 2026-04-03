# Setup & Compatibility Guide

This project is a customized fork of [labelme](https://github.com/wkentaro/labelme) with AI inference support (TFLite/TensorFlow). The following documents how to get it running on a modern Python environment.

---

## Requirements

- Python 3.13+
- conda (recommended) / pip / uv
- Linux with X11 or Wayland (tested on Ubuntu/GNOME)
- 64-bit OS (AI module is disabled on 32-bit)

---

## Installation

### conda (recommended)

```bash
conda env create -f environment.yml
conda activate labelme
pip install -e .
```

### pip

```bash
pip install -r requirements.txt
pip install -e .
```

### uv

```bash
# Create and activate the venv first (required — uv pip install alone
# installs into the cache, not a Python your shell can see)
uv venv --python 3.13
source .venv/bin/activate

uv pip install -r requirements.txt
uv pip install -e . --no-build-isolation
```

> If you see a `setuptools.backends` build error, install setuptools first:
> ```bash
> uv pip install setuptools
> uv pip install -e . --no-build-isolation
> ```
>
> To suppress the hardlink warning (cache on a different filesystem):
> ```bash
> export UV_LINK_MODE=copy
> ```

---

## Running

```bash
# Using the launcher script (handles Qt plugin conflicts)
./run_labelme.sh

# Or manually
QT_QPA_PLATFORM=xcb python labelme/app.py

# Or via installed entry point
QT_QPA_PLATFORM=xcb labelme
```

---

## Known Issues & Fixes Applied

### 1. `imp` module removed (Python 3.12+)

`setup.py` used the removed `imp` module to load `_version.py`.

**Fix:** replaced with `importlib.util`.

```python
# before
import imp
version = imp.load_source('_version', path).__version__

# after
import importlib.util
spec = importlib.util.spec_from_file_location('_version', path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
version = mod.__version__
```

---

### 2. `cv2.findContours` returns 2 values (OpenCV 4+)

OpenCV 3 returned `(image, contours, hierarchy)`. OpenCV 4+ returns `(contours, hierarchy)`.

**Fix:** updated two calls in `labelme/ai.py`.

```python
# before
img_procssed, contours, _ = cv2.findContours(...)
_, contours, _ = cv2.findContours(...)

# after
contours, _ = cv2.findContours(...)
```

---

### 3. `polylabel` not on PyPI

`labelme/shape.py` imported `polylabel` as a top-level package, but it only exists as a local module inside the `labelme` package.

**Fix:** changed to a relative import in `labelme/shape.py`.

```python
# before
import polylabel

# after
from labelme import polylabel
```

---

### 4. Qt platform plugin conflict with cv2

`cv2` overwrites `QT_QPA_PLATFORM_PLUGIN_PATH` at import time, pointing it to its own bundled Qt plugins. These are incompatible with PyQt5, causing the app to abort with:

```
Could not load the Qt platform plugin "xcb" in ".../cv2/qt/plugins"
```

**Fix:** reset the env var to PyQt5's plugin path immediately after `cv2` is imported in `labelme/ai.py`.

```python
import cv2
import os as _os
_pyqt5_plugins = os.path.join(
    os.path.dirname(__import__('PyQt5').__file__), 'Qt5', 'plugins', 'platforms'
)
if _os.path.isdir(_pyqt5_plugins):
    _os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = _pyqt5_plugins
```

The `run_labelme.sh` launcher also sets `QT_QPA_PLATFORM=xcb` explicitly.

---

### 5. `QPoint` rejects float arguments (PyQt5 5.15+)

`canvas.py` passed float values to `QtCore.QPoint()`, which now strictly requires `int`.

**Fix:** cast to `int` in `labelme/canvas.py`.

```python
# before
return QtCore.QPoint(x, y)

# after
return QtCore.QPoint(int(x), int(y))
```

---

### 6. `QPainter.drawText` and `fontMetrics().width()` removed

`shape.py` passed floats to `drawText(x, y, text)` and used the removed `fontMetrics().width()`.

**Fix:** cast coordinates to `int` and replace `width()` with `horizontalAdvance()` in `labelme/shape.py`.

```python
# before
center_x = re_ponit[0] - painter.fontMetrics().width(text) / 2
painter.drawText(center_x, center_y, text)

# after
center_x = re_ponit[0] - painter.fontMetrics().horizontalAdvance(text) / 2
painter.drawText(int(center_x), int(center_y), text)
```

---

## Dependency Versions (tested)

| Package          | Version   |
|------------------|-----------|
| Python           | 3.13.2    |
| matplotlib       | 3.10.8    |
| numpy            | 2.4.0     |
| Pillow           | 12.1.0    |
| PyYAML           | 6.0.3     |
| qtpy             | 2.4.3     |
| pyqt6            | 6.11.0    |
| shapely          | 2.1.2     |
| opencv-python    | 4.11.0.86 |
| tensorflow       | 2.20.0    |
