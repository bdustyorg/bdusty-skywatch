#!/usr/bin/python3
"""Print the librtlsdr device index of the RTL dongle with a given USB serial.

dump1090-mutability only accepts --device-index N, and the index changes with USB
enumeration order (a second dongle on a lower bus number becomes index 0). Its
/etc/default file is shell-sourced, so the index can be looked up at start time:

    DEVICE="$(/usr/bin/python3 /path/to/bdusty-skywatch/tools/rtl_index_by_serial.py <serial>)"

Stdlib only (ctypes + the system librtlsdr). Needs read access to the USB device,
which the init script has (it runs as root before dropping privileges).
Exit status 1 and no output if the serial is not found.
"""
import ctypes
import ctypes.util
import sys


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} SERIAL", file=sys.stderr)
        return 2
    name = ctypes.util.find_library("rtlsdr") or "librtlsdr.so.2"
    lib = ctypes.CDLL(name)
    lib.rtlsdr_get_index_by_serial.argtypes = [ctypes.c_char_p]
    lib.rtlsdr_get_index_by_serial.restype = ctypes.c_int
    idx = lib.rtlsdr_get_index_by_serial(sys.argv[1].encode())
    if idx < 0:
        print(f"serial {sys.argv[1]!r} not found (librtlsdr returned {idx})", file=sys.stderr)
        return 1
    print(idx)
    return 0


if __name__ == "__main__":
    sys.exit(main())
