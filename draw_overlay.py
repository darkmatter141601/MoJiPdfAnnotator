"""透明手绘层：单页手绘批注层（依附于单页页面 Widget）。

- 坐标归一化到 0~1，与缩放无关
- 每页独立缓存与持久化
"""
from PyQt6.QtCore import Qt, pyqtSignal, QPointF
from PyQt6.QtGui import QPainter, QPen, QColor, QPainterPath
from PyQt6.QtWidgets import QWidget

PEN_COLORS = ["#e53935", "#1e88e5", "#43a047", "#fdd835", "#000000"]


class Stroke:
    """一条笔画：颜色 + 点集（归一化坐标）。"""
    __slots__ = ("color", "points")

    def __init__(self, color: str, points: list):
        self.color = color
        self.points = points  # [[x,y], ...] 0~1

    def to_dict(self):
        return {"color": self.color, "points": self.points}

    @classmethod
    def from_dict(cls, d):
        return cls(d["color"], d["points"])


class DrawOverlay(QWidget):
    annotationSaved = pyqtSignal(int)   # 保存后通知（页码）

    PEN_WIDTH = 2.5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.enabled = False
        self.color = PEN_COLORS[0]
        self.store = None              # AnnotationStore
        self._page_idx = 0
        self._page_size = (0, 0)       # (w, h)

        self._strokes: list[Stroke] = []
        self._active_stroke: Stroke | None = None

        # 双缓冲缓存
        self._cached_pixmap = None
        self._cached_key = None   # (w, h, stroke_count)

    # ---------- 对外接口 ----------
    def set_store_key(self, key: str):
        from annotations_store import AnnotationStore
        self.store = AnnotationStore()
        self.store.set_key(key)
        self._strokes = []
        self.invalidate_cache()

    def sync_to_page(self, page_idx: int):
        self._page_idx = page_idx
        if self.store:
            data = self.store.load(page_idx)
            if data:
                self._strokes = [Stroke.from_dict(s) for s in data.get("strokes", [])]
            else:
                self._strokes = []
        self.invalidate_cache()
        self.update()

    def set_enabled(self, on: bool):
        self.enabled = on
        if not on and self._active_stroke is not None:
            self._finish_stroke()
        self.update()
        self.setCursor(
            Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor
        )

    def set_color(self, color: str):
        self.color = color

    def set_zoom_callback(self, cb):
        """设置 Ctrl+滚轮 缩放的回调：cb(delta_steps)"""
        self._zoom_cb = cb

    def set_page_size(self, w: int, h: int):
        if (w, h) != self._page_size:
            self._page_size = (w, h)
            self.invalidate_cache()
            self.update()

    def has_annotation(self, page_idx: int) -> bool:
        if self.store:
            return self.store.exists(page_idx)
        return False

    def clear_current_page(self):
        self._strokes = []
        self.invalidate_cache()
        if self.store:
            self.store.clear(self._page_idx)
        self.annotationSaved.emit(self._page_idx)
        self.update()

    def undo_last_stroke(self):
        if not self._strokes:
            return
        self._strokes.pop()
        self.invalidate_cache()
        if self._strokes:
            if self.store:
                self.store.save(self._page_idx, {"strokes": [s.to_dict() for s in self._strokes]})
        else:
            if self.store:
                self.store.clear(self._page_idx)
        self.annotationSaved.emit(self._page_idx)
        self.update()

    def save_all(self):
        if self._strokes and self.store:
            self.store.save(self._page_idx, {"strokes": [s.to_dict() for s in self._strokes]})

    def bake_to_pdf_page(self, page):
        if not self._strokes:
            return
        rect = page.rect
        w, h = rect.width, rect.height
        for stroke in self._strokes:
            pts = stroke.points
            if len(pts) < 2:
                continue
            float_pairs = [(pt[0] * w, pt[1] * h) for pt in pts]
            annot = page.add_ink_annot([float_pairs])
            c = stroke.color
            r = int(c[1:3], 16) / 255.0
            g = int(c[3:5], 16) / 255.0
            b = int(c[5:7], 16) / 255.0
            annot.set_colors(stroke=(r, g, b))
            annot.set_border(width=2.5)
            annot.update()

    # ---------- 绘制 ----------
    def paintEvent(self, _event):
        p = QPainter(self)
        w, h = self._page_size
        if w == 0 or h == 0:
            p.end()
            return

        key = (w, h, len(self._strokes))
        cached_pm = self._cached_pixmap
        if cached_pm is not None and self._cached_key == key:
            p.drawPixmap(0, 0, cached_pm)
        else:
            from PyQt6.QtGui import QPixmap as QPixMap
            new_pm = QPixMap(w, h)
            new_pm.fill(Qt.GlobalColor.transparent)

            cp = QPainter(new_pm)
            cp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            for stroke in self._strokes:
                self._draw_stroke(cp, stroke, w, h)
            cp.end()

            self._cached_pixmap = new_pm
            self._cached_key = key
            p.drawPixmap(0, 0, new_pm)

        if self._active_stroke is not None:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            self._draw_stroke(p, self._active_stroke, w, h)

        p.end()

    def invalidate_cache(self):
        self._cached_pixmap = None
        self._cached_key = None

    def _draw_stroke(self, p: QPainter, stroke: Stroke, w: int, h: int):
        pts = stroke.points
        if len(pts) < 2:
            return
        path = QPainterPath(QPointF(pts[0][0] * w, pts[0][1] * h))
        for x, y in pts[1:]:
            path.lineTo(x * w, y * h)
        pen = QPen(QColor(stroke.color), self.PEN_WIDTH,
                   Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                   Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(path)

    # ---------- 鼠标交互 ----------
    def mousePressEvent(self, event):
        if not self.enabled or event.button() != Qt.MouseButton.LeftButton:
            return
        self._start_stroke(event.position())

    def mouseMoveEvent(self, event):
        if not self.enabled or self._active_stroke is None:
            return
        self._extend_stroke(event.position())

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._active_stroke is not None:
            self._finish_stroke()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            steps = event.angleDelta().y() // 120
            if getattr(self, "_zoom_cb", None) and steps != 0:
                self._zoom_cb(steps)
            event.accept()
            return
        event.ignore()

    def _to_norm(self, pos: QPointF):
        w, h = self._page_size
        if w == 0 or h == 0:
            return 0.0, 0.0
        return max(0.0, min(1.0, pos.x() / w)), max(0.0, min(1.0, pos.y() / h))

    def _start_stroke(self, pos: QPointF):
        x, y = self._to_norm(pos)
        self._active_stroke = Stroke(self.color, [[x, y]])
        self.update()

    def _extend_stroke(self, pos: QPointF):
        x, y = self._to_norm(pos)
        self._active_stroke.points.append([x, y])
        self.update()

    def _finish_stroke(self):
        stroke = self._active_stroke
        self._active_stroke = None
        if stroke is None or len(stroke.points) < 2:
            return
        self._strokes.append(stroke)
        self.invalidate_cache()
        if self.store:
            self.store.save(
                self._page_idx,
                {"strokes": [s.to_dict() for s in self._strokes]},
            )
            self.annotationSaved.emit(self._page_idx)
        self.update()
