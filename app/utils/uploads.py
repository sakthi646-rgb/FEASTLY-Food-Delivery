import os
import uuid
from PIL import Image
from flask import current_app
from werkzeug.utils import secure_filename


ALLOWED_MIME_PREFIXES = ("image/png", "image/jpeg", "image/webp")


def allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    return ext in allowed


def save_uploaded_image(file_storage, subfolder: str = "general", max_size: tuple[int, int] = (1200, 1200)) -> str | None:
    """Validate, sanitize, optimize as WebP, and save an uploaded image."""
    if not file_storage or not file_storage.filename:
        return None
    filename = secure_filename(file_storage.filename)
    if not allowed_file(filename):
        raise ValueError("Unsupported image format. Please upload PNG, JPG, JPEG, or WebP.")

    if file_storage.mimetype and file_storage.mimetype not in ALLOWED_MIME_PREFIXES:
        raise ValueError("Invalid image MIME type.")

    upload_root = current_app.config["UPLOAD_FOLDER"]
    target_dir = os.path.join(upload_root, subfolder)
    os.makedirs(target_dir, exist_ok=True)

    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.verify()
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGBA")
            else:
                img = img.convert("RGB")
            img.thumbnail(max_size, Image.Resampling.LANCZOS)
            out_name = f"{uuid.uuid4().hex}.webp"
            out_path = os.path.join(target_dir, out_name)
            img.save(out_path, format="WEBP", quality=85, method=6)
    except Exception as exc:
        raise ValueError("The uploaded file is not a valid image.") from exc

    return f"/static/uploads/{subfolder}/{out_name}"
