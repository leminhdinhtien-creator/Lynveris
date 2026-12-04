"""Registration evidence from RDAP, DNS and the organization serving the observed IP."""

import asyncio
import json
from urllib.parse import quote, urljoin

import anyio

from .preview import fetch


async def rdap(kind, value):
    url = "https://rdap.org/" + kind + "/" + quote(value, safe="")
    for _ in range(4):
        code, headers, data, _ = await fetch(url, 400000)
        if code == 200:
            return json.loads(data)
        if code not in {301, 302, 303, 307, 308}:
            break
        url = urljoin(url, headers.get("location", ""))
        if not url.startswith("https://"):
            break
    return {}


def entity_name(record, role):
    for entity in record.get("entities", []):
        if role in entity.get("roles", []):
            card = entity.get("vcardArray") or [None, []]
            for row in card[1]:
                if row[0] == "fn" and isinstance(row[3], str):
                    return row[3][:160]


async def details(domain, ip):
    data = {"Địa chỉ IP": ip, "Tên miền đăng ký": domain}

    async def domain_record():
        record = await rdap("domain", domain)
        data["Nhà đăng ký"] = entity_name(record, "registrar")
        data["Chủ sở hữu"] = entity_name(record, "registrant")
        names = ", ".join(str(n.get("ldhName", "")) for n in record.get("nameservers", [])[:8])
        data["Nameserver"] = names
        for event in record.get("events", []):
            label = {
                "registration": "Ngày đăng ký",
                "expiration": "Ngày hết hạn",
                "last changed": "Ngày cập nhật",
            }.get(event.get("eventAction"))
            if label:
                data[label] = event.get("eventDate", "")[:10]

    async def network_record():
        record = await rdap("ip", ip)
        data["Mạng quản lý IP"] = record.get("name")
        data["Quốc gia đăng ký mạng IP"] = record.get("country")

    async def geo_record():
        code, _, raw, _ = await fetch("https://ipwho.is/" + quote(ip, safe=""), 30000)
        if code == 200:
            geo = json.loads(raw)
            if geo.get("success") is True:
                data["Vị trí IP ước tính"] = ", ".join(
                    v for v in (geo.get("city"), geo.get("country")) if v
                )
                data["Nhà cung cấp IP"] = (geo.get("connection") or {}).get("isp")

    async def dns_names():
        import dns.asyncresolver

        answer = await dns.asyncresolver.resolve(domain, "NS", lifetime=3)
        return ", ".join(str(rr.target).rstrip(".") for rr in list(answer)[:8])

    async def bounded(func):
        with anyio.move_on_after(5):
            return await func()

    records = await asyncio.gather(
        bounded(domain_record),
        bounded(network_record),
        bounded(geo_record),
        bounded(dns_names),
        return_exceptions=True,
    )
    if not data.get("Nameserver") and isinstance(records[-1], str):
        data["Nameserver"] = records[-1]
    return {k: str(v)[:500] for k, v in data.items() if v}
