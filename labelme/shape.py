from qtpy import QtGui
from qtpy import QtCore
from labelme.lib import distance
from labelme import logger
from labelme import polylabel
from labelme import ai_inference as ai
# TODO(unknown):
# - [opt] Store paths instead of creating new ones at each paint.

DEFAULT_LINE_COLOR = QtGui.QColor(0, 255, 0, 128)
DEFAULT_FILL_COLOR = QtGui.QColor(255, 0, 0, 128)
DEFAULT_SELECT_LINE_COLOR = QtGui.QColor(255, 255, 255)
DEFAULT_SELECT_FILL_COLOR = QtGui.QColor(0, 128, 255, 155)
DEFAULT_VERTEX_FILL_COLOR = QtGui.QColor(0, 255, 0, 255)
DEFAULT_HVERTEX_FILL_COLOR = QtGui.QColor(255, 0, 0)


class Shape(object):

    P_SQUARE, P_ROUND = 0, 1
    MOVE_VERTEX, NEAR_VERTEX = 0, 1

    # The following class variables influence the drawing of all shape objects.
    line_color = DEFAULT_LINE_COLOR
    fill_color = DEFAULT_FILL_COLOR
    select_line_color = DEFAULT_SELECT_LINE_COLOR
    select_fill_color = DEFAULT_SELECT_FILL_COLOR
    vertex_fill_color = DEFAULT_VERTEX_FILL_COLOR
    hvertex_fill_color = DEFAULT_HVERTEX_FILL_COLOR
    point_type = P_ROUND
    point_size = 8
    scale = 1.0
    label_text_on_polygon = True
    shape_multi_color = True

    show_hide_labels = [
            [ai.ai_label_suffix],
            [ai.human_label_tag],
            [''],
        ]
    show_hide_global_state = {
        str(show_hide_labels[0]): True,
        str(show_hide_labels[1]): True,
        str(show_hide_labels[2]): True,
    }
    show_all_polygon = True
    show_wide_line = False
    show_vertexes = True
    multi_color_object = None

    def __init__(self, label=None, line_color=None, multi_color=None):
        self.label = label
        self.points = []
        self.fill = False
        self.selected = False
        self.multicolor = None
        self.is_generated_by_ai = False
        self._rect = None

        self._highlightIndex = None
        self._highlightMode = self.NEAR_VERTEX
        self._highlightSettings = {
            self.NEAR_VERTEX: (4, self.P_ROUND),
            self.MOVE_VERTEX: (1.5, self.P_SQUARE),
        }

        self._closed = False
        self.vertex_fill_color = Shape.vertex_fill_color
        if line_color is not None:
            # Override the class line_color attribute
            # with an object attribute. Currently this
            # is used for drawing the pending line a different color.
            self.line_color = line_color
        if multi_color:
            self.multicolor = multi_color
            Shape.multi_color_object = multi_color

    @property
    def rect(self):
        return self._rect

    def close(self):
        if len(self.points) <= 2:
            logger.warn('Polygon should be created with points >2')
        self._closed = True
        self._rect = ai.shape2rect(self)

    def addPoint(self, point):
        if self.points and point == self.points[0] and len(self.points) >= 3:
            self.close()
        elif point not in self.points:
            self.points.append(point)

    def popPoint(self):
        if self.points:
            return self.points.pop()
        return None

    def isClosed(self):
        return self._closed

    def setOpen(self):
        self._closed = False

    def paint(self, painter):
        if self.points:
            color = self.select_line_color \
                if self.selected else self.line_color
            if Shape.shape_multi_color and self.label and self.multicolor:
                color = self.multicolor.get_color(self.label)
            pen = QtGui.QPen(color)
            if self.is_generated_by_ai:
                pen.setStyle(QtCore.Qt.CustomDashLine)
                pen.setDashPattern([1, 2])
                pen.setWidth(max(1, int(round(1.5 / self.scale))))
            else:
                pen.setStyle(QtCore.Qt.SolidLine)
                pen.setWidth(max(1, int(round(1.0 / self.scale))))

            # Try using integer sizes for smoother drawing(?)

            painter.setPen(pen)
            line_path = QtGui.QPainterPath()
            vrtx_path = QtGui.QPainterPath()

            line_path.moveTo(self.points[0])
            # Uncommenting the following line will draw 2 paths
            # for the 1st vertex, and make it non-filled, which
            # may be desirable.
            # self.drawVertex(vrtx_path, 0)

            for i, p in enumerate(self.points):
                line_path.lineTo(p)
                if Shape.show_vertexes:
                    self.drawVertex(vrtx_path, i)
            if self.isClosed():
                line_path.lineTo(self.points[0])

            if not self.is_generated_by_ai:
                painter.drawPath(vrtx_path)
                painter.fillPath(vrtx_path, self.vertex_fill_color)
            if Shape.show_wide_line:
                newcolor = QtGui.QColor(color.red(), color.green(), color.blue(), 64)
                pen.setColor(newcolor)
                pen.setWidth(14)
                painter.setPen(pen)
                painter.drawPath(line_path)
            else:
                painter.drawPath(line_path)
            
            if self.fill:
                color = self.select_fill_color \
                    if self.selected else self.fill_color
                painter.fillPath(line_path, color)
            if self.is_generated_by_ai:
                #color = self.line_color
                #color.setAlpha(128)
                #painter.fillPath(line_path, color)
                pass

    def getPolygonRepresetativePoint(self):
        polygon_points = []

        for point in self.points:
            polygon_points.append([int(point.x()), int(point.y())])
        try:
            p = polylabel.polylabel(polygon_points, precision=1.0)
        except Exception as e:
            print(e)
            return [-1, -1]
        else:
            return p

    def getAbbreviationInLabel(self):
        colon_index = 0
        try:
            colon_index = self.label.find(':')
        except Exception as e:
            print(e)

        if colon_index > 0:
            return self.label[colon_index + 1:]
        else:
            return self.label

    def paintText(self, painter):
        if Shape.label_text_on_polygon and self.points:
            if not self.isClosed():
                return
            re_ponit = self.getPolygonRepresetativePoint()
            if(-1 == re_ponit[0] and -1 == re_ponit[1]):
                return
            color = self.select_line_color \
                if self.selected else self.line_color

            pen = QtGui.QPen(color)
            pen.setWidth(max(1, int(round(2.0 / self.scale))))
            painter.setPen(pen)

            font = QtGui.QFont('Decorative')
            font.setPixelSize(round(14 / self.scale))
            painter.setFont(font)

            text = self.getAbbreviationInLabel()
            if self.is_generated_by_ai:
                text = text + ai.ai_label_suffix if ai.ai_label_suffix not in text else text
            center_x = re_ponit[0] - painter.fontMetrics().horizontalAdvance(text) / 2
            center_y = re_ponit[1] + painter.fontMetrics().height() / 2

            painter.drawText(int(center_x), int(center_y), text)

    def drawVertex(self, path, i):
        d = self.point_size / self.scale
        shape = self.point_type
        point = self.points[i]
        if i == self._highlightIndex:
            size, shape = self._highlightSettings[self._highlightMode]
            d *= size
        if self._highlightIndex is not None:
            self.vertex_fill_color = self.hvertex_fill_color
        if Shape.shape_multi_color and self.label and self.multicolor:
            self.vertex_fill_color = self.multicolor.get_color(self.label)
        else:
            self.vertex_fill_color = Shape.vertex_fill_color
        if shape == self.P_SQUARE:
            path.addRect(point.x() - d / 2, point.y() - d / 2, d, d)
        elif shape == self.P_ROUND:
            path.addEllipse(point, d / 2.0, d / 2.0)
        else:
            assert False, "unsupported vertex shape"

    def nearestVertex(self, point, epsilon):
        min_distance = float('inf')
        min_i = None
        for i, p in enumerate(self.points):
            dist = distance(p - point)
            if dist <= (epsilon/self.scale) and dist < min_distance:
                min_distance = dist
                min_i = i
        return min_i

    def containsPoint(self, point):
        return self.makePath().contains(point)

    def makePath(self):
        path = QtGui.QPainterPath(self.points[0])
        for p in self.points[1:]:
            path.lineTo(p)
        return path

    def boundingRect(self):
        return self.makePath().boundingRect()

    def moveBy(self, offset):
        self.points = [p + offset for p in self.points]
        if self.isClosed():
            self._rect = ai.shape2rect(self)

    def moveVertexBy(self, i, offset):
        self.points[i] = self.points[i] + offset
        if self.isClosed():
            self._rect = ai.shape2rect(self)

    def setPoints(self, points):
        self.points = list(points)
        if self.isClosed():
            self._rect = ai.shape2rect(self)

    def removeVertices(self, indices):
        if not indices:
            return False
        remain_points = [p for idx, p in enumerate(self.points) if idx not in set(indices)]
        if self.isClosed() and len(remain_points) < 3:
            return False
        self.points = remain_points
        if self.isClosed():
            self._rect = ai.shape2rect(self)
        return True

    def highlightVertex(self, i, action):
        self._highlightIndex = i
        self._highlightMode = action

    def highlightClear(self):
        self._highlightIndex = None

    def copy(self):
        shape = Shape(self.label)
        shape.points = [p for p in self.points]
        shape.fill = self.fill
        shape.selected = self.selected
        shape._closed = self._closed
        shape.is_generated_by_ai = self.is_generated_by_ai
        shape.multicolor = self.multicolor
        shape._rect = self._rect
        if self.line_color != Shape.line_color:
            shape.line_color = self.line_color
        if self.fill_color != Shape.fill_color:
            shape.fill_color = self.fill_color
        return shape

    def __len__(self):
        return len(self.points)

    def __getitem__(self, key):
        return self.points[key]

    def __setitem__(self, key, value):
        self.points[key] = value
