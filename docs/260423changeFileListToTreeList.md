# 变更记录 260423

## 1. 文件列表改为树形视图支持案例(Case)两级结构

**需求**: 数据集为两级结构，第一级为案例文件夹，第二级为该案例下的图片文件。需要支持展开/折叠，选择案例时等同于打开该文件夹。

**方案**: 用 `FileTreeWidget(QTreeWidget)` 替换原有的 `ImageQListWidget(QListWidget)`。打开目录时自动检测子目录，有子目录则进入案例模式（文件夹为一级节点，图片为二级节点，懒加载），无子目录则保持原有平铺模式。点击案例节点切换当前图片列表，行为等同于打开新文件夹。

## 2. 树形视图不显示 JSON 文件

**需求**: 树形列表中只显示图片文件，不显示 JSON 标注文件。

**原因**: `scanAllImages` 中有 `or file.lower().endswith('.json')` 显式包含了 JSON 文件。

**方案**: 移除该条件，`scanAllImages` 仅按图片扩展名过滤。同时清理 `fileTreeItemClicked` 和 `_loadCaseImages` 中残留的 JSON 处理分支。

## 3. 图片文件前显示标注数量

**需求**: 每个图片文件名前显示对应 JSON 标注文件中的标注数量，格式为 `[N] image.jpg`，只读显示。

**方案**: `FileTreeWidget` 新增 `_getLabelCount` 读取对应 JSON 的 shapes 数量，`_makeDisplayText` 生成显示文本。保存标注后通过 `updateItemLabelCount` 刷新对应项的计数。`loadFile` 中 `findItems` 改用 `MatchContains` 匹配以适配 `[N]` 前缀。

## 4. 切换下一张图片时应用崩溃

**原因**: `openNextImg` / `openPrevImg` 中 `self.imageList.index(self.filename)` 在切换案例后 `self.filename` 不在当前列表中，抛出 `ValueError`。

**方案**: 用 `try/except ValueError` 包裹 `index` 调用，找不到时安全返回或从头开始。
