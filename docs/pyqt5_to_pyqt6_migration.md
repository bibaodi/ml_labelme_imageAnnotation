# PyQt5 → PyQt6 Migration Record

**Date:** 2026-04-03  
**Scope:** Replace all hardcoded PyQt5 references with qtpy abstractions and upgrade to Qt6.

---

## Files Changed

### `labelme/ai.py`
- Removed hardcoded `PyQt5` / `Qt5` plugin path workaround.
- Replaced with a runtime probe that tries `PyQt6/Qt6` first, then falls back to `PyQt5/Qt5`, using `qtpy`-agnostic logic.

### `labelme/lib.py`
- `QRegExpValidator` + `QRegExp` removed in Qt6.
- Replaced with `QRegularExpressionValidator` + `QRegularExpression`.

### `labelme/canvas.py`
- Removed `QT_VERSION` import and `QT5` flag.
- `ev.pos()` / `ev.posF()` conditional replaced with `ev.position()` (Qt6 unified API).
- `offsetToCenter()` now always returns `QPointF` (removed `QPoint` branch).
- `wheelEvent` simplified to Qt6 `angleDelta()` API; removed Qt4 `orientation()`/`delta()` branch.
- `mouseReleaseEvent`: `menu.exec_()` → `menu.exec()`, `ev.pos()` → `ev.position().toPoint()`.
- All bare Qt enum references updated to fully-qualified form required by Qt6:
  - `Qt.ArrowCursor` → `Qt.CursorShape.ArrowCursor` (and other cursors)
  - `Qt.WheelFocus` → `Qt.FocusPolicy.WheelFocus`
  - `Qt.LeftButton` / `Qt.RightButton` → `Qt.MouseButton.*`
  - `Qt.NoModifier` / `Qt.ControlModifier` → `Qt.KeyboardModifier.*`
  - `Qt.Horizontal` / `Qt.Vertical` → `Qt.Orientation.*`
  - `Qt.Key_Escape` / `Qt.Key_Return` → `Qt.Key.*`

### `labelme/app.py`
- Removed `QT_VERSION` import and `QT5` flag.
- File dialog `if QT5: filename, _ = filename` blocks replaced with unconditional tuple unpack (Qt6 always returns a tuple, same as Qt5).
- All `exec_()` calls → `exec()`: `app.exec_()`, `mbox.exec_()`, `wd.exec_()` (×2).

### `labelme/colorDialog.py`
- `self.exec_()` → `self.exec()`.

### `labelme/labelDialog.py`
- Removed `QT_VERSION` import and `QT5` flag (were unused after prior cleanup).
- `self.exec_()` → `self.exec()`.

### `requirements.txt`
- `pyqt5>=5.15.11` → `pyqt6>=6.7.0`

### `environment.yml`
- `pyqt5>=5.15.11` → `pyqt6>=6.7.0`

### `setup.py`
- Detection priority changed from `PyQt5 → PySide2 → PyQt4` to `PyQt6 → PyQt5`.
- Removed Python 2 / PySide2 / PyQt4 fallback branches (EOL).
- Default auto-install now uses `pyqt6`.

---

## Key Qt5 → Qt6 API Notes

| Qt5 | Qt6 |
|-----|-----|
| `QRegExp` / `QRegExpValidator` | `QRegularExpression` / `QRegularExpressionValidator` |
| `ev.pos()` (mouse events) | `ev.position()` returns `QPointF` |
| `QWheelEvent.delta()` / `orientation()` | `QWheelEvent.angleDelta()` |
| `QDialog.exec_()` | `QDialog.exec()` |
| `QApplication.exec_()` | `QApplication.exec()` |
| Bare enum `Qt.LeftButton` | `Qt.MouseButton.LeftButton` |
| `QMenu.exec_()` | `QMenu.exec()` |

---

## Environment Update Commands

```bash
# pip
pip install -r requirements.txt

# uv
uv pip install -r requirements.txt

# conda
conda env update -f environment.yml --prune
```
