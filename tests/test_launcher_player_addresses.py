import ctypes
import os
import socket
import struct
from unittest.mock import Mock

import pytest

from coc_runner.launcher_player_addresses import LocalPlayerAddress, _address_choices, _read_ip_table, local_player_addresses


def _table(*rows: tuple[str, int, int]) -> bytes:
    return struct.pack("<I", len(rows)) + b"".join(
        struct.pack("<4sIIIIHH", socket.inet_aton(host), index, 0, 0, 0, 0, flags)
        for host, index, flags in rows
    )


def test_candidate_filter_uses_assigned_private_ipv4_on_connected_adapters() -> None:
    table = _table(("192.168.10.22", 7, 0x1), ("192.168.10.2", 7, 0x4), ("192.168.10.2", 7, 0x4),
                   ("10.1.0.1", 1, 0x1), ("127.0.0.1", 7, 0), ("0.0.0.0", 7, 0), ("169.254.12.3", 7, 0),
                   ("8.8.8.8", 7, 0), ("192.168.1.1", 7, 0x8), ("192.168.1.2", 7, 0x40),
                   ("192.168.1.3", 7, 0x80), ("192.168.1.4", 0, 0))
    candidates = _address_choices(table, {1: "A VPN", 7: "以太网"}.__getitem__)
    assert [entry.label for entry in candidates] == ["A VPN · 10.1.0.1", "以太网 · 192.168.10.2", "以太网 · 192.168.10.22"]


@pytest.mark.parametrize("data", [b"", b"\x07", struct.pack("<I", 2), struct.pack("<I", 0xFFFFFFFF)])
def test_empty_or_incomplete_windows_table_keeps_manual_entry(data: bytes) -> None:
    name = Mock()
    assert _address_choices(data, name) == ()
    name.assert_not_called()


def test_interface_name_is_plain_text_and_optional() -> None:
    table = _table(("172.20.1.2", 1, 0), ("172.20.1.3", 2, 0))
    assert _address_choices(table, {1: "LAN\nName", 2: ""}.__getitem__) == (
        LocalPlayerAddress("172.20.1.2", "本机接口"), LocalPlayerAddress("172.20.1.3", "本机接口"),
    )


def test_windows_table_buffer_can_grow_once_without_unbounded_retry() -> None:
    data = _table(("10.0.0.2", 11, 0), ("10.0.0.3", 11, 0))
    calls = 0

    def read(buffer: ctypes.Array | None, size: object, _sorted: int) -> int:
        nonlocal calls
        calls += 1
        length = ctypes.cast(size, ctypes.POINTER(ctypes.c_uint32))
        if calls == 1:
            assert buffer is None
            length[0] = 8
            return 122
        if calls == 2:
            assert len(buffer) == 8
            length[0] = len(data)
            return 122
        assert calls == 3 and len(buffer) == len(data)
        ctypes.memmove(buffer, data, len(data))
        return 0

    assert _read_ip_table(read) == data


def test_windows_invalid_buffer_size_returns_no_candidates() -> None:
    def oversized(_buffer: object, size: object, _sorted: int) -> int:
        ctypes.cast(size, ctypes.POINTER(ctypes.c_uint32))[0] = 1 << 31
        return 122

    assert _read_ip_table(oversized) == b""


def test_no_windows_network_inventory_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "name", "posix")
    assert local_player_addresses() == ()
