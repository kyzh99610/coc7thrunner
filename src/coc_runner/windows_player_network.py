from __future__ import annotations

from collections.abc import Callable
import ctypes as c
import os
from typing import Literal
from uuid import UUID

from coc_runner.launcher_player_addresses import _address_rows, _windows_address_table


NetworkKind = Literal["private", "public", "domain", "unknown"]
_PTR = c.c_void_p
_DWORD = c.c_uint32
_LUID = c.c_uint64
_HR = c.c_int32
_CATEGORY: dict[int, NetworkKind] = {0: "public", 1: "private", 2: "domain"}


class _Guid(c.Structure):
    _fields_ = [("data1", _DWORD), ("data2", c.c_uint16), ("data3", c.c_uint16), ("data4", c.c_ubyte * 8)]


def _method(obj: _PTR, slot: int, output: type, *arguments: type) -> Callable[..., int]:
    slots = c.cast(obj, c.POINTER(c.POINTER(_PTR))).contents
    return c.WINFUNCTYPE(output, _PTR, *arguments)(slots[slot])


def _release(obj: _PTR) -> None:
    if obj:
        _method(obj, 2, _DWORD)(obj)


def _matching_profile_categories(manager: _PTR, adapter: _Guid) -> tuple[int, ...]:
    enum = _PTR()
    if _method(manager, 9, _HR, c.POINTER(_PTR))(manager, c.byref(enum)) != 0 or not enum:
        return ()
    categories: set[int] = set()
    try:
        next_connection = _method(enum, 8, _HR, _DWORD, c.POINTER(_PTR), c.POINTER(_DWORD))
        for _ in range(128):
            connection, fetched = _PTR(), _DWORD()
            result = next_connection(enum, 1, c.byref(connection), c.byref(fetched))
            if result == 1 and fetched.value == 0:
                return tuple(sorted(categories))
            try:
                if result != 0 or fetched.value != 1 or not connection:
                    return ()
                other = _Guid()
                if _method(connection, 12, _HR, c.POINTER(_Guid))(connection, c.byref(other)) != 0:
                    return ()
                if bytes(other) != bytes(adapter):
                    continue
                connected = c.c_int16()
                if _method(connection, 9, _HR, c.POINTER(c.c_int16))(connection, c.byref(connected)) != 0:
                    return ()
                if not connected.value:
                    continue
                network = _PTR()
                if _method(connection, 7, _HR, c.POINTER(_PTR))(connection, c.byref(network)) != 0 or not network:
                    return ()
                try:
                    category = c.c_int()
                    if _method(network, 18, _HR, c.POINTER(c.c_int))(network, c.byref(category)) != 0:
                        return ()
                    categories.add(category.value)
                finally:
                    _release(network)
            finally:
                _release(connection)
        return ()
    finally:
        _release(enum)


def _windows_categories(host: str) -> tuple[int, ...]:
    # COM slots above are the Windows SDK netlistmgr.h Windows Network List Manager interfaces.
    ip = c.WinDLL("iphlpapi.dll", winmode=0x800)
    indexes = {index for address, index in _address_rows(_windows_address_table(ip)) if address == host}
    if len(indexes) != 1:
        return ()
    luid, guid = _LUID(), _Guid()
    to_luid = ip.ConvertInterfaceIndexToLuid
    to_luid.argtypes = (_DWORD, c.POINTER(_LUID))
    to_luid.restype = _DWORD
    to_guid = ip.ConvertInterfaceLuidToGuid
    to_guid.argtypes = (c.POINTER(_LUID), c.POINTER(_Guid))
    to_guid.restype = _DWORD
    if to_luid(next(iter(indexes)), c.byref(luid)) or to_guid(c.byref(luid), c.byref(guid)):
        return ()
    ole = c.WinDLL("ole32.dll", winmode=0x800)
    initialize = ole.CoInitializeEx
    initialize.argtypes, initialize.restype = (_PTR, _DWORD), _HR
    initialized = initialize(None, 2)
    if initialized not in {0, 1, -2147417850}:  # Already initialized in a different apartment is usable.
        return ()
    try:
        clsid = _Guid.from_buffer_copy(UUID("DCB00C01-570F-4A9B-8D69-199FDBA5723B").bytes_le)
        iid = _Guid.from_buffer_copy(UUID("DCB00000-570F-4A9B-8D69-199FDBA5723B").bytes_le)
        create = ole.CoCreateInstance
        create.argtypes = (c.POINTER(_Guid), _PTR, _DWORD, c.POINTER(_Guid), c.POINTER(_PTR))
        create.restype = _HR
        manager = _PTR()
        if create(c.byref(clsid), None, 1 | 4, c.byref(iid), c.byref(manager)) != 0 or not manager:
            return ()
        try:
            return _matching_profile_categories(manager, guid)
        finally:
            _release(manager)
    finally:
        if initialized in {0, 1}:
            ole.CoUninitialize()


def windows_network_kind(host: str) -> NetworkKind:
    if os.name != "nt":
        return "unknown"
    try:
        match = set(_windows_categories(host))
    except (OSError, AttributeError):
        return "unknown"
    return _CATEGORY.get(next(iter(match)), "unknown") if len(match) == 1 else "unknown"


class NetworkIsPublic(ValueError):
    """Windows treats this network as a stranger's. Only its owner can say otherwise."""


def require_windows_private_player_network(host: str) -> None:
    if os.name != "nt":
        return
    kind = windows_network_kind(host)
    if kind == "private":
        return
    if kind == "public":
        raise NetworkIsPublic(
            "Windows 把这个网络当成“公用”的，不让别人连进来。\n\n"
            "是自己家的网络，就到“设置 → 网络和 Internet”，点开正在用的网络，改成“专用”。")
    if kind == "domain":
        raise ValueError("这是公司或学校管理的网络，不能在这里开放。请换到自己家的网络。")
    raise ValueError("看不出这个地址是不是自己家的网络，先不开放。请换一个地址试试。")
