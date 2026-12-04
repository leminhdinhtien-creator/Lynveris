"""Exercise report submission and receipt lookup on a connected Android emulator."""

import argparse
import os
import re
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--serial", default="emulator-5554")
parser.add_argument("--package", default="vn.lynveris.lynveris")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
adb_path = Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk/platform-tools/adb.exe"


def adb(*arguments):
    return subprocess.check_output([adb_path, "-s", args.serial, *arguments], timeout=40)


def nodes():
    raw = adb("exec-out", "uiautomator", "dump", "/dev/tty")
    xml = re.search(rb"<\?xml.*?</hierarchy>", raw, re.S)
    return list(ET.fromstring(xml.group()).iter("node")) if xml else []


def label(node):
    return (node.get("text") or "") + " " + (node.get("content-desc") or "")


def find(phrase, *, scroll=False, seconds=30, exact=False):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        for node in nodes():
            found = label(node).strip() == phrase if exact else phrase in label(node)
            if found:
                return node
        if scroll:
            adb("shell", "input", "swipe", "350", "940", "350", "480", "380")
        time.sleep(0.3)
    raise RuntimeError(f"Missing control: {phrase}")


def tap(node):
    left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))


def main():
    args.output.mkdir(exist_ok=True, parents=True)
    nonce = uuid.uuid4().hex[:12]
    marker = "Lynveris-Android-QA-" + nonce
    # A distinct benign URL makes every test receipt traceable.
    adb("shell", "am", "force-stop", args.package)
    adb(
        "shell",
        "am",
        "start",
        "-n",
        args.package + "/vn.lynveris.lynveris.MainActivity",
        "-a",
        "android.intent.action.SEND",
        "-t",
        "text/plain",
        "--es",
        "android.intent.extra.TEXT",
        "https://www.iana.org/?qa=" + nonce,
    )
    time.sleep(2)
    for item in nodes():
        if "Bắt đầu kiểm tra" in label(item):
            tap(item)
            break
    tap(find("Kiểm tra đường link"))
    find("Phiếu kiểm tra", seconds=45)
    tap(find("Gửi phản ánh", scroll=True))
    find("Gửi phản ánh riêng tư")
    field = next(n for n in nodes() if n.get("class") == "android.widget.EditText")
    tap(field)
    adb("shell", "input", "text", marker)
    adb("shell", "input", "keyevent", "4")
    tap(find("Gửi duyệt"))
    find("Đang chờ duyệt", scroll=True)
    receipt = re.search(r"[0-9a-f-]{36}", label(find("Sao chép mã phiếu", scroll=True))).group()
    tap(find("Tra cứu phiếu phản ánh"))
    find(receipt)
    tap(find("Tra cứu", exact=True))
    find("Đang chờ duyệt")
    (args.output / "android-report-receipt.png").write_bytes(adb("exec-out", "screencap", "-p"))
    (args.output / "report-check.txt").write_text(marker + "\n" + receipt + "\n", encoding="utf-8")
    print("Android submission and receipt lookup completed.")


if __name__ == "__main__":
    main()
