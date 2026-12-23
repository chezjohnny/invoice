"""The company logo printed on the invoices: checked and normalized on upload."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

# What a logo file may weigh as sent; nginx lets 10 MB through.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
# Printed at most 50 mm wide: 800 px is about 400 dpi there.
MAX_SIDE_PX = 800
# Read from the file's header before decoding: a small file can unpack into a
# huge image.
_MAX_PIXELS = 25_000_000
# The only parsers that ever read an upload, the header included.
_FORMATS = ("PNG", "JPEG", "WEBP")


class LogoError(ValueError):
    pass


def normalize_logo(data: bytes) -> bytes:
    """A PNG, JPEG or WebP image as a PNG of at most MAX_SIDE_PX a side, its
    transparency kept, its metadata dropped: one format for the PDF, light in the
    database."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise LogoError("The logo is larger than 2 MB")
    try:
        with Image.open(io.BytesIO(data), formats=_FORMATS) as image:
            if image.width * image.height > _MAX_PIXELS:
                raise LogoError("The logo has too many pixels")
            # A phone photo stores its rotation apart: apply it.
            logo = ImageOps.exif_transpose(image)
            has_alpha = logo.mode in ("RGBA", "LA", "PA") or "transparency" in logo.info
            logo = logo.convert("RGBA" if has_alpha else "RGB")
            logo.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
            out = io.BytesIO()
            logo.save(out, format="PNG", optimize=True)
            return out.getvalue()
    except UnidentifiedImageError as exc:
        raise LogoError("The logo must be a PNG, JPEG or WebP image") from exc
    except (OSError, Image.DecompressionBombError) as exc:
        raise LogoError("The logo is not a readable image") from exc
