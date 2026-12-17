"""PDF 渲染视图：单页矢量重绘（快速翻页与缩放，稳定不卡顿）。

使用 QScrollArea 包裹一个只读页面 widget；切换页码或缩放时
重新用 PyMuPDF 渲染 pixmap，保证任意倍率下文字边缘锐利。
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap, QPainter, QImage
from PyQt6.QtWidgets import QWidget, QScrollArea


class PdfPageWidget(QWidget):
    """承载单页 PDF 图像。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = QPixmap()
        self.setMinimumSize(100, 100)

    def set_pixmap(self, pm: QPixmap):
        self._pixmap = pm
        self.setFixedSize(pm.size())
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        if not self._pixmap.isNull():
            p.drawPixmap(0, 0, self._pixmap)
        p.end()


def _render_to_pixmap(page, zoom: float) -> QPixmap:
    """按指定倍率把 fitz Page 渲染成 QPixmap（矢量重绘，不糊）。"""
    import pymupdf as mupdf
    max_side_limit = 4096
    actual_zoom = zoom
    max_page_side = max(page.rect.width, page.rect.height)
    if max_page_side * zoom > max_side_limit:
        actual_zoom = max_side_limit / max_page_side

    mat = page.get_pixmap(matrix=mupdf.Matrix(actual_zoom, actual_zoom), alpha=False)
    qimg = QImage(mat.samples, mat.width, mat.height, mat.stride,
                  QImage.Format.Format_RGB888).copy()
    del mat

    pm = QPixmap.fromImage(qimg)
    if actual_zoom < zoom - 1e-6:
        target_w = int(pm.width() * (zoom / actual_zoom))
        target_h = int(pm.height() * (zoom / actual_zoom))
        pm = pm.scaled(target_w, target_h,
                       Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    return pm


class PdfView(QScrollArea):
    pageChanged = pyqtSignal(int)      # 0-based 页码
    zoomChanged = pyqtSignal(float)
    rendered = pyqtSignal()            # 每次重新渲染后发出

    MIN_ZOOM, MAX_ZOOM = 0.3, 3.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.page_widget = PdfPageWidget()
        self.setWidget(self.page_widget)

        self.doc = None
        self.current_page = 0
        self.zoom = 1.0

    # ---------- 对外接口 ----------
    def set_document(self, doc):
        self.doc = doc
        self.current_page = 0
        self.zoom = 1.0
        self.render_page()

    def go_to_page(self, page: int):
        if self.doc is None:
            return
        page = max(0, min(page, self.doc.page_count - 1))
        if page == self.current_page:
            return
        self.current_page = page
        self.render_page()
        self.pageChanged.emit(page)

    def set_zoom(self, zoom: float):
        zoom = max(self.MIN_ZOOM, min(zoom, self.MAX_ZOOM))
        if abs(zoom - self.zoom) < 1e-6:
            return
        self.zoom = zoom
        self.zoomChanged.emit(zoom)
        self.render_page()

    def change_zoom(self, delta: float):
        self.set_zoom(self.zoom + delta)

    def fit_width(self):
        """按当前可视宽度自适应缩放。"""
        if self.doc is None:
            return
        page = self.doc.load_page(self.current_page)
        view_w = self.viewport().width()
        if view_w <= 0 or page.rect.width <= 0:
            return
        self.set_zoom(view_w / page.rect.width)

    # ---------- 内部 ----------
    def render_page(self):
        if self.doc is None:
            return
        page = self.doc.load_page(self.current_page)
        self.page_widget.set_pixmap(_render_to_pixmap(page, self.zoom))
        self.rendered.emit()
