from qtpy import QtCore
from qtpy import QtGui
from qtpy import QtWidgets
import numpy as np
import cv2
from shapely import geometry
from labelme import ai_inference as ai

from labelme.lib import distance
from labelme.shape import Shape


# TODO(unknown):
# - [maybe] Find optimal epsilon value.


CURSOR_DEFAULT = QtCore.Qt.CursorShape.ArrowCursor
CURSOR_POINT = QtCore.Qt.CursorShape.PointingHandCursor
CURSOR_DRAW = QtCore.Qt.CursorShape.CrossCursor
CURSOR_MOVE = QtCore.Qt.CursorShape.ClosedHandCursor
CURSOR_GRAB = QtCore.Qt.CursorShape.OpenHandCursor


class Canvas(QtWidgets.QWidget):
    zoomRequest = QtCore.Signal(int, QtCore.QPoint)
    scrollRequest = QtCore.Signal(int, int)
    newShape = QtCore.Signal()
    selectionChanged = QtCore.Signal(bool)
    shapeMoved = QtCore.Signal()
    drawingPolygon = QtCore.Signal(bool)
    deleteShapeRequested = QtCore.Signal()

    CREATE, EDIT = 0, 1

    epsilon = 11.0

    def __init__(self, *args, **kwargs):
        super(Canvas, self).__init__(*args, **kwargs)
        # Initialise local state.
        self.mode = self.EDIT
        self.shapes = []
        self.shapesBackups = []
        self.current = None
        self.selectedShape = None  # save the selected shape here
        self.selectedShapes = []  # save the selected shapes here for multi-select
        self.selectedShapeCopy = None
        self.lineColor = QtGui.QColor(0, 0, 255)
        self.line = Shape(line_color=self.lineColor)
        self.prevPoint = QtCore.QPointF()
        self.lastDrawingPos = None
        self.offsets = QtCore.QPointF(), QtCore.QPointF()
        self.scale = 1.0
        self.pixmap = QtGui.QPixmap()
        self.visible = {}
        self._hideBackround = False
        self.hideBackround = False
        self.hShape = None
        self.hVertex = None
        self.movingShape = False
        self._painter = QtGui.QPainter()
        self._cursor = CURSOR_DEFAULT
        self.selectedVertices = []
        self.selectionRect = None
        self.selectionRectStart = None
        self.draggingSelectedVertices = False
        # Menus:
        self.menus = (QtWidgets.QMenu(), QtWidgets.QMenu())
        # Set widget options.
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.WheelFocus)

    def storeShapes(self):
        shapesBackup = []
        for shape in self.shapes:
            shapesBackup.append(shape.copy())
        if len(self.shapesBackups) >= 10:
            self.shapesBackups = self.shapesBackups[-9:]
        self.shapesBackups.append(shapesBackup)

    @property
    def isShapeRestorable(self):
        if len(self.shapesBackups) < 2:
            return False
        return True

    def restoreShape(self):
        if not self.isShapeRestorable:
            return
        self.shapesBackups.pop()  # latest
        shapesBackup = self.shapesBackups.pop()
        self.shapes = shapesBackup
        self.storeShapes()
        self.repaint()

    def enterEvent(self, ev):
        self.overrideCursor(self._cursor)

    def leaveEvent(self, ev):
        self.restoreCursor()

    def focusOutEvent(self, ev):
        self.restoreCursor()

    def isVisible(self, shape):
        return self.visible.get(shape, True)

    def drawing(self):
        return self.mode == self.CREATE

    def editing(self):
        return self.mode == self.EDIT

    def setEditing(self, value=True):
        self.mode = self.EDIT if value else self.CREATE
        if not value:  # Create
            self.unHighlight()
            self.deSelectShape()

    def unHighlight(self):
        if self.hShape:
            self.hShape.highlightClear()
        self.hVertex = self.hShape = None

    def selectedVertex(self):
        return self.hVertex is not None

    def mouseMoveEvent(self, ev):
        """Update line with last point and current coordinates."""
        pos = self.transformPos(ev.position())
        self.lastDrawingPos = pos

        self.restoreCursor()

        # Polygon drawing.
        if self.drawing():
            self.overrideCursor(CURSOR_DRAW)
            if self.current:
                color = self.lineColor
                if self.outOfPixmap(pos):
                    # Don't allow the user to draw outside the pixmap.
                    # Project the point to the pixmap's edges.
                    pos = self.intersectionPoint(self.current[-1], pos)
                elif len(self.current) > 2 and \
                        self.closeEnough(pos, self.current[0]):
                    # Attract line to starting point and
                    # colorise to alert the user.
                    pos = self.current[0]
                    color = self.current.line_color
                    self.overrideCursor(CURSOR_POINT)
                    self.current.highlightVertex(0, Shape.NEAR_VERTEX)
                self.line[0] = self.current[-1]
                self.line[1] = pos
                self.line.line_color = color
                self.repaint()
                self.current.highlightClear()
            return

        if self.selectionRectStart is not None and \
                (QtCore.Qt.MouseButton.LeftButton & ev.buttons()):
            self.selectionRect = QtCore.QRectF(self.selectionRectStart, pos).normalized()
            self.update()
            return

        # Polygon copy moving.
        if QtCore.Qt.MouseButton.RightButton & ev.buttons():
            if self.selectedShapeCopy and self.prevPoint:
                self.overrideCursor(CURSOR_MOVE)
                self.boundedMoveShape(self.selectedShapeCopy, pos)
                self.repaint()
            elif self.selectedShape:
                self.selectedShapeCopy = self.selectedShape.copy()
                self.repaint()
            return

        # Polygon/Vertex moving.
        self.movingShape = False
        if QtCore.Qt.MouseButton.LeftButton & ev.buttons():
            if self.draggingSelectedVertices and self.prevPoint and self.selectedVertices:
                self.boundedMoveSelectedVertices(pos)
                self.repaint()
                self.movingShape = True
                return
            if self.selectedVertex():
                self.boundedMoveVertex(pos)
                self.repaint()
                self.movingShape = True
            elif self.selectedShape and self.prevPoint:
                self.overrideCursor(CURSOR_MOVE)
                self.boundedMoveShape(self.selectedShape, pos)
                self.repaint()
                self.movingShape = True
            return

        # Just hovering over the canvas, 2 posibilities:
        # - Highlight shapes
        # - Highlight vertex
        # Update shape/vertex fill and tooltip value accordingly.
        self.setToolTip("Image")
        for shape in reversed([s for s in self.shapes if self.isVisible(s)]):
            # Look for a nearby vertex to highlight. If that fails,
            # check if we happen to be inside a shape.
            if shape.is_generated_by_ai:
                continue
            index = shape.nearestVertex(pos, self.epsilon)
            if index is not None:
                if self.selectedVertex():
                    self.hShape.highlightClear()
                self.hVertex, self.hShape = index, shape
                shape.highlightVertex(index, shape.MOVE_VERTEX)
                self.overrideCursor(CURSOR_POINT)
                self.setToolTip("Click & drag to move point")
                self.setStatusTip(self.toolTip())
                self.update()
                break
            elif shape.containsPoint(pos):
                if self.selectedVertex():
                    self.hShape.highlightClear()
                self.hVertex, self.hShape = None, shape
                self.setToolTip(
                    "Click & drag to move shape '%s'" % shape.label)
                self.setStatusTip(self.toolTip())
                self.overrideCursor(CURSOR_GRAB)
                self.update()
                break
        else:  # Nothing found, clear highlights, reset state.
            if self.hShape:
                self.hShape.highlightClear()
                self.update()
            self.hVertex, self.hShape = None, None

    def mousePressEvent(self, ev):
        pos = self.transformPos(ev.position())

        modifiers = QtWidgets.QApplication.keyboardModifiers()

        if ev.button() == QtCore.Qt.MouseButton.LeftButton and modifiers == QtCore.Qt.KeyboardModifier.NoModifier:
            if self.drawing():
                if self.current:
                    self.current.addPoint(self.line[1])
                    self.line[0] = self.current[-1]
                    if self.current.isClosed():
                        self.finalise()
                elif not self.outOfPixmap(pos):
                    self.current = Shape(multi_color=Shape.multi_color_object)
                    self.current.addPoint(pos)
                    self.line.points = [pos, pos]
                    self.setHiding()
                    self.drawingPolygon.emit(True)
                    self.update()
            else:
                if self.hasSelectedVertexNear(pos) or self.isInsideSelectedVerticesBounds(pos):
                    self.prevPoint = pos
                    self.draggingSelectedVertices = True
                    return
                self.selectShapePoint(pos)
                if self.selectedVertex():
                    self.setSelectedVertices([(self.hShape, self.hVertex)])
                    self.prevPoint = pos
                    self.draggingSelectedVertices = True
                elif self.selectedShape:
                    self.clearSelectedVertices()
                    self.prevPoint = pos
                    self.repaint()
                else:
                    self.selectionRectStart = pos
                    self.selectionRect = QtCore.QRectF(pos, pos)
                    self.clearSelectedVertices()
                    self.update()
        elif ev.button() == QtCore.Qt.MouseButton.LeftButton and modifiers == QtCore.Qt.KeyboardModifier.ControlModifier:
            self.selectShapebyPoint(pos)
            self.update()

        elif ev.button() == QtCore.Qt.MouseButton.RightButton and self.editing():
            self.selectShapePoint(pos)
            self.prevPoint = pos
            self.repaint()

    def mouseReleaseEvent(self, ev):
        if ev.button() == QtCore.Qt.MouseButton.RightButton:
            menu = self.menus[bool(self.selectedShapeCopy)]
            self.restoreCursor()
            if not menu.exec(self.mapToGlobal(ev.position().toPoint()))\
               and self.selectedShapeCopy:
                # Cancel the move by deleting the shadow copy.
                self.selectedShapeCopy = None
                self.repaint()
        elif ev.button() == QtCore.Qt.MouseButton.LeftButton and self.selectedShape:
            self.overrideCursor(CURSOR_GRAB)
        if ev.button() == QtCore.Qt.MouseButton.LeftButton and self.selectionRectStart is not None:
            self.finishVertexSelectionByRect(ev.modifiers())
            self.selectionRectStart = None
            self.selectionRect = None
        if ev.button() == QtCore.Qt.MouseButton.LeftButton:
            self.draggingSelectedVertices = False
        if self.movingShape:
            self.storeShapes()
            self.shapeMoved.emit()

    def endMove(self, copy=False):
        assert self.selectedShape and self.selectedShapeCopy
        shape = self.selectedShapeCopy
        # del shape.fill_color
        # del shape.line_color
        if copy:
            self.shapes.append(shape)
            self.selectedShape.selected = False
            if self.selectedShape in self.selectedShapes:
                self.selectedShapes.remove(self.selectedShape)
            self.selectedShape = shape
            if shape not in self.selectedShapes:
                self.selectedShapes.append(shape)
            self.repaint()
        else:
            shape.label = self.selectedShape.label
            self.deleteSelected()
            self.shapes.append(shape)
        self.storeShapes()
        self.selectedShapeCopy = None

    def hideBackroundShapes(self, value):
        self.hideBackround = value
        if self.selectedShape:
            # Only hide other shapes if there is a current selection.
            # Otherwise the user will not be able to select a shape.
            self.setHiding(True)
            self.repaint()

    def setHiding(self, enable=True):
        self._hideBackround = self.hideBackround if enable else False

    def canCloseShape(self):
        return self.drawing() and self.current and len(self.current) > 2

    def mouseDoubleClickEvent(self, ev):
        # We need at least 4 points here, since the mousePress handler
        # adds an extra one before this handler is called.
        if self.canCloseShape() and len(self.current) > 3:
            self.current.popPoint()
            self.finalise()

    def addOneShape(self, shape):
            self.deSelectShape()
            self.shapes.append(shape)
            self.storeShapes()
            shape.selected = True
            if shape not in self.selectedShapes:
                self.selectedShapes.append(shape)
            if len(self.selectedShapes) > 0:
                self.selectedShape = self.selectedShapes[0]
            return shape

    def selectShape(self, shape):
        self.deSelectShape()
        shape.selected = True
        self.selectedShape = shape
        if shape not in self.selectedShapes:
            self.selectedShapes.append(shape)
        self.setHiding()
        self.selectionChanged.emit(True)
        self.update()

    def selectShapes(self):
        self.deSelectShape()
        for shape in self.shapes:
            if not shape.selected:
                shape.selected = True
        self.selectedShape = shape
        if shape not in self.selectedShapes:
            self.selectedShapes.append(shape)
        self.setHiding()
        self.selectionChanged.emit(True)
        self.update()

    def selectShapePoint(self, point):
        """Select the first shape created which contains this point."""
        self.deSelectShape()
        if self.selectedVertex():  # A vertex is marked for selection.
            index, shape = self.hVertex, self.hShape
            shape.highlightVertex(index, shape.MOVE_VERTEX)
            return
        for shape in reversed(self.shapes):
            if shape.is_generated_by_ai:
                continue
            if self.isVisible(shape) and shape.containsPoint(point):
                shape.selected = True
                self.selectedShape = shape
                if shape not in self.selectedShapes:
                    self.selectedShapes.append(shape)
                self.calculateOffsets(shape, point)
                self.setHiding()
                self.selectionChanged.emit(True)
                return

    def selectShapebyPoint(self, point):
        """In order to support Multi-Selection.Select the shape created which contains this point."""
        for shape in reversed(self.shapes):
            if self.isVisible(shape) and shape.containsPoint(point):
                if shape.selected:
                    shape.selected = False
                    if shape in self.selectedShapes:
                        self.selectedShapes.remove(shape)
                else:
                    shape.selected = True
                    if shape not in self.selectedShapes:
                        self.selectedShapes.append(shape)
                if len(self.selectedShapes) > 0:
                    self.selectedShape = self.selectedShapes[0]
                self.calculateOffsets(shape, point)
                self.setHiding()
                self.selectionChanged.emit(True)
                return

    def calculateOffsets(self, shape, point):
        rect = shape.boundingRect()
        x1 = rect.x() - point.x()
        y1 = rect.y() - point.y()
        x2 = (rect.x() + rect.width()) - point.x()
        y2 = (rect.y() + rect.height()) - point.y()
        self.offsets = QtCore.QPointF(x1, y1), QtCore.QPointF(x2, y2)

    def boundedMoveVertex(self, pos):
        index, shape = self.hVertex, self.hShape
        point = shape[index]
        if self.outOfPixmap(pos):
            pos = self.intersectionPoint(point, pos)
        shape.moveVertexBy(index, pos - point)

    def boundedMoveSelectedVertices(self, pos):
        if self.outOfPixmap(pos):
            pos = self.intersectionPoint(self.prevPoint, pos)
        dp = pos - self.prevPoint
        if not dp:
            return
        for shape, idx in self.selectedVertices:
            if idx >= len(shape.points):
                continue
            next_point = shape[idx] + dp
            if self.outOfPixmap(next_point):
                continue
            shape.moveVertexBy(idx, dp)
        self.prevPoint = pos

    def setSelectedVertices(self, vertices):
        uniq = []
        seen = set()
        for shape, idx in vertices:
            if shape is None or idx is None:
                continue
            if idx < 0 or idx >= len(shape.points):
                continue
            marker = (id(shape), idx)
            if marker not in seen:
                seen.add(marker)
                uniq.append((shape, idx))
        self.selectedVertices = uniq

    def clearShapeSelectionOnly(self):
        for s in self.selectedShapes:
            if s.selected:
                s.selected = False
        self.selectedShapes.clear()
        if self.selectedShape:
            self.selectedShape.selected = False
            self.selectedShape = None
            self.setHiding(False)
            self.selectionChanged.emit(False)

    def clearSelectedVertices(self):
        self.selectedVertices = []

    def hasSelectedVertexNear(self, pos):
        for shape, idx in self.selectedVertices:
            if idx >= len(shape.points):
                continue
            if distance(shape[idx] - pos) <= (self.epsilon / self.scale):
                return True
        return False

    def isInsideSelectedVerticesBounds(self, pos):
        if not self.selectedVertices:
            return False
        points = []
        for shape, idx in self.selectedVertices:
            if idx >= len(shape.points):
                continue
            points.append(shape[idx])
        if not points:
            return False
        min_x = min(p.x() for p in points) - self.epsilon / self.scale
        max_x = max(p.x() for p in points) + self.epsilon / self.scale
        min_y = min(p.y() for p in points) - self.epsilon / self.scale
        max_y = max(p.y() for p in points) + self.epsilon / self.scale
        return min_x <= pos.x() <= max_x and min_y <= pos.y() <= max_y

    def finishVertexSelectionByRect(self, modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
        if self.selectionRect is None:
            return
        rect = self.selectionRect.normalized()
        selected = []
        for shape in self.shapes:
            if shape.is_generated_by_ai:
                continue
            if not self.isVisible(shape):
                continue
            for idx, point in enumerate(shape.points):
                if rect.contains(point):
                    selected.append((shape, idx))
        current_selected = self.selectedVertices[:]
        if modifiers == QtCore.Qt.KeyboardModifier.ShiftModifier:
            next_selected = current_selected + selected
        elif modifiers == QtCore.Qt.KeyboardModifier.ControlModifier:
            remove_set = {(id(s), i) for s, i in selected}
            next_selected = [(s, i) for s, i in current_selected if (id(s), i) not in remove_set]
        else:
            next_selected = selected
        self.clearShapeSelectionOnly()
        self.setSelectedVertices(next_selected)
        self.update()

    def boundedMoveShape(self, shape, pos):
        if self.outOfPixmap(pos):
            return False  # No need to move
        o1 = pos + self.offsets[0]
        if self.outOfPixmap(o1):
            pos -= QtCore.QPointF(min(0, o1.x()), min(0, o1.y()))
        o2 = pos + self.offsets[1]
        if self.outOfPixmap(o2):
            pos += QtCore.QPointF(min(0, self.pixmap.width() - o2.x()),
                                  min(0, self.pixmap.height() - o2.y()))
        # XXX: The next line tracks the new position of the cursor
        # relative to the shape, but also results in making it
        # a bit "shaky" when nearing the border and allows it to
        # go outside of the shape's area for some reason.
        # self.calculateOffsets(self.selectedShape, pos)
        dp = pos - self.prevPoint
        if dp:
            shape.moveBy(dp)
            self.prevPoint = pos
            return True
        return False

    def clearSelectedShapes(self):
        for s in self.selectedShapes:
            if s.selected:
                s.selected = False
        self.selectedShapes.clear()
        if self.selectedShape:
            self.selectedShape.selected = False
            self.selectedShape = None
        self.clearSelectedVertices()

    def deSelectShape(self):
        for s in self.selectedShapes:
            if s.selected:
                s.selected = False
        self.selectedShapes.clear()
        if self.selectedShape:
            self.selectedShape.selected = False
            self.selectedShape = None
            self.setHiding(False)
            self.selectionChanged.emit(False)
            self.update()
        self.clearSelectedVertices()

    def deleteSelected(self):
        if self.selectedShape:
            shape = self.selectedShape
            if shape in self.selectedShapes:
                self.selectedShapes.remove(self.selectedShape)
            self.shapes.remove(self.selectedShape)
            self.storeShapes()
            self.selectedShape = None
            self.clearSelectedVertices()
            self.update()
            return shape

    def copySelectedShape(self):
        if self.selectedShape:
            shape = self.selectedShape.copy()
            self.deSelectShape()
            self.shapes.append(shape)
            self.storeShapes()
            shape.selected = True
            self.selectedShape = shape
            if shape not in self.selectedShapes:
                self.selectedShapes.append(shape)
            self.boundedShiftShape(shape)
            return shape

    def boundedShiftShape(self, shape):
        # Try to move in one direction, and if it fails in another.
        # Give up if both fail.
        point = shape[0]
        offset = QtCore.QPointF(2.0, 2.0)
        self.calculateOffsets(shape, point)
        self.prevPoint = point
        if not self.boundedMoveShape(shape, point - offset):
            self.boundedMoveShape(shape, point + offset)

    def paintEvent(self, event):
        if not self.pixmap:
            return super(Canvas, self).paintEvent(event)

        p = self._painter
        p.begin(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)

        p.scale(self.scale, self.scale)
        p.translate(self.offsetToCenter())

        p.drawPixmap(0, 0, self.pixmap)
        Shape.scale = self.scale
        ai_generate_shapes = []
        human_generate_shapes = []
        for shape in self.shapes:
            if shape.is_generated_by_ai:
                ai_generate_shapes.append(shape)
            else:
                human_generate_shapes.append(shape)
        for i in range(len(self.shapes)):
            if i < len(ai_generate_shapes):
                shape = ai_generate_shapes[i]
            else:
                shape = human_generate_shapes[i-len(ai_generate_shapes)]
            if (shape.selected or not self._hideBackround) and \
                    self.isVisible(shape):
                shape.fill = shape.selected or shape == self.hShape
                shape.paint(p)
                if shape.label:
                    shape.paintText(p)
        if self.current:
            self.current.paint(p)
            self.line.paint(p)
        if self.selectedShapeCopy:
            self.selectedShapeCopy.paint(p)
        if self.selectionRect is not None:
            pen = QtGui.QPen(QtGui.QColor(255, 255, 0))
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
            pen.setWidth(max(1, int(round(1.0 / self.scale))))
            p.setPen(pen)
            p.drawRect(self.selectionRect.normalized())
        if self.selectedVertices:
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 0)))
            p.setBrush(QtGui.QColor(255, 255, 0, 180))
            radius = max(2.0, 5.0 / self.scale)
            for shape, idx in self.selectedVertices:
                if idx >= len(shape.points):
                    continue
                point = shape.points[idx]
                p.drawEllipse(point, radius, radius)

        p.end()

    def transformPos(self, point):
        """Convert from widget-logical coordinates to painter-logical ones."""
        return point / self.scale - self.offsetToCenter()

    def offsetToCenter(self):
        s = self.scale
        area = super(Canvas, self).size()
        w, h = self.pixmap.width() * s, self.pixmap.height() * s
        aw, ah = area.width(), area.height()
        x = (aw - w) / (2 * s) if aw > w else 0
        y = (ah - h) / (2 * s) if ah > h else 0
        return QtCore.QPointF(x, y)

    def outOfPixmap(self, p):
        w, h = self.pixmap.width(), self.pixmap.height()
        return not (0 <= p.x() <= w and 0 <= p.y() <= h)

    def finalise(self):
        assert self.current
        self.current.close()
        self.shapes.append(self.current)
        self.storeShapes()
        self.current = None
        self.setHiding(False)
        self.newShape.emit()
        self.update()

    def closeEnough(self, p1, p2):
        # d = distance(p1 - p2)
        # m = (p1-p2).manhattanLength()
        # print "d %.2f, m %d, %.2f" % (d, m, d - m)
        return distance(p1 - p2) < self.epsilon

    def intersectionPoint(self, p1, p2):
        # Cycle through each image edge in clockwise fashion,
        # and find the one intersecting the current line segment.
        # http://paulbourke.net/geometry/lineline2d/
        size = self.pixmap.size()
        points = [(0, 0),
                  (size.width(), 0),
                  (size.width(), size.height()),
                  (0, size.height())]
        x1, y1 = p1.x(), p1.y()
        x2, y2 = p2.x(), p2.y()
        intersections = list(self.intersectingEdges((x1, y1), (x2, y2), points))
        if not intersections:
            # Fallback for edge cases where the segment does not intersect
            # any border (e.g. degenerate segment, extreme floating error).
            return QtCore.QPointF(
                min(max(0, x2), size.width()),
                min(max(0, y2), size.height()),
            )
        d, i, (x, y) = min(intersections)
        x3, y3 = points[i]
        x4, y4 = points[(i + 1) % 4]
        if (x, y) == (x1, y1):
            # Handle cases where previous point is on one of the edges.
            if x3 == x4:
                return QtCore.QPointF(x3, min(max(0, y2), max(y3, y4)))
            else:  # y3 == y4
                return QtCore.QPointF(min(max(0, x2), max(x3, x4)), y3)
        return QtCore.QPointF(x, y)

    def intersectingEdges(self, point1, point2, points):
        """Find intersecting edges.

        For each edge formed by `points', yield the intersection
        with the line segment `(x1,y1) - (x2,y2)`, if it exists.
        Also return the distance of `(x2,y2)' to the middle of the
        edge along with its index, so that the one closest can be chosen.
        """
        (x1, y1) = point1
        (x2, y2) = point2
        for i in range(4):
            x3, y3 = points[i]
            x4, y4 = points[(i + 1) % 4]
            denom = (y4 - y3) * (x2 - x1) - (x4 - x3) * (y2 - y1)
            nua = (x4 - x3) * (y1 - y3) - (y4 - y3) * (x1 - x3)
            nub = (x2 - x1) * (y1 - y3) - (y2 - y1) * (x1 - x3)
            if denom == 0:
                # This covers two cases:
                #   nua == nub == 0: Coincident
                #   otherwise: Parallel
                continue
            ua, ub = nua / denom, nub / denom
            if 0 <= ua <= 1 and 0 <= ub <= 1:
                x = x1 + ua * (x2 - x1)
                y = y1 + ua * (y2 - y1)
                m = QtCore.QPointF((x3 + x4) / 2, (y3 + y4) / 2)
                d = distance(m - QtCore.QPointF(x2, y2))
                yield d, i, (x, y)

    # These two, along with a call to adjustSize are required for the
    # scroll area.
    def sizeHint(self):
        return self.minimumSizeHint()

    def minimumSizeHint(self):
        if self.pixmap:
            return self.scale * self.pixmap.size()
        return super(Canvas, self).minimumSizeHint()

    def wheelEvent(self, ev):
        mods = ev.modifiers()
        delta = ev.angleDelta()
        if QtCore.Qt.KeyboardModifier.ControlModifier == mods:
            # with Ctrl/Command key — zoom
            self.zoomRequest.emit(delta.y(), ev.position().toPoint())
        else:
            # scroll
            self.scrollRequest.emit(delta.x(), QtCore.Qt.Orientation.Horizontal)
            self.scrollRequest.emit(delta.y(), QtCore.Qt.Orientation.Vertical)
        ev.accept()

    def keyPressEvent(self, ev):
        key = ev.key()
        if key == QtCore.Qt.Key.Key_Escape and self.current:
            self.current = None
            self.drawingPolygon.emit(False)
            self.update()
        elif key == QtCore.Qt.Key.Key_Return and self.canCloseShape():
            self.finalise()
        elif key in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace):
            # Support deleting highlighted/selected vertices directly from canvas.
            if not self.selectedVertices and self.selectedVertex():
                self.setSelectedVertices([(self.hShape, self.hVertex)])
            if self.deleteSelectedVertices():
                self.shapeMoved.emit()
                ev.accept()
                return
            self.deleteShapeRequested.emit()
            ev.accept()
            return
        else:
            super(Canvas, self).keyPressEvent(ev)

    def addPointByShortcut(self):
        if not self.drawing() or not self.current:
            return False
        point = self.line[1] if len(self.line.points) > 1 else self.lastDrawingPos
        if point is None:
            return False
        self.current.addPoint(point)
        self.line[0] = self.current[-1]
        if self.current.isClosed():
            self.finalise()
        self.update()
        return True

    def simplifyShapePoints(self, shape, min_point_distance=2.0, rdp_epsilon=1.5, max_passes=3, epsilon_scale=1.6):
        if shape is None or len(shape.points) < 4:
            return False, 0
        reduced_total = 0
        distance_val = float(min_point_distance)
        epsilon_val = float(rdp_epsilon)
        for _ in range(max(1, int(max_passes))):
            points = np.array([[p.x(), p.y()] for p in shape.points], dtype=np.float32)
            if len(points) < 4:
                break
            filtered = [points[0]]
            min_dist2 = distance_val * distance_val
            for point in points[1:]:
                if np.sum((point - filtered[-1]) ** 2) >= min_dist2:
                    filtered.append(point)
            if len(filtered) < 3:
                break
            contour = np.array(filtered, dtype=np.float32).reshape(-1, 1, 2)
            approx = cv2.approxPolyDP(contour, epsilon_val, True)
            if approx is None or len(approx) < 3:
                break
            new_points = [QtCore.QPointF(float(p[0][0]), float(p[0][1])) for p in approx]
            if len(new_points) >= len(shape.points):
                epsilon_val *= float(epsilon_scale)
                distance_val *= 1.2
                continue
            prev_count = len(shape.points)
            shape.setPoints(new_points)
            reduced_total += (prev_count - len(new_points))
            if len(new_points) <= 3:
                break
            epsilon_val *= 1.08
            distance_val *= 1.05
        return reduced_total > 0, reduced_total

    def simplifySelectedShapes(self, min_point_distance=2.0, rdp_epsilon=1.5, max_passes=3, epsilon_scale=1.6):
        target_shapes = self.selectedShapes[:] if self.selectedShapes else ([self.selectedShape] if self.selectedShape else [])
        changed = False
        reduced_total = 0
        changed_shapes = 0
        for shape in target_shapes:
            if shape is None or shape.is_generated_by_ai:
                continue
            shape_changed, reduced = self.simplifyShapePoints(
                shape,
                min_point_distance=min_point_distance,
                rdp_epsilon=rdp_epsilon,
                max_passes=max_passes,
                epsilon_scale=epsilon_scale,
            )
            if shape_changed:
                changed = True
                changed_shapes += 1
                reduced_total += reduced
        if changed:
            self.storeShapes()
            self.shapeMoved.emit()
            self.update()
        return changed, changed_shapes, reduced_total

    def deleteSelectedVertices(self):
        if not self.selectedVertices:
            return False
        by_shape = {}
        for shape, idx in self.selectedVertices:
            by_shape.setdefault(shape, set()).add(idx)
        changed = False
        for shape, indices in by_shape.items():
            if shape.is_generated_by_ai:
                continue
            changed = shape.removeVertices(indices) or changed
        if changed:
            self.clearSelectedVertices()
            self.storeShapes()
            self.update()
        return changed

    def setLastLabel(self, text):
        assert text
        self.shapes[-1].label = text
        self.shapesBackups.pop()
        self.storeShapes()
        return self.shapes[-1]

    def undoLastLine(self):
        assert self.shapes
        self.current = self.shapes.pop()
        self.current.setOpen()
        self.line.points = [self.current[-1], self.current[0]]
        self.drawingPolygon.emit(True)

    def undoLastPoint(self):
        if not self.current or self.current.isClosed():
            return
        self.current.popPoint()
        if len(self.current) > 0:
            self.line[0] = self.current[-1]
        else:
            self.current = None
            self.drawingPolygon.emit(False)
        self.repaint()

    def loadPixmap(self, pixmap):
        self.pixmap = pixmap
        self.shapes = []
        self.clearSelectedVertices()
        self.repaint()

    def loadShapes(self, shapes):
        self.shapes = list(shapes)
        self.clearSelectedVertices()
        self.storeShapes()
        self.current = None
        self.repaint()

    def getIntersectionOfShapes(self, shapes):
        intersection_shapes = {}
        shapes_copy = shapes.copy()
        for shape in shapes:
            if not shape.is_generated_by_ai:
                continue
            for shape_copy in shapes_copy:
                if shape == shape_copy or shape.label != shape_copy.label or shape_copy.is_generated_by_ai:
                    continue
                sa = geometry.Polygon([(p.x(), p.y()) for p in shape.points])
                sb = geometry.Polygon([(p.x(), p.y()) for p in shape_copy.points])
                intersection = sa.intersection(sb)
                if intersection.area/min(sa.area, sb.area) >= 0.5:
                    if shape.label in intersection_shapes:
                        intersection_shapes[shape.label] += 1
                    else:
                        intersection_shapes[shape.label] = 1
        return intersection_shapes

    def transferShape2Annotation(self):
        count = 0
        intersection_shapes = self.getIntersectionOfShapes(self.shapes)
        if len(intersection_shapes):
            msg = ''
            for item in intersection_shapes.items():
                msg += f"存在{item[1]}个标注'{item[0]}'\n"
            choose = QtWidgets.QMessageBox.warning(None, u"警告", f"{msg}与原始标注重叠大于50%\n是否继续?", QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No, QtWidgets.QMessageBox.StandardButton.No)
            if QtWidgets.QMessageBox.StandardButton.No == choose:
                return count
        for shape in self.shapes:
            if shape.is_generated_by_ai:
                shape.label = shape.label.split(ai.ai_label_suffix)[0]
                count += 1
                shape.is_generated_by_ai = False
        return count

    def setShapeVisible(self, shape, value):
        self.visible[shape] = value
        self.repaint()

    def overrideCursor(self, cursor):
        self.restoreCursor()
        self._cursor = cursor
        QtWidgets.QApplication.setOverrideCursor(cursor)

    def restoreCursor(self):
        QtWidgets.QApplication.restoreOverrideCursor()

    def resetState(self):
        self.restoreCursor()
        self.pixmap = None
        self.shapesBackups = []
        self.clearSelectedVertices()
        self.selectionRect = None
        self.selectionRectStart = None
        self.update()
