"""Shared test data."""

from io import BytesIO

from PIL import Image


def png() -> bytes:
    image: BytesIO = BytesIO()
    Image.new("RGB", (3, 2), color="green").save(image, format="PNG")
    return image.getvalue()
