"""Image fingerprint used to retrieve reviewed near-duplicate layouts."""

import io


def difference_hash(image_bytes: bytes) -> str:
    from PIL import Image

    with Image.open(io.BytesIO(image_bytes)) as source:
        if source.width * source.height > 30_000_000:
            raise ValueError("Image exceeds inspection limit")
        image = source.convert("L").resize((9, 8))
    pixels = (
        list(image.get_flattened_data())
        if hasattr(image, "get_flattened_data")
        else list(image.getdata())
    )
    bits = [pixels[y * 9 + x] > pixels[y * 9 + x + 1] for y in range(8) for x in range(8)]
    value = 0
    for bit in bits:
        value = (value << 1) | bit
    return f"{value:016x}"


MAX_DISTANCE = 5
