"""Private image validation, EXIF stripping, and storage helpers."""

from __future__ import annotations

import hashlib
import shutil
import uuid
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from ..core.errors import AppError

ALLOWED_EXTENSIONS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
ALLOWED_CONTENT_TYPES = set(ALLOWED_EXTENSIONS.values())
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_PIXELS = 50_000_000
MAX_READ_CHUNK = 1024 * 1024

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


@dataclass(frozen=True)
class ReencodedImage:
    data: bytes
    content_type: str
    width: int
    height: int
    byte_size: int
    sha256: str


async def read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an upload in chunks and fail with 413 once it exceeds max_bytes."""

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(MAX_READ_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                413,
                "upload_too_large",
                f"File too large. Maximum upload size is {max_bytes // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def validate_upload_metadata(filename: str | None, content_type: str | None) -> str:
    """Validate the file extension and declared MIME type, returning the extension."""

    if not filename or not filename.strip():
        raise AppError(415, "unsupported_file_type", "A file name with an image extension is required.")
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise AppError(
            415,
            "unsupported_file_type",
            "Unsupported file extension. Upload a JPEG, PNG, or WebP image.",
        )
    declared_type = (content_type or "").split(";", 1)[0].strip().lower()
    if declared_type not in ALLOWED_CONTENT_TYPES:
        raise AppError(
            415,
            "unsupported_file_type",
            "Unsupported content type. Upload a JPEG, PNG, or WebP image.",
        )
    return extension


def reencode_image(data: bytes) -> ReencodedImage:
    """Decode with Pillow and re-encode to a clean JPEG with no EXIF/GPS metadata."""

    if not data:
        raise AppError(400, "invalid_image", "Uploaded file is empty.")

    try:
        with Image.open(BytesIO(data)) as probe:
            image_format = (probe.format or "").upper()
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError(400, "invalid_image", "Uploaded file is not a valid image.") from exc

    if image_format not in ALLOWED_FORMATS:
        raise AppError(
            415,
            "unsupported_file_type",
            "Unsupported image format. Upload a JPEG, PNG, or WebP image.",
        )

    try:
        with Image.open(BytesIO(data)) as image:
            image.load()
            image = ImageOps.exif_transpose(image)
            if image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            ):
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.getchannel("A"))
                rgb = background
            else:
                rgb = image.convert("RGB")
            width, height = rgb.size
            if width < 1 or height < 1:
                raise AppError(400, "invalid_image", "Uploaded image has invalid dimensions.")
            output = BytesIO()
            # Saving without an exif= argument drops all EXIF/GPS metadata.
            rgb.save(output, format="JPEG", quality=90, optimize=True)
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError(400, "invalid_image", "Uploaded file is not a valid image.") from exc

    encoded = output.getvalue()
    return ReencodedImage(
        data=encoded,
        content_type="image/jpeg",
        width=width,
        height=height,
        byte_size=len(encoded),
        sha256=hashlib.sha256(encoded).hexdigest(),
    )


def validate_and_prepare_image(filename: str | None, content_type: str | None, data: bytes) -> ReencodedImage:
    """Validate metadata and bytes, then return the metadata-free JPEG."""

    validate_upload_metadata(filename, content_type)
    return reencode_image(data)


def store_reencoded_image(
    upload_root: Path, user_id: uuid.UUID, image: ReencodedImage
) -> tuple[str, Path]:
    """Persist a prepared JPEG under a random object key; return (relative_path, absolute_path)."""

    relative = Path(str(user_id)) / f"{uuid.uuid4()}.jpg"
    root = Path(upload_root).resolve()
    target = (root / relative).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise AppError(400, "invalid_upload_path", "Invalid storage path.") from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(image.data)
    return relative.as_posix(), target


def resolve_stored_path(upload_root: Path, stored_path: str) -> Path:
    root = Path(upload_root).resolve()
    candidate = (root / stored_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise AppError(404, "image_not_found", "Image not found.") from exc
    return candidate


def delete_stored_file(upload_root: Path, stored_path: str) -> None:
    try:
        path = resolve_stored_path(upload_root, stored_path)
    except AppError:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return


def delete_user_upload_dir(upload_root: Path, user_id: uuid.UUID | str) -> None:
    """Remove every stored upload belonging to a user."""

    root = Path(upload_root).resolve()
    target = (root / str(user_id)).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return
    if target.is_dir():
        shutil.rmtree(target, ignore_errors=True)
