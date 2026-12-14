"""Throw odd and random input at the link, message and lookup routes: no answer may be a 5xx.

    python -X utf8 scripts/url_fuzz.py --base http://127.0.0.1:8010 [--n 400] [--seed 7]

Run it against a test server with its own community database (it calls the routes that log
scans). It never submits reports or feedback.
"""

import argparse
import random
import sys
import time

import httpx

PIECES = [
    "https://",
    "http://",
    "hxxps://",
    "HTTPS://",
    "//",
    "ftp://",
    "javascript:",
    "data:",
    "vietcombank",
    "vcb",
    "shopee",
    "xn--",
    "xn--80ak6aa92e",
    "a" * 64,
    "-",
    "_",
    ".",
    "..",
    "。",
    "．",
    "​",
    "‮",
    "­",
    "﻿",
    "@",
    "@@",
    "\\",
    "%2e",
    "%00",
    "%",
    "%%",
    "%zz",
    "%E1%BA%A1",
    ":",
    ":0",
    ":65535",
    ":99999",
    ":-1",
    "[",
    "]",
    "[::1]",
    "[::ffff:127.0.0.1]",
    "0x7f",
    "2130706433",
    "127.1",
    "0177.0.0.1",
    "999.999.999.999",
    ".com",
    ".vn",
    ".com.vn",
    ".top",
    ".gov.vn",
    ".xyz",
    ".",
    "/",
    "?",
    "#",
    "&",
    "=",
    "/../",
    "/%2e%2e/",
    "?url=https://evil.top",
    "#@evil.top",
    " ",
    "\t",
    "\n",
    "\r\n",
    "😀",
    "việt",
    "ạ",
    "аррӏе",
    "ｓｈｏｐｅｅ",
    "ß",
    "ﬁ",
    "İ",
    "ǅ",
    "\x00",
    "\x7f",
    "<script>",
    "'",
    '"',
    "`",
    "(",
    ")",
    "{",
    "}",
    "|",
    "^",
    "~",
    "*",
    "!",
    "$",
    "+",
    ",",
    ";",
]
FIXED = [
    "https://" + "a." * 120 + "com",
    "https://" + "a" * 64 + ".com",
    "https://" + "a" * 63 + ".com",
    "https://example.com/" + "%" * 3000,
    "https://example.com/?" + "a=1&" * 900,
    "https://" + "@" * 9 + "example.com",
    "https://xn--zz.com",
    "https://ab--cd.com",
    "https://-a.com",
    "https://a-.com",
    "https://a_b.com",
    "https://*.com",
    "https://.com",
    "https://com",
    "https://vn",
    "https://localhost.",
    "https://127.0.0.1.nip.io",
    "https://[fe80::1%25eth0]/",
    "https://[::]/",
    "https://0.0.0.0/",
    "https://255.255.255.255/",
    "https://1.1.1.1:0/",
    "http://example.com:/",
    "https:example.com",
    "https:/example.com",
    "https:///example.com",
    "https://example.com:80:80/",
    "https://user:@example.com",
    "https://:pass@example.com",
    "https://a@b@c@d.com",
    "https://moc.knabmocteiv‮/",
    "https://vietcombank.com.vn‮/",
    "‮https://evil.top",
    "https://é.com",
    "https://ﬀ.com",
    "https://ⓢⓗⓞⓟⓔⓔ.vn",
    "https://SHOPEE.VN/A?B=C#D",
    "https://ex%61mple.com",
    "https://%65%76%69%6c.top",
    "https://evil.top%2f@vietcombank.com.vn",
    "https://evil.top%5c@x.vn",
    "https://evil.top#\\@vietcombank.com.vn",
    "https://evil.top?\\@vietcombank.com.vn",
    "hxxps://abc[.]top[.]vn",
    "abc(dot)top",
    "abc[dot]top",
    "mailto:",
    "mailto:a@",
    "a@b",
    "@evil.top",
    "x@",
    "tel:",
    "sms:",
    "intent:",
    "zalo:",
    "javascript://%0aalert(1)",
]


def random_input(rng: random.Random) -> str:
    return "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 9)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8010")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    inputs = FIXED + [random_input(rng) for _ in range(args.n)]
    bad, codes = [], {}
    with httpx.Client(base_url=args.base, timeout=120) as client:
        for i, text in enumerate(inputs):
            calls = [
                ("/v2/analyze-url", {"url": text, "use_threat_intelligence": False}),
                ("/v2/lookup", {"target_type": "url", "query": text}),
            ]
            if i % 4 == 0:
                calls.append(
                    ("/v2/analyze-message", {"message": f"Bạn ơi vào {text} nhận quà nhé"})
                )
            for path, body in calls:
                for _ in range(40):
                    try:
                        status = client.post(path, json=body).status_code
                    except httpx.HTTPError as exc:
                        status = f"{type(exc).__name__}"
                    if status != 429:
                        break
                    time.sleep(3)  # stay under the server's per-minute limit
                codes[status] = codes.get(status, 0) + 1
                if not isinstance(status, int) or status >= 500:
                    bad.append((path, text, status))
    print("answers:", dict(sorted(codes.items(), key=lambda kv: str(kv[0]))))
    for path, text, status in bad:
        print("FAIL", path, repr(text)[:120], status)
    print(f"{len(bad)} failures over {len(inputs)} inputs")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
