"""Tests for SSH key generation and storage (keys are generated on the fly, never committed)."""
import importlib.util
import json
import os
import pathlib
import stat

import pytest

pytest.importorskip("asyncssh")

_DIR = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "openwrt_presence"
_spec = importlib.util.spec_from_file_location("owp_keys", _DIR / "keys.py")
keys = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(keys)


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def test_generate_creates_ed25519_key_mode_600(tmp_path):
    path = tmp_path / ".storage" / "k"
    public = keys.ensure_generated_key(str(path))
    assert public.startswith("ssh-ed25519 ")
    assert public.endswith(keys.KEY_COMMENT)
    assert _mode(path) == 0o600
    assert "PRIVATE" in path.read_text()
    assert "PRIVATE" not in public


def test_generate_reuses_existing_key(tmp_path):
    path = tmp_path / "k"
    first = keys.ensure_generated_key(str(path))
    content = path.read_bytes()
    assert keys.ensure_generated_key(str(path)) == first
    assert path.read_bytes() == content


def test_public_key_from_unreadable_file_is_none(tmp_path):
    bad = tmp_path / "bad"
    bad.write_text("not a key")
    assert keys.public_key_from_file(str(bad)) is None
    assert keys.public_key_from_file(str(tmp_path / "missing")) is None


def test_existing_garbage_file_is_not_overwritten(tmp_path):
    bad = tmp_path / "bad"
    bad.write_text("not a key")
    with pytest.raises(ValueError):
        keys.ensure_generated_key(str(bad))
    assert bad.read_text() == "not a key"


def test_pin_host_keys_writes_sorted_lines_mode_600(tmp_path):
    path = tmp_path / "kh"
    keys.pin_host_keys(str(path), {"10.0.0.2": "ssh-ed25519 BBB", "10.0.0.1": "ssh-ed25519 AAA"})
    assert path.read_text() == "10.0.0.1 ssh-ed25519 AAA\n10.0.0.2 ssh-ed25519 BBB\n"
    assert _mode(path) == 0o600


def test_remove_generated_files_only_inside_storage(tmp_path):
    storage = tmp_path / ".storage"
    storage.mkdir()
    inside = storage / "k"
    inside.write_text("x")
    outside = tmp_path / "user_key"
    outside.write_text("x")
    keys.remove_generated_files(str(storage), str(inside), str(outside), str(storage / "gone"))
    assert not inside.exists()
    assert outside.exists()


def test_translations_show_public_key_placeholder():
    for name in ("strings.json", "translations/en.json", "translations/nl.json"):
        data = json.loads((_DIR / name).read_text())
        assert "{public_key}" in data["config"]["step"]["generated_key"]["description"]
        assert "{public_key}" in data["options"]["step"]["init"]["description"]
    assert (_DIR / "strings.json").read_text() == (_DIR / "translations/en.json").read_text()
