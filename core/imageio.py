"""cv2.imread/imwrite Windowsda lotin bo'lmagan yo'llarni ocholmaydi, shuning uchun o'zimizniki."""
import cv2
import numpy as np


def imread(path):
    try:
        data = np.fromfile(str(path), np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    except (OSError, cv2.error):
        return None


def imwrite(path, img, quality=92) -> bool:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if ok:
        with open(path, "wb") as f:
            f.write(buf.tobytes())
    return bool(ok)
