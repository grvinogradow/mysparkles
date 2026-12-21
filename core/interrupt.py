"""Send Ctrl+Break from an isolated Windows process to one server console."""

import ctypes
import signal
import sys


def interrupt(pid: int):
    kernel = ctypes.windll.kernel32
    if not kernel.AttachConsole(pid):
        raise ctypes.WinError()
    # AttachConsole resets handlers, so ignore our own signal only after attaching.
    ignore = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)(lambda event: True)
    if not kernel.SetConsoleCtrlHandler(ignore, True):
        raise ctypes.WinError()
    if not kernel.GenerateConsoleCtrlEvent(signal.CTRL_BREAK_EVENT, 0):
        raise ctypes.WinError()


if __name__ == "__main__":
    interrupt(int(sys.argv[1]))
