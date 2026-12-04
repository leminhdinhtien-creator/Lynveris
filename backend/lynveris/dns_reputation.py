"""Hostname-only comparison of Cloudflare's security and standard DNS resolvers."""

import ipaddress

import httpx

SECURITY = "https://security.cloudflare-dns.com/dns-query"
STANDARD = "https://cloudflare-dns.com/dns-query"


async def a_records(client, endpoint, host):
    response = await client.get(
        endpoint, params={"name": host, "type": "A"}, headers={"accept": "application/dns-json"}
    )
    response.raise_for_status()
    data = response.json()
    if data.get("Status") != 0 or data.get("TC"):
        return set()
    return {
        a["data"]
        for a in data.get("Answer", [])
        if a.get("type") == 1 and isinstance(a.get("data"), str)
    }


async def lookup(host):
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return "not_applicable"
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            filtered = await a_records(client, SECURITY, host)
            if filtered == {"0.0.0.0"}:
                standard = await a_records(client, STANDARD, host)
                if any(ipaddress.ip_address(ip).is_global for ip in standard):
                    return "blocked"
                return "indeterminate"
            if filtered and all(ipaddress.ip_address(ip).is_global for ip in filtered):
                return "not_blocked"
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        pass
    return "indeterminate"
