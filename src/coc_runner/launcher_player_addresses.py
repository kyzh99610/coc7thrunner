from __future__ import annotations

from collections.abc import Callable
import ctypes
from dataclasses import dataclass
import os
import socket
from struct import Struct

from coc_runner.api.lan_investigator_access import private_ipv4


@dataclass(frozen=True, slots=True)
class LocalPlayerAddress:
    host: str
    interface: str

    @property
    def label(self) -> str:
        return f"{self.interface} · {self.host}"


_DWORD = ctypes.c_uint32
_LUID = ctypes.c_uint64
_COUNT = Struct("<I")
_IPV4_ROW = Struct("<4sIIIIHH")  # Windows SDK MIB_IPADDRROW, address bytes in network order.
_INACTIVE = 0x0008 | 0x0040 | 0x0080  # Disconnected, deleted, transient.


def _address_rows(table: bytes) -> tuple[tuple[str, int], ...]:
    if len(table) < _COUNT.size:
        return ()
    count, = _COUNT.unpack_from(table)
    if _COUNT.size + count * _IPV4_ROW.size > len(table):
        return ()
    rows = set()
    for i in range(count):
        raw, index, _, _, _, _, flags = _IPV4_ROW.unpack_from(table, _COUNT.size + i * _IPV4_ROW.size)
        if not index or flags & _INACTIVE:
            continue
        try:
            host = str(private_ipv4(socket.inet_ntoa(raw)))
        except ValueError:
            continue
        rows.add((host, index))
    return tuple(sorted(rows))


def _address_choices(table: bytes, interface_name: Callable[[int], str]) -> tuple[LocalPlayerAddress, ...]:
    choices: set[LocalPlayerAddress] = set()
    for host, index in _address_rows(table):
        interface = interface_name(index).strip()[:80]
        choices.add(LocalPlayerAddress(host, interface if interface and interface.isprintable() else "本机接口"))
        if len(choices) == 32:
            break
    return tuple(sorted(choices, key=lambda choice: (
        choice.interface.casefold(), choice.interface, int(private_ipv4(choice.host)),
    )))


def _read_ip_table(get_table: Callable[..., int]) -> bytes:
    size = _DWORD()
    buffer = None
    for _ in range(3):
        code = get_table(buffer, ctypes.byref(size), 0)
        if code == 0 and buffer is not None and _COUNT.size <= size.value <= len(buffer):
            return buffer.raw[:size.value]
        if code != 122 or not (_COUNT.size <= size.value <= 1024 * 1024):
            break
        buffer = ctypes.create_string_buffer(size.value)
    return b""


def _windows_address_table(api: ctypes.WinDLL) -> bytes:
    get_table = api.GetIpAddrTable
    get_table.argtypes = (ctypes.c_void_p, ctypes.POINTER(_DWORD), ctypes.c_int)
    get_table.restype = _DWORD
    return _read_ip_table(get_table)


def local_player_addresses() -> tuple[LocalPlayerAddress, ...]:
    """List addresses already assigned to this Windows host; never probe the network."""
    if os.name != "nt":
        return ()
    try:
        api = ctypes.WinDLL("iphlpapi.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        table = _windows_address_table(api)
        get_luid = api.ConvertInterfaceIndexToLuid
        get_luid.argtypes = (_DWORD, ctypes.POINTER(_LUID))
        get_luid.restype = _DWORD
        get_alias = api.ConvertInterfaceLuidToAlias
        get_alias.argtypes = (ctypes.POINTER(_LUID), ctypes.POINTER(ctypes.c_wchar), ctypes.c_size_t)
        get_alias.restype = _DWORD
    except (OSError, AttributeError):
        return ()

    def interface_name(index: int) -> str:
        luid = _LUID()
        if get_luid(index, ctypes.byref(luid)) != 0:
            return ""
        alias = ctypes.create_unicode_buffer(257)
        return alias.value if get_alias(ctypes.byref(luid), alias, len(alias)) == 0 else ""

    return _address_choices(table, interface_name)
