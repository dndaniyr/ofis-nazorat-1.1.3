"""Neyron modellarni asl manbasidan yuklab, SHA-256 bilan tekshiradi. / Downloads the models and verifies them."""
import hashlib
import sys
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/{}/resolve/{}/{}"
MODELS = {
    "objects_s.onnx": (HF.format("onnx-community/dfine_s_obj365-ONNX", "a61e4cdfe4f9d3188a305d91e37dbf38688ffbb8", "onnx/model.onnx"),
                       "372feaa33ac6ba67d7df8589628f6abc395b3c6981c4edc70dfcfe2949751120"),
    "objects_m.onnx": (HF.format("onnx-community/dfine_m_obj365-ONNX", "f78e69849ffb6dfacbc648b61a11b3af83a06204", "onnx/model.onnx"),
                       "2fb7d73e2df5be2b1032381d191d6d26d1bca44b23d3eb79af1cbd9e3b19356c"),
    "yunet.onnx": (HF.format("opencv/face_detection_yunet", "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310",
                             "face_detection_yunet_2023mar.onnx"),
                   "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "sface.onnx": (HF.format("opencv/face_recognition_sface", "3d7082438a6e4551e840c9b2bb60b71e8da4b524",
                             "face_recognition_sface_2021dec.onnx"),
                   "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
    "holat.onnx": (HF.format("Xenova/clip-vit-base-patch32", "6b7c523703ae26e39be4b03774966f8571c7f523",
                             "onnx/vision_model_quantized.onnx"),
                   "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299"),
}
DIR = Path(__file__).resolve().parent.parent / "assets" / "models"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    for name, (url, want) in MODELS.items():
        out = DIR / name
        if out.exists() and sha(out) == want:
            print(name, "OK")
            continue
        print(name, "<-", url, flush=True)
        part = out.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:
            while b := r.read(1 << 20):
                f.write(b)
        if sha(part) != want:
            part.unlink()
            sys.exit(f"{name}: SHA-256 mos kelmadi / mismatch")
        part.replace(out)


if __name__ == "__main__":
    main()
