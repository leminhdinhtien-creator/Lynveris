"""Run inside the Compose API container. No network or external API key required."""

import base64
import io
import json

from lynveris.config import Settings
from lynveris.model_v2 import UrlModelV2
from lynveris.sandbox import _sync_playwright_capture
from PIL import Image


def valid_image(uri, *, portrait):
    if not uri or not uri.startswith("data:image/jpeg;base64,"):
        return False
    with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1], validate=True))) as img:
        img.load()
        low, high = img.convert("L").getextrema()
        return img.format == "JPEG" and (img.height > img.width) == portrait and low < high


def main():
    model = UrlModelV2(Settings().model_v2_directory)
    prediction = model.predict("https://www.hutech.edu.vn/")
    score = prediction.get("score")
    # Only the internal renderer sees the fixture. The public API still accepts HTTP(S) only.
    capture = _sync_playwright_capture("data:text/html,<h1>Lynveris</h1>")
    print(
        json.dumps(
            {
                "scored": prediction["status"] == "ready" and score is not None and 0 <= score <= 1,
                "mobile": valid_image(capture["screenshot_b64"], portrait=True),
                "desktop": valid_image(capture["desktop_screenshot_b64"], portrait=False),
            }
        )
    )


if __name__ == "__main__":
    main()
