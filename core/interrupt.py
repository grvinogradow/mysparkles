"""Send Ctrl+Break from an isolated Windows process to one server console."""

import ctypes
import signal
import sys
from threading import Event


def interrupt(pid: int):
    kernel = ctypes.windll.kernel32
    received = Event()

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)
    def handle(event):
        if event == signal.CTRL_BREAK_EVENT:
            received.set()
        return True

    kernel.FreeConsole()
    if not kernel.AttachConsole(pid):
        raise ctypes.WinError()
    try:
        if not kernel.SetConsoleCtrlHandler(handle, True):
            raise ctypes.WinError()
        if not kernel.GenerateConsoleCtrlEvent(signal.CTRL_BREAK_EVENT, 0):
            raise ctypes.WinError()
        # Windows dispatches asynchronously. Keep the callback alive until delivery.
        if not received.wait(1):
            raise TimeoutError("Ctrl+Break delivery was not confirmed")
    finally:
        kernel.FreeConsole()


if __name__ == "__main__":
    interrupt(int(sys.argv[1]))
