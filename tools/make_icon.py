"""assets/icon.ico 생성 (빌드 시 사용). 크기마다 따로 그려서 작은 아이콘(작업 표시줄)도 또렷하게."""
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from icon import make_pixmap  # noqa: E402

SIZES = (256, 128, 64, 48, 32, 24, 20, 16)

app = QGuiApplication(sys.argv)
out = ROOT / "assets" / "icon.ico"
out.parent.mkdir(parents=True, exist_ok=True)


def _png(size: int) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    make_pixmap(size).toImage().save(buf, "PNG")
    return bytes(buf.data())


try:
    from PIL import Image

    imgs = [Image.open(io.BytesIO(_png(s))).convert("RGBA") for s in SIZES]
    imgs[0].save(out, format="ICO", sizes=[(s, s) for s in SIZES], append_images=imgs[1:])
    print(f"wrote {out} ({len(SIZES)} sizes)")
except Exception as e:  # noqa: BLE001 - Pillow 없으면 Qt 로 한 장짜리
    print(f"Pillow ICO 실패 ({e}) → Qt 로 저장")
    if not make_pixmap(256).toImage().save(str(out), "ICO"):
        make_pixmap(256).toImage().save(str(out.with_suffix(".png")), "PNG")
        print("ICO 저장 실패, PNG로 저장함")
    else:
        print(f"wrote {out}")
