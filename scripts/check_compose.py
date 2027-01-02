"""Run against Compose on a Docker host; record readiness and isolation checks."""

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def main():
    records = []

    def record(name, actual, expected):
        records.append(
            {"check": name, "actual": actual, "expected": expected, "passed": actual == expected}
        )

    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=15) as client:
        ready = client.get("/ready")
        record("PostgreSQL readiness", ready.status_code, 200)
        caps = client.get("/v2/capabilities").raise_for_status().json()
        manifest = json.loads(Path("artifacts/model-url-v2/manifest.json").read_text("utf-8"))
        record("Packaged URL model ready", caps["ml_model_v2"], "ready")
        record("Packaged model version", caps["ml_model_v2_version"], manifest["version"])
        body = client.post("/v1/check", json={"url": "https://example.org"}).json()
        record("Legacy v1 model remains optional", body["model"]["status"], "unavailable")
        record("No false clear verdict without model", body["verdict"], "insufficient")
        record(
            "Invalid scheme rejected",
            client.post("/v1/check", json={"url": "file:///private"}).status_code,
            422,
        )
        huge = client.post("/v1/check", content=b"x" * 16385)
        record("Oversize body rejected", huge.status_code, 413)
        record("Rejection not cached", huge.headers.get("cache-control"), "no-store")
    record(
        "API runs as non-root",
        command("docker", "compose", "exec", "-T", "api", "id", "-u"),
        "10001",
    )
    # Exercise the installed browser under the same user, tmpfs and limits as the API.
    probe = Path(__file__).with_name("check_docker_runtime.py")
    runtime = json.loads(
        subprocess.check_output(
            ["docker", "compose", "exec", "-T", "api", "python", "-"],
            input=probe.read_bytes(),
            timeout=90,
        )
    )
    record("Model returns probability", runtime["scored"], True)
    record("Mobile screenshot", runtime["mobile"], True)
    record("Desktop screenshot", runtime["desktop"], True)
    container = command("docker", "compose", "ps", "-q", "api")
    record(
        "Read-only root filesystem",
        command("docker", "inspect", "--format", "{{.HostConfig.ReadonlyRootfs}}", container),
        "true",
    )
    db = command("docker", "compose", "ps", "-q", "db")
    record("Database port not published", command("docker", "port", db), "")
    output = Path("artifacts/w07/compose-checks.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "environment": f"Docker Compose ({sys.platform})",
                "checks": records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"compose_checks": len(records), "passed": sum(r["passed"] for r in records)}))
    if not all(r["passed"] for r in records):
        print(json.dumps([r for r in records if not r["passed"]]))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
