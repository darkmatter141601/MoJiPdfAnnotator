"""墨迹PDF批注 - 入口与主窗口。

技术栈：Python + PyQt6 + PyMuPDF(fitz)
功能：基础阅读 / 目录导航 / 缩放 / 每页独立自由手绘与永久保存
"""
import sys
import os
from pathlib import Path

from PyQt6.QtCore import Qt, QSize, QTimer
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QFileDialog, QLabel, QSlider,
    QSpinBox, QToolBar, QTreeWidget, QTreeWidgetItem,
    QSplitter, QMessageBox, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QStyle, QDialog
)

from pdf_view import PdfView
from draw_overlay import DrawOverlay, PEN_COLORS


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("墨迹PDF批注")
        self.resize(1200, 800)
        self.doc = None
        self.file_path: Path | None = None

        self._build_ui()
        self._build_toolbar()
        self._build_menu()

    # ---------------- UI ----------------
    def _build_ui(self):
        # 左侧：目录树
        self.toc_tree = QTreeWidget()
        self.toc_tree.setHeaderHidden(True)
        self.toc_tree.setMinimumWidth(180)
        self.toc_tree.itemClicked.connect(self._on_toc_clicked)
        self.toc_title = QLabel("目录")
        left_widget = QWidget()
        lv = QVBoxLayout(left_widget)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.toc_title)
        lv.addWidget(self.toc_tree)

        # 右侧容器：PdfView(含滚动) + 叠加其上的 DrawOverlay
        self.right_container = QWidget()
        rv = QVBoxLayout(self.right_container)
        rv.setContentsMargins(0, 0, 0, 0)

        self.pdf_view = PdfView()
        rv.addWidget(self.pdf_view)

        # 手绘层作为 PdfPageWidget 的子部件，随页面自动缩放和滚动
        self.draw_layer = DrawOverlay(self.pdf_view.page_widget)
        self.draw_layer.hide()

        self.pdf_view.pageChanged.connect(self._on_page_changed)
        self.pdf_view.zoomChanged.connect(self._on_zoom_changed)
        self.pdf_view.rendered.connect(self._sync_overlay)
        # 手绘层：Ctrl+滚轮缩放回调
        self.draw_layer.set_zoom_callback(
            lambda steps: self.pdf_view.change_zoom(0.1 * steps))

        # 初始化一个标记，用于跟踪是否已保存到 PDF
        self._saved_to_pdf_pages = set()

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_widget)
        splitter.addWidget(self.right_container)
        splitter.setSizes([240, 960])
        self.setCentralWidget(splitter)

        # 状态栏
        self.page_label = QLabel("未打开文件")
        self.annot_badge = QLabel("")
        status = self.statusBar()
        status.addPermanentWidget(self.annot_badge)
        status.addWidget(self.page_label)

        # 涂鸦保存后刷新徽章
        self.draw_layer.annotationSaved.connect(self._refresh_annot_badge)

    def _build_toolbar(self):
        tb = QToolBar("工具栏")
        tb.setIconSize(QSize(20, 20))
        self.addToolBar(tb)
        style = self.style()

        def icon(name: str):
            return style.standardIcon(getattr(QStyle.StandardPixmap, name))

        act_open = QAction(icon("SP_DialogOpenButton"), "打开", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self.open_file)
        tb.addAction(act_open)
        tb.addSeparator()

        act_prev = QAction(icon("SP_ArrowLeft"), "上一页", self)
        act_prev.setShortcut(QKeySequence(Qt.Key.Key_Left))
        act_prev.triggered.connect(lambda: self.pdf_view.go_to_page(self.pdf_view.current_page - 1))
        tb.addAction(act_prev)

        act_next = QAction(icon("SP_ArrowRight"), "下一页", self)
        act_next.setShortcut(QKeySequence(Qt.Key.Key_Right))
        act_next.triggered.connect(lambda: self.pdf_view.go_to_page(self.pdf_view.current_page + 1))
        tb.addAction(act_next)

        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.valueChanged.connect(self.pdf_view.go_to_page)
        tb.addWidget(self.page_spin)
        tb.addSeparator()

        minus_btn = QPushButton("-")
        minus_btn.setFixedSize(28, 28)
        minus_btn.setToolTip("缩小页面")
        minus_btn.clicked.connect(lambda: self.pdf_view.change_zoom(-0.1))
        tb.addWidget(minus_btn)

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(30, 300)
        self.zoom_slider.setValue(100)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider)
        self.zoom_slider.setFixedWidth(120)
        tb.addWidget(self.zoom_slider)
        self.zoom_label = QLabel("100%")
        tb.addWidget(self.zoom_label)

        plus_btn = QPushButton("+")
        plus_btn.setFixedSize(28, 28)
        plus_btn.setToolTip("放大页面")
        plus_btn.clicked.connect(lambda: self.pdf_view.change_zoom(0.1))
        tb.addWidget(plus_btn)

        act_fit = QAction("适应宽度", self)
        act_fit.triggered.connect(self.pdf_view.fit_width)
        tb.addAction(act_fit)
        tb.addSeparator()

        # 手绘开关 + 颜色选择
        self.draw_btn = QPushButton("✏️ 手绘")
        self.draw_btn.setCheckable(True)
        self.draw_btn.setToolTip("开启后鼠标可直接在页面上涂鸦；每页独立保存")
        self.draw_btn.toggled.connect(self._toggle_draw_mode)
        tb.addWidget(self.draw_btn)

        for i, c in enumerate(PEN_COLORS):
            btn = QPushButton()
            btn.setFixedSize(24, 24)
            btn.setStyleSheet(
                f"background-color:{c}; border:2px solid #ccc; border-radius:4px;"
            )
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, cc=c: self.draw_layer.set_color(cc))
            tb.addWidget(btn)

        self.draw_clear_btn = QPushButton("清除本页")
        self.draw_clear_btn.clicked.connect(self._clear_current_page)
        tb.addWidget(self.draw_clear_btn)

        # 撤销上一步涂鸦
        undo_btn = QPushButton("↶ 撤销")
        undo_btn.setShortcut(QKeySequence(Qt.KeyboardModifier.ControlModifier | Qt.Key.Key_Z))
        undo_btn.clicked.connect(self._undo_current_page_stroke)
        tb.addWidget(undo_btn)

        # 实时保存更改到 PDF 底层（类似 WPS 保存按钮）
        save_to_pdf_btn = QPushButton("💾 保存")
        save_to_pdf_btn.setToolTip("将所有更改实时保存到 PDF 文件（Ctrl+S）")
        save_to_pdf_btn.setShortcut(QKeySequence.StandardKey.Save)
        save_to_pdf_btn.clicked.connect(self._save_annotations_to_pdf)
        tb.addWidget(save_to_pdf_btn)

    def _build_menu(self):
        menubar = self.menuBar()
        m_file = menubar.addMenu("文件(&F)")
        m_file.addAction("打开...(&O)\tCtrl+O", self.open_file)
        m_file.addSeparator()
        m_file.addAction("退出(&Q)", self.close)

    # ---------------- 事件处理 ----------------
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开 PDF", str(Path.home()), "PDF 文件 (*.pdf)"
        )
        if path:
            self.load_pdf(Path(path))

    def load_pdf(self, path: Path):
        try:
            from pymupdf import Document
            self.doc = Document(str(path))
        except Exception as e:
            QMessageBox.critical(self, "错误", f"无法打开 PDF：{e}")
            return

        # 关键修复：渲染必须在主线程同步完成，不能放在后台或异步
        self.file_path = path
        self.setWindowTitle(f"{path.name} - 墨迹PDF批注")
        self.pdf_view.set_document(self.doc)
        self.draw_layer.set_store_key(str(path.resolve()))
        self._load_toc()
        self.page_spin.setMaximum(self.doc.page_count)
        self.page_label.setText(f"第 1 / {self.doc.page_count} 页")
        self.draw_layer.sync_to_page(0)

        # 重置已保存页面记录（新打开的文件）
        self._saved_to_pdf_pages.clear()

        # 立即触发一次重绘（确保页面内容显示出来）
        self.pdf_view.render_page()
        self._sync_overlay()

    def _load_toc(self):
        self.toc_tree.clear()
        if not self.doc:
            return
        toc = self.doc.get_toc(simple=True)
        if not toc:
            self.toc_title.setText("目录（无大纲）")
            return
        self.toc_title.setText("目录")
        for level, title, page in toc:
            indent = "　" * (level - 1)
            item = QTreeWidgetItem([f"{indent}{title}"])
            item.setData(0, Qt.ItemDataRole.UserRole, page - 1)
            self.toc_tree.addTopLevelItem(item)
        self.toc_tree.expandAll()

    def _on_toc_clicked(self, item: QTreeWidgetItem, _int):
        page = item.data(0, Qt.ItemDataRole.UserRole)
        if page is not None:
            self.pdf_view.go_to_page(page)

    def _on_page_changed(self, page: int):
        total = self.doc.page_count if self.doc else 1
        self.page_spin.blockSignals(True)
        self.page_spin.setValue(page + 1)
        self.page_spin.blockSignals(False)
        self.page_label.setText(f"第 {page + 1} / {total} 页")
        self.draw_layer.sync_to_page(page)

    def _clear_current_page(self):
        self.draw_layer.clear_current_page()

    def _undo_current_page_stroke(self):
        self.draw_layer.undo_last_stroke()

    def _on_zoom_changed(self, zoom: float):
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(int(zoom * 100))
        self.zoom_slider.blockSignals(False)
        self.zoom_label.setText(f"{int(zoom * 100)}%")

    def _on_zoom_slider(self, value: int):
        self.pdf_view.set_zoom(value / 100.0)

    def _toggle_draw_mode(self, on: bool):
        self.draw_layer.set_enabled(on)
        self.draw_btn.setToolTip("关闭手绘模式" if on else "开启手绘模式")

    def _refresh_annot_badge(self, page: int):
        if self.draw_layer.has_annotation(page):
            self.annot_badge.setText(f"🖊 第 {page + 1} 页有涂鸦")
        else:
            self.annot_badge.setText("")

    def _sync_overlay(self):
        """将手绘层大小对齐到当前 PDF 页面 Widget 的尺寸。"""
        vw = self.pdf_view
        if vw.doc is None:
            return
        pm = vw.page_widget
        w, h = pm.width(), pm.height()
        if w <= 0 or h <= 0:
            self.draw_layer.hide()
            return
        self.draw_layer.show()
        self.draw_layer.setGeometry(0, 0, w, h)
        self.draw_layer.set_page_size(w, h)

    def closeEvent(self, event):
        # 检查是否有未保存到 PDF 的涂鸦（排除已保存过的页面）
        has_unsaved = False
        if self.doc and self.file_path:
            for page_idx in range(self.doc.page_count):
                if page_idx not in self._saved_to_pdf_pages:
                    store = self.draw_layer.store
                    if store and store.exists(page_idx):
                        data = store.load(page_idx)
                        strokes = data.get("strokes", []) if data else []
                        if strokes:
                            has_unsaved = True
                            break

        if has_unsaved:
            # 使用自定义对话框，确保点击右上角 X 时不关闭软件
            from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton

            class ConfirmDialog(QDialog):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.setWindowTitle("确认退出")
                    self.setModal(True)
                    self.result = None

                    layout = QVBoxLayout()
                    label = QLabel("是否保存更改？")
                    layout.addWidget(label)

                    btn_box = QHBoxLayout()
                    yes_btn = QPushButton("是")
                    no_btn = QPushButton("否")

                    def on_yes():
                        self.result = "yes"
                        self.accept()

                    def on_no():
                        self.result = "no"
                        self.accept()

                    yes_btn.clicked.connect(on_yes)
                    no_btn.clicked.connect(on_no)

                    btn_box.addWidget(yes_btn)
                    btn_box.addWidget(no_btn)
                    layout.addLayout(btn_box)

                    self.setLayout(layout)
                    self.resize(300, 150)

                def closeEvent(self, event):
                    self.result = "cancel"
                    event.ignore()
                    self.reject()

            dialog = ConfirmDialog(self)
            dialog.exec()
            ret = dialog.result

            if ret == "yes":
                try:
                    if not os.access(str(self.file_path), os.W_OK):
                        raise PermissionError(f"文件只读或无权限：{self.file_path}")

                    for page_idx in range(self.doc.page_count):
                        if page_idx not in self._saved_to_pdf_pages:
                            store = self.draw_layer.store
                            if store and store.exists(page_idx):
                                data = store.load(page_idx)
                                strokes = data.get("strokes", []) if data else []
                                if strokes:
                                    fitz_page = self.doc.load_page(page_idx)
                                    from draw_overlay import Stroke
                                    temp_strokes = [Stroke.from_dict(s) for s in strokes]
                                    rect = fitz_page.rect
                                    w, h = rect.width, rect.height
                                    for stroke in temp_strokes:
                                        pts = stroke.points
                                        if len(pts) < 2:
                                            continue
                                        float_pairs = [(pt[0] * w, pt[1] * h) for pt in pts]
                                        annot = fitz_page.add_ink_annot([float_pairs])
                                        c = stroke.color
                                        r = int(c[1:3], 16) / 255.0
                                        g = int(c[3:5], 16) / 255.0
                                        b = int(c[5:7], 16) / 255.0
                                        annot.set_colors(stroke=(r, g, b))
                                        annot.set_border(width=2.5)
                                        annot.update()
                                    self._saved_to_pdf_pages.add(page_idx)
                    self.doc.saveIncr()
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"保存失败：{e}")
                    event.ignore()
                    return
            elif ret == "no":
                # 选择否：清空本地缓存，不写入 PDF
                if self.draw_layer.store:
                    self.draw_layer.store.clear_all()
            else:
                event.ignore()
                return

        # 仅当用户没有明确选择“否”时，才将内存中的剩余涂鸦同步到本地磁盘
        if not (has_unsaved and ret == "no"):
            self.draw_layer.save_all()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_PageUp):
            self.pdf_view.go_to_page(self.pdf_view.current_page - 1)
        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_PageDown):
            self.pdf_view.go_to_page(self.pdf_view.current_page + 1)
        elif event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Z:
            self._undo_current_page_stroke()
        else:
            super().keyPressEvent(event)

    def _save_annotations_to_pdf(self):
        """将所有未保存的更改（如涂鸦）实时、静默地写入 PDF 底层。"""
        if not self.doc or self.file_path is None:
            QMessageBox.information(self, "提示", "请先打开一个 PDF 文件")
            return

        try:
            # 检查文件是否可读可写
            if not os.access(str(self.file_path), os.W_OK):
                raise PermissionError(f"文件只读或无权限：{self.file_path}")

            saved_any = False
            for page_idx in range(self.doc.page_count):
                if page_idx not in self._saved_to_pdf_pages:
                    store = self.draw_layer.store
                    if store and store.exists(page_idx):
                        data = store.load(page_idx)
                        strokes = data.get("strokes", []) if data else []
                        if strokes:
                            fitz_page = self.doc.load_page(page_idx)
                            from draw_overlay import Stroke
                            temp_strokes = [Stroke.from_dict(s) for s in strokes]
                            rect = fitz_page.rect
                            w, h = rect.width, rect.height
                            for stroke in temp_strokes:
                                pts = stroke.points
                                if len(pts) < 2:
                                    continue
                                float_pairs = [(pt[0] * w, pt[1] * h) for pt in pts]
                                annot = fitz_page.add_ink_annot([float_pairs])
                                c = stroke.color
                                r = int(c[1:3], 16) / 255.0
                                g = int(c[3:5], 16) / 255.0
                                b = int(c[5:7], 16) / 255.0
                                annot.set_colors(stroke=(r, g, b))
                                annot.set_border(width=2.5)
                                annot.update()
                            self._saved_to_pdf_pages.add(page_idx)
                            saved_any = True

            if saved_any:
                self.doc.saveIncr()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存到 PDF 失败：{e}\n\n提示：请确保 PDF 文件不在其他程序中打开，且所在文件夹有写入权限。")


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        pdf_path = Path(sys.argv[1])
        QTimer.singleShot(100, lambda: win.load_pdf(pdf_path))
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        err_file = Path.home() / ".pdf_reader_error.log"
        with open(err_file, "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        raise
