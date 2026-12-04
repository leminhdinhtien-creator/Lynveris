"""Verify the configured local service using real publisher data, without visiting flagged domains."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
from lynveris.domain_feeds import ARMY, CERT, DOMAIN
from lynveris.urls import parse_url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8182)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    endpoint = f"http://127.0.0.1:{args.port}/v1/check"
    records = []
    with httpx.Client(trust_env=False, timeout=25) as client:

        def inspect(url, google=False):
            response = client.post(endpoint, json={"url": url, "use_threat_intelligence": google})
            response.raise_for_status()
            data = response.json()
            return data["verdict"], {c["source"]: c["status"] for c in data["threat"]["checks"]}

        for spec in (CERT, ARMY):
            with client.stream("GET", spec.endpoint) as response:
                response.raise_for_status()
                candidates = []
                for line in response.iter_lines():
                    host = line.strip().lower()
                    if DOMAIN.fullmatch(host) and parse_url("https://" + host).registered_domain:
                        candidates.append(host)
                    if len(candidates) == 3:
                        break
            for host in candidates:
                verdict, sources = inspect("https://" + host + "/")
                if sources.get(spec.name) == "detected":
                    if verdict != "high":
                        raise RuntimeError("Matched domain did not produce a high-risk result")
                    records.append(
                        {
                            "control": "publisher-listed host",
                            "publisher": spec.name,
                            "host_sha256": hashlib.sha256(host.encode()).hexdigest(),
                            "verdict": verdict,
                            "sources": sources,
                        }
                    )
                    break
            else:
                raise RuntimeError("No corroborated publisher example: " + spec.name)
        for google in [False, True]:
            verdict, sources = inspect("https://www.iana.org/", google)
            if not all(
                sources.get(s) == "not_found"
                for s in ("OpenPhish Community", "PhishTank", CERT.name, ARMY.name)
            ):
                raise RuntimeError("Control incomplete: " + str(sources))
            if sources.get("Google Safe Browsing") != ("not_found" if google else "skipped"):
                raise RuntimeError("Unexpected Google state: " + str(sources))
            records.append(
                {
                    "control": "www.iana.org",
                    "google_opt_in": google,
                    "verdict": verdict,
                    "sources": sources,
                }
            )
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(
        json.dumps(
            {"observed_at": datetime.now(timezone.utc).isoformat(), "records": records}, indent=2
        ),
        encoding="utf-8",
    )
    print("Verified two publisher detections and both Google opt-in states.")


if __name__ == "__main__":
    main()
