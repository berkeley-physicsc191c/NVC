"""
galvo_ad3_circle.py - slowly sweep the NV-setup galvo in a circle using a Digilent AD3.

Wiring (verified on the bench):
    AD3 W1 -> "Galvo X-control" -> bottom galvo mirror
    AD3 W2 -> "Galvo Y-control" -> top galvo mirror

Runs until you press Ctrl+C, then returns both mirrors to (0, 0) V.
Works on Windows, macOS and Linux (needs the WaveForms app installed, which
provides the SDK library). Quit the WaveForms app first: only one program can
hold the AD3 at a time. Laser off, or low power with goggles, while testing.
"""

import math
import os
import sys
import time
from ctypes import byref, c_double, c_int, c_ubyte, cdll, create_string_buffer

# --- load the WaveForms SDK library -------------------------------------
# On macOS the library's location depends on the WaveForms version:
# older installers put it in /Library/Frameworks, newer ones keep it
# inside the WaveForms app itself. Try each known location in turn.
MAC_DWF_PATHS = [
    "/Applications/WaveForms.app/Contents/Frameworks/dwf.framework/dwf",
    "/Library/Frameworks/dwf.framework/dwf",
    os.path.expanduser("~/Applications/WaveForms.app/Contents/Frameworks/dwf.framework/dwf"),
]

if sys.platform.startswith("win"):
    dwf = cdll.dwf
elif sys.platform.startswith("darwin"):
    for path in MAC_DWF_PATHS:
        if os.path.exists(path):
            dwf = cdll.LoadLibrary(path)
            break
    else:
        sys.exit("Could not find the WaveForms library (dwf). Is WaveForms installed?\n"
                 "Looked in:\n  " + "\n  ".join(MAC_DWF_PATHS))
else:
    dwf = cdll.LoadLibrary("libdwf.so")

# SDK constants (from dwf.h)
NODE_CARRIER = c_int(0)   # AnalogOutNodeCarrier
FUNC_DC = c_ubyte(0)      # funcDC

X_CH = 0                  # W1
Y_CH = 1                  # W2
V_LIMIT = 1.0             # volts; hard safety clamp (~1.25 deg mirror at 0.8 V/deg)

# --- circle settings -----------------------------------------------------
AMPLITUDE = 0.5           # volts (~0.6 deg of mirror rotation); must stay <= V_LIMIT
PERIOD = 4.0              # seconds per full circle: larger = slower
UPDATE = 0.02             # seconds between voltage updates (50 per second = smooth)
MODE = "circle"           # "circle", "x" (X mirror only) or "y" (Y mirror only)


def check(ok, what):
    """Raise with the SDK's own error message if a call failed."""
    if not ok:
        msg = create_string_buffer(512)
        dwf.FDwfGetLastErrorMsg(msg)
        raise RuntimeError(f"{what} failed: {msg.value.decode(errors='ignore')}")


def open_device():
    hdwf = c_int()
    dwf.FDwfDeviceOpen(c_int(-1), byref(hdwf))   # -1 = first available device
    check(hdwf.value != 0, "Opening the AD3 (is the WaveForms app still open?)")
    return hdwf


def setup_dc(hdwf, ch):
    """Configure one waveform-generator channel as a DC source at 0 V."""
    check(dwf.FDwfAnalogOutNodeEnableSet(hdwf, c_int(ch), NODE_CARRIER, c_int(1)), "enable")
    check(dwf.FDwfAnalogOutNodeFunctionSet(hdwf, c_int(ch), NODE_CARRIER, FUNC_DC), "DC mode")
    set_voltage(hdwf, ch, 0.0)


def set_voltage(hdwf, ch, volts):
    """Set a DC level on one channel, clamped to +/- V_LIMIT."""
    v = max(-V_LIMIT, min(V_LIMIT, volts))
    check(dwf.FDwfAnalogOutNodeOffsetSet(hdwf, c_int(ch), NODE_CARRIER, c_double(v)), "offset")
    check(dwf.FDwfAnalogOutConfigure(hdwf, c_int(ch), c_int(1)), "apply")


def set_xy(hdwf, x_volts, y_volts):
    set_voltage(hdwf, X_CH, x_volts)
    set_voltage(hdwf, Y_CH, y_volts)


def main():
    hdwf = open_device()
    try:
        setup_dc(hdwf, X_CH)
        setup_dc(hdwf, Y_CH)

        print(f"Sweeping ({MODE}), amplitude {AMPLITUDE} V, {PERIOD} s per cycle. "
              f"Press Ctrl+C to stop.")
        t0 = time.perf_counter()
        while True:
            phase = 2 * math.pi * (time.perf_counter() - t0) / PERIOD
            if MODE == "x":
                set_xy(hdwf, AMPLITUDE * math.sin(phase), 0.0)
            elif MODE == "y":
                set_xy(hdwf, 0.0, AMPLITUDE * math.sin(phase))
            else:
                set_xy(hdwf, AMPLITUDE * math.cos(phase), AMPLITUDE * math.sin(phase))
            time.sleep(UPDATE)

    except KeyboardInterrupt:
        print("\nStopped by user")
    finally:
        # Always return to center before releasing the device.
        set_xy(hdwf, 0.0, 0.0)
        dwf.FDwfDeviceCloseAll()
        print("Returned to (0, 0) V and closed the AD3")


if __name__ == "__main__":
    main()
