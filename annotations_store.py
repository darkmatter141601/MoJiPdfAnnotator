"""涂鸦持久化：每个 PDF 文件一个目录，每页一个 JSON。

目录结构：~/.pdf_reader_annot/<sha1(文件绝对路径)>/page_<n>.json
JSON 内容：{"color": "#RRGGBB", "strokes": [[[x,y],...], ...]}
坐标为页面归一化坐标（0~1），与缩放无关，保证不同倍率下位置一致。
"""
import hashlib
import json
from pathlib import Path


class AnnotationStore:
    BASE_DIR = Path.home() / ".pdf_reader_annot"

    def __init__(self):
        self.dir: Path | None = None

    def set_key(self, file_path_str: str):
        """根据文件路径确定存储目录。"""
        digest = hashlib.sha1(file_path_str.encode("utf-8")).hexdigest()[:16]
        self.dir = self.BASE_DIR / digest
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, page: int) -> Path:
        return self.dir / f"page_{page}.json"

    def load(self, page: int) -> dict | None:
        p = self._path_for(page)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None

    def save(self, page: int, data: dict):
        if self.dir is None:
            return
        self._path_for(page).write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )

    def clear(self, page: int):
        p = self._path_for(page)
        if p.exists():
            p.unlink()

    def clear_all(self):
        """清空该文件所有的本地缓存涂鸦文件。"""
        if self.dir and self.dir.exists():
            for p in self.dir.glob("page_*.json"):
                p.unlink()

    def exists(self, page: int) -> bool:
        return self.dir is not None and self._path_for(page).exists()
