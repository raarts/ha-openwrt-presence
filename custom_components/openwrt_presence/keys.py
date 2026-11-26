"""SSH key helpers: generate an ed25519 key pair, derive the public key, pin host keys.

The private key never leaves its file (mode 600) and is never logged or returned.
"""
from __future__ import annotations

import os

import asyncssh

KEY_COMMENT = "homeassistant-openwrt-presence"
GENERATED_KEY_NAME = "openwrt_presence_ed25519"
GENERATED_KNOWN_HOSTS_NAME = "openwrt_presence_known_hosts"


def _write_private(path: str, data: bytes) -> None:
    """Create `path` exclusively with mode 600 (never overwrites)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def public_key_from_file(key_file: str) -> str | None:
    """OpenSSH public-key line for a private key file, or None when unreadable (blocking)."""
    try:
        key = asyncssh.read_private_key(key_file)
        line = key.export_public_key("openssh").decode().strip()
    except Exception:  # noqa: BLE001 - never leak details of key material
        return None
    return line


def ensure_generated_key(key_file: str) -> str:
    """Return the public key for `key_file`, generating an ed25519 pair if it does not exist.

    An existing file is reused, never overwritten (so a retried flow keeps the same key).
    Blocking: run in the executor.
    """
    if not os.path.isfile(key_file):
        os.makedirs(os.path.dirname(key_file), exist_ok=True)
        key = asyncssh.generate_private_key("ssh-ed25519", comment=KEY_COMMENT)
        _write_private(key_file, key.export_private_key("openssh"))
    public = public_key_from_file(key_file)
    if public is None:
        raise ValueError("generated key file is not readable")
    return public


def pin_host_keys(known_hosts: str, host_keys: dict[str, str]) -> None:
    """Write `host -> "<type> <base64>"` lines to a known_hosts file (mode 600). Blocking."""
    lines = [f"{host} {key}\n" for host, key in sorted(host_keys.items())]
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(known_hosts, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.writelines(lines)
    os.chmod(known_hosts, 0o600)


async def fetch_host_key(host: str, timeout: int = 8) -> str:
    """Fetch the server host key of `host` (no authentication) as an OpenSSH public-key line."""
    key = await asyncssh.get_server_host_key(host, config=None, agent_path=None, login_timeout=timeout, connect_timeout=timeout)
    if key is None:
        raise ValueError("no host key")
    return " ".join(key.export_public_key("openssh").decode().split()[:2])


def remove_generated_files(config_dir_storage: str, *paths: str) -> None:
    """Delete generated key files, only inside `config_dir_storage` (blocking)."""
    base = os.path.realpath(config_dir_storage)
    for path in paths:
        real = os.path.realpath(path)
        if os.path.dirname(real) == base and os.path.isfile(real):
            os.remove(real)
