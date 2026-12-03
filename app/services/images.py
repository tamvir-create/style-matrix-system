"""Style image storage. Uploaded images are verified, resized and re-saved with Pillow."""
from __future__ import annotations

import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 40_000_000
MAX_SIDE = 1200
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}


class ImageError(Exception):
    pass


class ImageStore:
    def __init__(self, folder, max_mb=5):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.max_bytes = int(max_mb) * 1024 * 1024

    def save(self, data: bytes) -> str:
        if not data:
            raise ImageError("The file is empty.")
        if len(data) > self.max_bytes:
            raise ImageError(f"Image is larger than {self.max_bytes // (1024 * 1024)} MB.")
        try:
            probe = Image.open(io.BytesIO(data))
            probe.verify()
            img = Image.open(io.BytesIO(data))
            if img.format not in ALLOWED_FORMATS:
                raise ImageError("Use a JPG, PNG, WEBP or GIF image.")
            img = ImageOps.exif_transpose(img)
            img.load()
        except ImageError:
            raise
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise ImageError("This file is not a valid image.") from None

        img.thumbnail((MAX_SIDE, MAX_SIDE))
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        name = uuid.uuid4().hex[:16]
        if has_alpha:
            filename = f"{name}.png"
            img.convert("RGBA").save(self.folder / filename, format="PNG", optimize=True)
        else:
            filename = f"{name}.jpg"
            img.convert("RGB").save(self.folder / filename, format="JPEG", quality=88, optimize=True)
        return filename

    def path_for(self, filename):
        # Only plain file names are allowed (no folders), to prevent path tricks.
        if not filename or Path(filename).name != filename:
            return None
        return self.folder / filename

    def delete(self, filename):
        path = self.path_for(filename)
        if path and path.is_file():
            try:
                path.unlink()
            except OSError:
                pass

    def copy_in(self, source: Path, filename: str):
        """Copy a bundled sample image into the upload folder."""
        target = self.path_for(filename)
        if target and Path(source).is_file():
            target.write_bytes(Path(source).read_bytes())
            return True
        return False
