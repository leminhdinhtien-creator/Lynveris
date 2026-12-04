"""Verify a benign rich-text share and collect images from the signed local app."""

import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/deep-android"
PACKAGE = "vn.lynveris.lynveris.local"


def adb(*args):
    executable = Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk/platform-tools/adb.exe"
    return subprocess.check_output([executable, "-s", "emulator-5554", *args], timeout=40)


def locate(text, scroll=False, tries=14):
    for _ in range(tries):
        raw = adb("exec-out", "uiautomator", "dump", "/dev/tty")
        match = re.search(rb"<\?xml.*?</hierarchy>", raw, re.S)
        if match:
            for node in ElementTree.fromstring(match.group()).iter("node"):
                label = (node.get("text") or "") + " " + (node.get("content-desc") or "")
                if text in label:
                    return node
            if scroll:
                adb("shell", "input", "swipe", "350", "940", "350", "560", "360")
        time.sleep(0.3)
    raise RuntimeError(f"Missing {text}")


def tap(node):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))


def shot(name):
    (OUT / name).write_bytes(adb("exec-out", "screencap", "-p"))


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    activity = PACKAGE + "/vn.lynveris.lynveris.MainActivity"
    html = '<a href="https://www.iana.org/">https://www.hutech.edu.vn/</a>'
    adb("shell", "am", "force-stop", PACKAGE)
    adb(
        "shell",
        shlex.join(
            [
                "am",
                "start",
                "-n",
                activity,
                "-a",
                "android.intent.action.SEND",
                "-t",
                "text/html",
                "--es",
                "android.intent.extra.HTML_TEXT",
                html,
            ]
        ),
    )
    time.sleep(1)
    try:
        tap(locate("Bắt đầu kiểm tra", tries=2))
    except RuntimeError:
        pass
    locate("Chữ hiển thị khác đích liên kết", scroll=True)
    locate("www.hutech.edu.vn dẫn đến www.iana.org", scroll=True)
    shot("android-anchor-130.png")
    tap(locate("Kiểm tra đường link"))
    locate("Phiếu kiểm tra")
    locate("Phishing Army", scroll=True)
    shot("android-sources-130.png")
    tap(locate("Phân tích sâu và xem ảnh", scroll=True))
    tap(locate("Bắt đầu lần theo"))
    time.sleep(12)
    locate("Cloudflare DNS", scroll=True)
    shot("android-destination-130.png")
    tap(locate("Phóng to ảnh trang đích", scroll=True))
    locate("Đóng ảnh")
    shot("android-preview-130.png")
    print("Verified HTML share, destination assessment, DNS evidence and full-screen screenshot.")


if __name__ == "__main__":
    main()
