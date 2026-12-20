"""Monitores e janelas do Chrome no Windows (Win32 por ctypes), para pôr uma janela nova no segundo monitor.

Por que assim, e não `--window-position`: com o Chrome já aberto, o processo novo só repassa
o pedido ao Chrome que está rodando, e a posição da linha de comando é ignorada. Aqui a janela
nova é achada pela diferença entre as janelas do `chrome.exe` antes e depois de abrir, e então
movida para a área de trabalho do segundo monitor e maximizada.

Não lê título nem conteúdo de página: só identificador da janela, classe, caminho do executável e
se a janela tem título (sem ler o texto além do primeiro caractere).

Contra travamento: nenhuma chamada manda mensagem à janela. O executável é conferido antes do
título, e o título é consultado com `InternalGetWindowText`, que lê o texto guardado pelo Windows
sem mandar `WM_GETTEXT` (uma janela travada de outro programa não trava o painel).
"""
from __future__ import annotations

import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

log = logging.getLogger("painel.janelas")

CLASSE_CHROME = "Chrome_WidgetWin_1"


@dataclass(frozen=True)
class Area:
    x: int
    y: int
    largura: int
    altura: int


def disponivel() -> bool:
    return sys.platform == "win32"


if disponivel():  # pragma: no cover - só no Windows
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    _MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    _user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), _MONITORENUMPROC, wintypes.LPARAM]
    _user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetWindow.restype = wintypes.HWND
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.InternalGetWindowText.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.InternalGetWindowText.restype = ctypes.c_int
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    _user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    _user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    _GW_OWNER = 4
    _MONITORINFOF_PRIMARY = 1
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _SW_RESTORE, _SW_MAXIMIZE = 9, 3
    _SWP_NOZORDER, _SWP_NOACTIVATE = 0x0004, 0x0010
    _DPI_POR_MONITOR_V2 = ctypes.c_void_p(-4)


class _DpiPorMonitor:
    """Coordenadas reais de cada monitor (sem a escala do Windows), só nesta thread e só durante o bloco."""

    def __enter__(self):
        self.antigo = _user32.SetThreadDpiAwarenessContext(_DPI_POR_MONITOR_V2) if disponivel() else None
        return self

    def __exit__(self, *_):
        if self.antigo:
            _user32.SetThreadDpiAwarenessContext(self.antigo)


def area_monitor_secundario() -> Area | None:
    """Área de trabalho do primeiro monitor que não é o principal, ou None se só houver um."""
    if not disponivel():
        return None
    achadas: list[Area] = []

    def visitar(hmon, _hdc, _rect, _lparam):
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        if _user32.GetMonitorInfoW(hmon, ctypes.byref(info)) and not info.dwFlags & _MONITORINFOF_PRIMARY:
            r = info.rcWork
            achadas.append(Area(r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    with _DpiPorMonitor():
        _user32.EnumDisplayMonitors(None, None, _MONITORENUMPROC(visitar), 0)
    return achadas[0] if achadas else None


def _executavel(hwnd) -> str | None:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    processo = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not processo:
        return None
    try:
        tamanho = wintypes.DWORD(1024)
        caminho = ctypes.create_unicode_buffer(tamanho.value)
        if not _kernel32.QueryFullProcessImageNameW(processo, 0, caminho, ctypes.byref(tamanho)):
            return None
        return caminho.value
    finally:
        _kernel32.CloseHandle(processo)


class ApiJanelas(Protocol):
    """Consultas a uma janela. No Windows, `_ApiWin32`; nos testes, uma versão falsa."""

    def visivel(self, hwnd: int) -> bool: ...
    def tem_dono(self, hwnd: int) -> bool: ...
    def classe(self, hwnd: int) -> str: ...
    def executavel(self, hwnd: int) -> str | None: ...
    def tem_titulo(self, hwnd: int) -> bool: ...


def e_janela_do_navegador(hwnd: int, alvo: str, api: ApiJanelas) -> bool:
    """Janela de navegador visível do executável `alvo` (já normalizado com `normcase`).

    A ordem importa: o executável é conferido antes do título, para nunca consultar
    o título de janela de outro programa (Edge, Teams e VS Code usam a mesma classe).
    """
    if not hwnd or not api.visivel(hwnd) or api.tem_dono(hwnd):
        return False
    if api.classe(hwnd) != CLASSE_CHROME:
        return False
    executavel = api.executavel(hwnd)
    if not executavel or os.path.normcase(executavel) != alvo:
        return False
    # Janelas internas do Chrome (sem título) ficam de fora.
    return api.tem_titulo(hwnd)


class _ApiWin32:  # pragma: no cover - só no Windows
    def __init__(self) -> None:
        self._classe = ctypes.create_unicode_buffer(64)
        self._titulo = ctypes.create_unicode_buffer(2)  # basta saber se há 1 caractere

    def visivel(self, hwnd: int) -> bool:
        return bool(_user32.IsWindowVisible(hwnd))

    def tem_dono(self, hwnd: int) -> bool:
        return bool(_user32.GetWindow(hwnd, _GW_OWNER))

    def classe(self, hwnd: int) -> str:
        _user32.GetClassNameW(hwnd, self._classe, len(self._classe))
        return self._classe.value

    def executavel(self, hwnd: int) -> str | None:
        return _executavel(hwnd)

    def tem_titulo(self, hwnd: int) -> bool:
        # InternalGetWindowText não manda mensagem à janela: não trava com janela travada.
        return _user32.InternalGetWindowText(hwnd, self._titulo, len(self._titulo)) > 0


def janelas_do_chrome(chrome: str) -> set[int]:
    """Janelas de navegador visíveis do `chrome.exe` indicado (Edge, Teams e VS Code usam a mesma classe e ficam de fora)."""
    if not disponivel():
        return set()
    alvo = os.path.normcase(os.path.abspath(chrome))
    api = _ApiWin32()
    achadas: set[int] = set()

    def visitar(hwnd, _lparam):
        if e_janela_do_navegador(hwnd, alvo, api):
            achadas.add(int(hwnd))
        return True

    _user32.EnumWindows(_WNDENUMPROC(visitar), 0)
    return achadas


def esperar_janela_nova(
    chrome: str,
    antes: set[int],
    limite_s: float = 15.0,
    intervalo_s: float = 0.25,
    listar: Callable[[str], set[int]] | None = None,
) -> int | None:
    """Espera surgir uma janela do Chrome que não estava em `antes`.

    Devolve a janela só se surgir exatamente uma. Se surgirem várias (outro programa ou
    outro clique abriu janela ao mesmo tempo), não escolhe nenhuma: registra aviso e devolve None.
    None também se o tempo acabar.
    """
    if listar is None:
        if not disponivel():
            return None
        listar = janelas_do_chrome
    fim = time.monotonic() + limite_s
    while True:
        novas = listar(chrome) - antes
        if len(novas) == 1:
            return next(iter(novas))
        if len(novas) > 1:
            log.warning("Surgiu mais de uma janela nova do Chrome; nenhuma foi movida.")
            return None
        if time.monotonic() >= fim:
            return None
        time.sleep(intervalo_s)


def mover_e_maximizar(hwnd: int, area: Area) -> bool:
    """Leva a janela para a área indicada e maximiza nela."""
    if not disponivel():
        return False
    with _DpiPorMonitor():
        _user32.ShowWindow(hwnd, _SW_RESTORE)
        largura, altura = max(area.largura * 3 // 4, 400), max(area.altura * 3 // 4, 300)
        ok = bool(_user32.SetWindowPos(hwnd, None, area.x + 20, area.y + 20, largura, altura, _SWP_NOZORDER | _SWP_NOACTIVATE))
        _user32.ShowWindow(hwnd, _SW_MAXIMIZE)
    return ok
