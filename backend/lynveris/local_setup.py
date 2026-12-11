"""Local-only secret update; retains the existing file and its Windows ACL."""

import os
import re
from pathlib import Path


def update_env_secret(path, env_var: str, value: str):
    if not re.fullmatch(r"LYNVERIS_[A-Z0-9_]{3,60}", env_var):
        raise ValueError("Invalid environment variable name")
    if not re.fullmatch(r"[A-Za-z0-9_.:@-]{6,250}", value):
        raise ValueError("Invalid secret format")
    path = Path(path)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    assignment = f"{env_var}='{value}'"
    pattern = rf"^{re.escape(env_var)}=.*$"
    updated = (
        re.sub(pattern, assignment, existing, flags=re.MULTILINE)
        if re.search(pattern, existing, re.MULTILINE)
        else (existing.rstrip("\n") + "\n" if existing.strip() else "") + assignment + "\n"
    )
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(updated)
        stream.flush()
        os.fsync(stream.fileno())


def update_google_key(path, key):
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", key):
        raise ValueError("Invalid key format")
    update_env_secret(path, "LYNVERIS_GOOGLE_API_KEY", key)
