import json
import os

from qtpy.QtCore import Qt
from qtpy import QtWidgets


class FileTreeWidget(QtWidgets.QTreeWidget):
    """Two-level tree: case folders as top-level items, image files as children.
    Also supports flat mode (no cases) for single-folder opens."""

    def __init__(self):
        super().__init__()
        self._images = []
        self._case_images = {}
        self.setHeaderHidden(True)
        self.setExpandsOnDoubleClick(True)

    def clear(self):
        super().clear()
        self._images.clear()
        self._case_images.clear()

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

    @staticmethod
    def _getLabelCount(image_path):
        """Count the number of shapes/labels in the corresponding JSON file."""
        json_path = os.path.splitext(image_path)[0] + '.json'
        if not os.path.exists(json_path):
            return 0
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            shapes = data.get('shapes', [])
            return len(shapes)
        except Exception:
            return 0

    @staticmethod
    def _makeDisplayText(image_path):
        """Build display text like '[3] image.jpg'."""
        count = FileTreeWidget._getLabelCount(image_path)
        basename = os.path.basename(image_path)
        return '[{}] {}'.format(count, basename)

    def addCase(self, case_name, case_path, image_paths):
        """Add a case (folder) as a top-level tree item with file children."""
        case_item = QtWidgets.QTreeWidgetItem([case_name])
        case_item.setData(0, Qt.ItemDataRole.UserRole, case_path)
        case_item.setToolTip(0, case_path)
        font = case_item.font(0)
        font.setBold(True)
        case_item.setFont(0, font)
        case_item.setChildIndicatorPolicy(
            QtWidgets.QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        self._case_images[case_path] = image_paths
        self.addTopLevelItem(case_item)

    def loadCaseChildren(self, case_item):
        """Lazily populate children for a case item if not already loaded."""
        if case_item.childCount() > 0:
            return
        case_path = case_item.data(0, Qt.ItemDataRole.UserRole)
        if case_path is None:
            return
        all_paths = self._case_images.get(case_path, [])
        for fpath in all_paths:
            display = self._makeDisplayText(fpath)
            child = QtWidgets.QTreeWidgetItem([display])
            child.setData(0, Qt.ItemDataRole.UserRole, fpath)
            child.setToolTip(0, fpath)
            case_item.addChild(child)

    def addFlatFile(self, filename, filepath):
        """Add a file as a top-level item (flat mode, no cases)."""
        display = self._makeDisplayText(filepath)
        item = QtWidgets.QTreeWidgetItem([display])
        item.setData(0, Qt.ItemDataRole.UserRole, filepath)
        item.setToolTip(0, filepath)
        self.addTopLevelItem(item)

    def updateItemLabelCount(self, image_path):
        """Update the label count display for a specific image item."""
        items = self.findItems(
            os.path.basename(image_path),
            Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive, 0)
        for item in items:
            if item.data(0, Qt.ItemDataRole.UserRole) == image_path:
                item.setText(0, self._makeDisplayText(image_path))
                break
