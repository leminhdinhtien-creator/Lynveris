"""Evaluate cross-host screenshot retrieval on the publisher's fixed ZIP, without opening websites."""

import argparse
import collections
import hashlib
import json
import struct
import zlib
from pathlib import Path

import httpx
from lynveris.visual import MAX_DISTANCE, difference_hash

SOURCE = "https://zenodo.org/api/records/21379702/files/Phishing%20dataset.zip/content"
ARCHIVE_BYTES = 1775761857


def read_range(client, start, end):
    if not 0 <= start <= end < ARCHIVE_BYTES or end - start > 32_000_000:
        raise ValueError("Unexpected archive range")
    with client.stream(
        "GET",
        SOURCE,
        params={"range": f"{start}-{end}"},
        headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"},
    ) as response:
        if (
            response.status_code != 206
            or response.headers.get("Content-Range") != f"bytes {start}-{end}/{ARCHIVE_BYTES}"
        ):
            raise ValueError(f"Archive range unavailable ({response.status_code})")
        data = response.read()
    if len(data) != end - start + 1:
        raise ValueError("Incomplete archive range")
    return data


def groups(client):
    end = read_range(client, ARCHIVE_BYTES - 22, ARCHIVE_BYTES - 1)
    signature, _, _, _, _, size, offset, comment = struct.unpack("<4s4H2LH", end)
    if signature != b"PK\x05\x06" or comment:
        raise ValueError("Unexpected ZIP footer")
    data = read_range(client, offset, offset + size - 1)
    by_group = collections.defaultdict(list)
    pos = 0
    while pos < len(data):
        header = struct.unpack_from("<4s6H3I5H2I", data, pos)
        if header[0] != b"PK\x01\x02":
            raise ValueError("Unexpected central directory")
        name = data[pos + 46 : pos + 46 + header[10]].decode("utf-8")
        pos += 46 + sum(header[10:13])
        parts = name.split("/")
        if name.endswith(".png") and len(parts) == 5:
            by_group["/".join(parts[2:4])].append((header[-1], header[8], header[7], name))
    return by_group


def sample(client, entries, count=6):
    # Six evenly spaced blocks in archive order, chosen independently of image contents.
    entries = sorted(entries)
    result = []
    for i in range(6):
        start = (2 * i + 1) * (len(entries) - count) // 12
        block = entries[start : start + count]
        first = block[0][0]
        tail = block[-1]
        raw = read_range(client, first, tail[0] + tail[1] + 30 + len(tail[3].encode()) + 4096)
        for offset, size, crc, name in block:
            at = offset - first
            header = struct.unpack_from("<4s5H3I2H", raw, at)
            if header[0] != b"PK\x03\x04" or header[3] not in (0, 8):
                raise ValueError("Unexpected member")
            begin = at + 30 + header[-2] + header[-1]
            packed = raw[begin : begin + size]
            image = zlib.decompress(packed, -15) if header[3] == 8 else packed
            if zlib.crc32(image) != crc:
                raise ValueError("Invalid image checksum")
            filename = Path(name).stem
            sample_id, _, address = filename.partition("_")
            result.append(
                {
                    "id": sample_id,
                    "host": address.partition("_")[0].lower(),
                    "sha256": hashlib.sha256(image).hexdigest(),
                    "hash": difference_hash(image),
                }
            )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with httpx.Client(timeout=35, follow_redirects=True) as client:
        index = groups(client)
        reference = sample(client, index["train/phishing"])
        test = {
            label: sample(client, index["test/" + label]) for label in ["phishing", "legitimate"]
        }
    seen = {item["sha256"] for item in reference}
    observations = []
    excluded = 0
    for label, items in test.items():
        for item in items:
            if item["sha256"] in seen:
                excluded += 1
                continue
            seen.add(item["sha256"])
            candidates = [r for r in reference if r["host"] != item["host"]]
            distance = min(
                (int(r["hash"], 16) ^ int(item["hash"], 16)).bit_count() for r in candidates
            )
            observations.append(
                {
                    "id": item["id"],
                    "label": label,
                    "sha256": item["sha256"],
                    "cross_host_distance": distance,
                    "matched": distance <= MAX_DISTANCE,
                }
            )
    summary = {
        label: {
            "tested": sum(r["label"] == label for r in observations),
            "matched": sum(r["label"] == label and r["matched"] for r in observations),
        }
        for label in test
    }
    result = {
        "source": "https://doi.org/10.5281/zenodo.21379702",
        "metric": "dHash near-duplicate retrieval",
        "reference_count": len(reference),
        "threshold_bits": MAX_DISTANCE,
        "duplicate_images_excluded": excluded,
        "reference_sha256": [r["sha256"] for r in reference],
        "summary": summary,
        "observations": observations,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
