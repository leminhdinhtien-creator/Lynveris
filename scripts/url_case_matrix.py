"""Case matrix for the link checker: every kind of address a family member may paste.

    python -X utf8 scripts/url_case_matrix.py --base http://127.0.0.1:8010 [--intel] [--sandbox]
        [--group NAME] [--json out.json]

Each case has an expected outcome:
    ok       verdict no_signs (official or ordinary site)
    nothigh  anything except "high" (platform pages, unexpanded short links: cannot be judged)
    warn     caution or high (suspicious: the user must be told to check)
    high     high (clear scam pattern)
    reject   the API refuses the input with a 4xx message (not a link we can check)
    nocrash  any 2xx/4xx answer; a 5xx is a failure

These are hand-written engineering cases, not a research metric: the benchmark numbers live in
the model manifests and the locked test reports (docs/v2-engine.md).
"""

import argparse
import json
import sys
import time

import httpx

OK, NOTHIGH, WARN, HIGH, REJECT, NOCRASH = "ok", "nothigh", "warn", "high", "reject", "nocrash"

CASES: dict[str, list[tuple[str, str]]] = {
    "official_banks_wallets": [
        ("https://vietcombank.com.vn/", OK),
        ("https://vcbdigibank.vietcombank.com.vn/", OK),
        ("https://www.bidv.com.vn/vn/ca-nhan", OK),
        ("https://smartbanking.bidv.com.vn/", OK),
        ("https://www.vietinbank.vn/", OK),
        ("https://www.agribank.com.vn/vn/ca-nhan", OK),
        ("https://techcombank.com/", OK),
        ("https://www.mbbank.com.vn/", OK),
        ("https://online.mbbank.com.vn/pl/login", OK),
        ("https://tpb.vn/", OK),
        ("https://www.vpbank.com.vn/ca-nhan", OK),
        ("https://acb.com.vn/", OK),
        ("https://www.sacombank.com.vn/", OK),
        ("https://www.hdbank.com.vn/", OK),
        ("https://www.vib.com.vn/", OK),
        ("https://www.shb.com.vn/", OK),
        ("https://www.msb.com.vn/", OK),
        ("https://www.ocb.com.vn/", OK),
        ("https://www.ncb-bank.vn/", OK),
        ("https://www.uob.com.vn/", OK),
        ("https://www.seabank.com.vn/", OK),
        ("https://lpbank.com.vn/", OK),
        ("https://eximbank.com.vn/", OK),
        ("https://www.namabank.com.vn/", OK),
        ("https://cake.vn/", OK),
        ("https://timo.vn/", OK),
        ("https://momo.vn/", OK),
        ("https://zalopay.vn/", OK),
        ("https://vnpay.vn/", OK),
        ("https://shopeepay.vn/", OK),
        ("https://viettelmoney.vn/", OK),
    ],
    "official_state_utilities": [
        ("https://dichvucong.gov.vn/p/home/dvc-trang-chu.html", OK),
        ("https://vneid.gov.vn/", OK),
        ("https://baohiemxahoi.gov.vn/", OK),
        ("https://thuedientu.gdt.gov.vn/", OK),
        ("https://www.gdt.gov.vn/", OK),
        ("https://bocongan.gov.vn/", OK),
        ("https://chinhphu.vn/", OK),
        ("https://www.evn.com.vn/", OK),
        ("https://www.evnhcmc.vn/", OK),
        ("https://evnhanoi.vn/", OK),
        ("https://viettel.vn/", OK),
        ("https://vinaphone.com.vn/", OK),
        ("https://www.mobifone.vn/", OK),
        ("https://vnpost.vn/", OK),
        ("https://viettelpost.com.vn/", OK),
        ("https://ghn.vn/", OK),
        ("https://ghtk.vn/", OK),
        ("https://giaohangtietkiem.vn/", OK),
        ("https://www.csgt.vn/", OK),
        ("https://www.vietnamairlines.com/vn/vi", OK),
        ("https://www.vietjetair.com/vi", OK),
        ("https://hcmus.edu.vn/", OK),
        ("https://vnu.edu.vn/", OK),
    ],
    "ordinary_sites_and_pages": [
        ("https://shopee.vn/", OK),
        ("https://shopee.vn/product/123456/7890123?utm_source=zalo&utm_medium=share", OK),
        ("https://tiki.vn/dien-thoai-p123456.html?spid=789&utm_source=fb", OK),
        ("https://www.lazada.vn/", OK),
        ("https://www.bachhoaxanh.com/", OK),
        ("https://www.thegioididong.com/dtdd", OK),
        ("https://www.dienmayxanh.com/", OK),
        ("https://cellphones.com.vn/", OK),
        ("https://fptshop.com.vn/", OK),
        ("https://www.grab.com/vn/", OK),
        ("https://vnexpress.net/canh-bao-lua-dao-xac-minh-otp-ngan-hang-4800000.html", OK),
        ("https://tuoitre.vn/", OK),
        ("https://thanhnien.vn/", OK),
        ("https://dantri.com.vn/", OK),
        ("https://kenh14.vn/", OK),
        ("https://24h.com.vn/", OK),
        ("https://vi.wikipedia.org/wiki/Hà_Nội", OK),
        ("https://www.google.com/search?q=vietcombank+otp", OK),
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", OK),
        ("https://www.facebook.com/", OK),
        ("https://github.com/", OK),
        ("https://play.google.com/store/apps/details?id=com.VCB", OK),
        ("https://apps.apple.com/vn/app/vcb-digibank/id561433133", OK),
        ("https://thuvienphapluat.vn/", OK),
        ("https://nhathuoclongchau.com.vn/", OK),
    ],
    "address_forms_of_real_sites": [
        ("HTTPS://VIETCOMBANK.COM.VN/", OK),
        ("https://vietcombank.com.vn./", OK),
        ("https://www.agribank.com.vn:443/", OK),
        ("http://vietcombank.com.vn/", NOTHIGH),
        ("https://shopee.vn,", OK),
        ("https://shopee.vn/).", OK),
        ("  https://tiki.vn/  ", OK),
        ("shopee.vn", OK),
        ("www.vietcombank.com.vn", OK),
        ("https://vietcombank.com.vn/#/login", OK),
        ("https://vnexpress.net/?utm_source=facebook&fbclid=IwAR0abcdefghijklmnop", OK),
        ("https://vi.wikipedia.org/wiki/Vi%E1%BB%87t_Nam", OK),
    ],
    "platform_and_share_links": [
        ("https://youtu.be/dQw4w9WgXcQ", OK),
        ("https://s.shopee.vn/AbCdEf123", NOTHIGH),
        ("https://shope.ee/AbCdEf123", NOTHIGH),
        ("https://lzd.co/AbCdEf123", NOTHIGH),
        ("https://fb.me/e/abc123", NOTHIGH),
        ("https://wa.me/84901234567", NOTHIGH),
        ("https://vt.tiktok.com/ZSabc123/", NOTHIGH),
        ("https://www.tiktok.com/@vtv24news", NOTHIGH),
        ("https://fb.me/abc123", NOTHIGH),
        ("https://www.facebook.com/groups/123456789/posts/987654321", NOTHIGH),
        ("https://forms.gle/AbCdEf123", NOTHIGH),
        ("https://maps.app.goo.gl/AbCdEf123", NOTHIGH),
        ("https://zalo.me/g/abcdef123", NOTHIGH),
        ("https://zalo.me/0901234567", NOTHIGH),
        ("https://t.me/abc_channel", NOTHIGH),
        ("https://drive.google.com/file/d/1AbCdEfGhIjKlMn/view?usp=sharing", NOTHIGH),
        ("https://docs.google.com/forms/d/e/1FAIpQLSabc/viewform", NOTHIGH),
        ("https://bit.ly/3xYzAbc", NOTHIGH),
        ("https://tinyurl.com/abc123", NOTHIGH),
    ],
    "forwarders": [
        ("https://www.google.com/url?q=https://vnexpress.net/&sa=D", NOTHIGH),
        ("https://l.facebook.com/l.php?u=https%3A%2F%2Ftiki.vn%2F&h=AT0abc", NOTHIGH),
        (
            "https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fvietcombank.com.vn%2F&data=05",
            NOTHIGH,
        ),
        ("https://www.google.com/url?q=https://vietcombank-xacthuc.top/login", HIGH),
        ("https://l.facebook.com/l.php?u=https%3A%2F%2Fmbbank-hotro.com%2Flogin", HIGH),
        (
            "https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fvcb-xacminh.top%2F&data=05",
            HIGH,
        ),
        ("https://www.youtube.com/redirect?q=https://vneid-capnhat.com/&v=abc", HIGH),
    ],
    "typo_homograph": [
        ("https://vletcombank.com.vn/", HIGH),
        ("https://vietconbank.com.vn/", HIGH),
        ("https://viettcombank.com/", HIGH),
        ("https://vietcombnak.com/", HIGH),
        ("https://vietc0mbank.com/", HIGH),
        ("https://vietcornbank.com.vn/", HIGH),
        ("https://vietcombạnk.com/", HIGH),
        ("https://vietcombаnk.com/", HIGH),  # Cyrillic а
        ("https://agribankk.com.vn/", HIGH),
        ("https://techcombamk.com/", HIGH),
        ("https://sacombanks.com/", HIGH),
        ("https://sh0pee.vn/", WARN),
        ("https://shoppe.vn/", WARN),
        ("https://lazadda.vn/", WARN),
        ("https://xn--80ak6aa92e.com/", WARN),  # "аррӏе" in Cyrillic
    ],
    "brand_combo_and_tld": [
        ("https://vcb-xacthuc.com/", HIGH),
        ("https://vietcombank-vn.com/", HIGH),
        ("https://bidv-smartbanking-vn.com/login", HIGH),
        ("https://mbbank-hotro.net/", HIGH),
        ("https://techcombank-online.top/", HIGH),
        ("https://agribank-khachhang.xyz/", HIGH),
        ("https://momo-nhanqua.com/", HIGH),
        ("https://zalopay-hoantien.com/", HIGH),
        ("https://vneid-capnhat.com/", HIGH),
        ("https://dichvucong-gov.com/", HIGH),
        ("https://baohiemxahoi-vn.com/", HIGH),
        ("https://evn-thanhtoan.com/", HIGH),
        ("https://thuedientu-hoanthue.com/", HIGH),
        ("https://vietcombank.mobi/", HIGH),
        ("https://vietcombank.vn.com/", HIGH),
        ("https://vneid-gov.vn.com/", HIGH),
        ("https://ghn-phigiaohang.com/", WARN),
        ("https://vnpost-giaohang.top/", WARN),
        ("https://csgt-phatnguoi.com/", WARN),
        ("https://shopee-vn.com/", WARN),
        ("https://shopee-tuyendung.com/", WARN),
        ("https://lazada-nhanqua.vip/", WARN),
        ("https://tiktok-shop-ctv.com/", WARN),
        ("https://garena-quatang.com/", WARN),
        ("https://lienquan-sukien.com/", WARN),
        ("https://freefire-nhanqua.com/", WARN),
        ("https://facebook-baomat.com/", WARN),
        ("https://zalo-xacminh.com/", WARN),
        ("https://ocb-online.com/", HIGH),
        ("https://uob-vn-hotro.com/", HIGH),
        ("https://ghn-donhang.top/", HIGH),
    ],
    "hidden_real_host": [
        ("https://vietcombank.com.vn.secure-login.top/", HIGH),
        ("https://login.mbbank.com.vn.xyz123.com/", HIGH),
        ("https://paypal.com.security-check.top/", HIGH),
        ("https://shopee.vn-flashsale.com/", WARN),
        ("https://vietcombank.com.vn@evil.top/", HIGH),
        ("https://vietcombank.com.vn@103.56.12.4/", HIGH),
        ("https://www.facebook.com@bit.ly/abc", HIGH),
        ("https://evil.top\\@vietcombank.com.vn/", HIGH),
        ("https://evil.top\\vietcombank.com.vn/", WARN),
        ("https://vietcombank%2Ecom%2Evn.evil.top/", WARN),
        ("https://secure.login.update.account.vietcombank.com.vn.verify-89231.top/", HIGH),
        ("https://vietcombank.com.vn.co/", HIGH),
        ("https://vietcombank.com.vn%2F.evil.top/login", HIGH),
        ("https://evil.top%40vietcombank.com.vn/", HIGH),
        ("https://evil.top%5Cvietcombank.com.vn/", HIGH),
    ],
    "free_hosting_and_files": [
        ("https://vietcombank-login.web.app/", HIGH),
        ("https://mbbank-online.firebaseapp.com/", HIGH),
        ("https://vcb-digibank.vercel.app/", HIGH),
        ("https://techcombank.netlify.app/", HIGH),
        ("https://bidv-vn.github.io/", HIGH),
        ("https://momo-qua.weebly.com/", WARN),
        ("https://sites.google.com/view/vietcombank-xacminh", WARN),
        ("https://docs.google.com/forms/d/e/1FAIpQLSabc/viewform?usp=vcb-xac-minh", WARN),
        ("https://ipfs.io/ipfs/QmT5NvUtoM5nWFfrQdVrFtvGfKFmG7AHE8P34isapyhCxX/vcb.html", WARN),
        ("https://vneid-gov.com/VNeID.apk", HIGH),
        ("https://abc-xyz.top/app-release.apk", HIGH),
        ("https://download-vneid.com/vneid.apk?v=2", HIGH),
    ],
    "raw_addresses_ports": [
        ("http://103.56.12.4/vietcombank/login", HIGH),
        ("http://103.56.12.4:8080/", WARN),
        ("http://2130706433/", WARN),
        ("http://0x7f000001/", WARN),
        ("http://[2001:db8::1]/login", WARN),
        ("https://vietcombank-vn.com:8443/login", HIGH),
        ("http://localhost:8000/admin", WARN),
        ("http://169.254.169.254/latest/meta-data/", WARN),
        ("http://192.168.1.1/", WARN),
        ("https://192.168.1.1/", WARN),
        ("https://localhost/", WARN),
        ("http://0177.0.0.1/", WARN),
        ("http://127.1/", WARN),
    ],
    "generic_phishing_no_brand": [
        ("https://secure-login-update.online/account/verify", WARN),
        ("https://xac-minh-tai-khoan.top/", WARN),
        ("https://nhan-qua-tet.com/", WARN),
        ("https://otp-xacthuc.xyz/", WARN),
        ("https://cap-nhat-thong-tin.click/", WARN),
        ("https://verify-account-now.cyou/login", WARN),
    ],
    "scam_without_brand": [
        ("https://giaingan-nhanh.com/dang-ky", WARN),
        ("https://vaytiennhanh-online24h.top/", WARN),
        ("https://viec-lam-online-tai-nha.com/", WARN),
        ("https://lamthem-tainha-hoahong.com/", WARN),
        ("https://kiemtien-online-nhiemvu.top/", WARN),
        ("https://dautu-loinhuan-cao.vip/", WARN),
        ("https://san-forex-lai-30.com/", WARN),
        ("https://nhan-tien-hoan-thue.site/", WARN),
        ("https://vieclam24h.vn/", OK),
        ("https://baodautu.vn/", OK),
        ("https://topcv.vn/", OK),
    ],
    "defanged_and_obfuscated": [
        ("hxxps://vcb-xacminh[.]top/login", HIGH),
        ("hxxp://mbbank-hotro[.]com", HIGH),
        ("vietcombank-vn(.)com", HIGH),
        ("https://vietcom​bank-vn.com/", HIGH),
        ("https://vietcombank-\nvn.com/", HIGH),
        ("HXXPS://VCB-XACMINH[.]TOP", HIGH),
        ("hxxps[:]//mbbank-hotro[.]com/login", HIGH),
        ("https://vietcombank。com。vn。xacminh.top/", HIGH),
        ("https://tiki.vn/\u200bkhuyen-mai", OK),
        ("https://vi%E1%BB%87t.vn/", NOCRASH),
    ],
    "email_and_text_forms": [
        ("mailto:hotro@vietcombank.com.vn", OK),
        ("mailto:hotro@vietcombank.com.vn?subject=a/b", OK),
        ("hotro@vietcombank.com.vn", OK),
        ("nguyen.van.a@gmail.com", OK),
        ("cskh@vietcombank-hotro.com", HIGH),
        ("support@mbbank-xacminh.top", HIGH),
        ("vietcombank.com.vn@evil.top", HIGH),
        ("<https://shopee.vn/>", OK),
        ("“https://tiki.vn/”", OK),
        ("(https://vnexpress.net/).", OK),
        ("shopee", REJECT),
        ("vietcombank", REJECT),
    ],
    "not_a_link": [
        ("", REJECT),
        ("   ", REJECT),
        ("xin chào bạn", REJECT),
        ("javascript:alert(1)", REJECT),
        ("data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==", REJECT),
        ("file:///etc/passwd", REJECT),
        ("intent://scan/#Intent;scheme=zxing;end", REJECT),
        ("tel:19001234", REJECT),
        ("sms:0901234567?body=abc", REJECT),
        ("zalo://conversation?phone=0901234567", REJECT),
        ("market://details?id=com.vcb", REJECT),
        ("ftp://files.example.com/a.apk", NOCRASH),
        ("http://", REJECT),
        ("https://.", REJECT),
        ("https://a..b.com", NOCRASH),
        ("https://-abc-.vn", NOCRASH),
        ("https://999.999.999.999/", NOCRASH),
        ("https://exa mple.com", NOCRASH),
        ("https://" + "a" * 300 + ".com/", NOCRASH),
        ("https://example.com/" + "x" * 4000, NOCRASH),
        ("https://😀.ws/", NOCRASH),
        ("https://[::1", NOCRASH),
        ("https://xn--/", NOCRASH),
        ("https://%00.com/", NOCRASH),
    ],
}

ORDER = {"no_signs": 0, "insufficient": 0, "caution": 1, "high": 2}


def passes(expect: str, status: int, verdict: str | None) -> bool:
    if status >= 500:
        return False
    if expect == NOCRASH:
        return True
    if expect == REJECT:
        return 400 <= status < 500
    if status != 200:
        return False
    rank = ORDER.get(verdict or "", -1)
    return {
        OK: verdict == "no_signs",
        NOTHIGH: verdict != "high" and rank >= 0,
        WARN: rank >= 1,
        HIGH: verdict == "high",
    }[expect]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8010")
    ap.add_argument("--intel", action="store_true")
    ap.add_argument("--sandbox", action="store_true")
    ap.add_argument("--group", action="append", default=[])
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    results, failed = [], []
    with httpx.Client(base_url=args.base, timeout=180) as client:
        for group, cases in CASES.items():
            if args.group and group not in args.group:
                continue
            ok = 0
            for url, expect in cases:
                t = time.monotonic()
                try:
                    r = client.post(
                        "/v2/analyze-url",
                        json={
                            "url": url,
                            "enable_sandbox": args.sandbox,
                            "use_threat_intelligence": args.intel,
                        },
                    )
                    status = r.status_code
                    body = r.json() if "json" in r.headers.get("content-type", "") else {}
                except (httpx.HTTPError, ValueError) as exc:
                    status, body = 599, {"error": type(exc).__name__}
                verdict = body.get("verdict") if isinstance(body, dict) else None
                good = passes(expect, status, verdict)
                ok += good
                row = {
                    "group": group,
                    "url": url,
                    "expect": expect,
                    "status": status,
                    "verdict": verdict,
                    "score": body.get("risk_score") if isinstance(body, dict) else None,
                    "reasons": [
                        f"{x.get('level', '?')[0]}:{x.get('title', '')[:70]}"
                        for x in (body.get("reasons") or [])[:4]
                    ]
                    if isinstance(body, dict)
                    else [],
                    "detail": (str(body.get("detail"))[:120] if isinstance(body, dict) else ""),
                    "pass": good,
                    "seconds": round(time.monotonic() - t, 1),
                }
                results.append(row)
                if not good:
                    failed.append(row)
            print(f"{group:<28} {ok}/{len(cases)}", flush=True)
    total = len(results)
    print(f"\nTOTAL {total - len(failed)}/{total}")
    for row in failed:
        shown = row["url"].replace("\n", "\\n")[:90]
        print(
            f"FAIL [{row['group']}] {shown!r} exp={row['expect']} got={row['status']} "
            f"{row['verdict']} {row['score']} {row['reasons'] or row['detail']}"
        )
    if args.json:
        with open(args.json, "w", encoding="utf8") as fh:
            json.dump(results, fh, ensure_ascii=False, indent=1)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
