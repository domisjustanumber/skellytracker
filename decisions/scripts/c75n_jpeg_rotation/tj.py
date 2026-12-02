"""Minimal ctypes binding of the official TurboJPEG 3 DLL: lossless transform + header. All in memory.

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
bench.py, probe.py and probe_edges.py import it.
tj.py loads ljt/bin/turbojpeg.dll: the TurboJPEG 3 library of libjpeg-turbo 3.2.1 for Windows x64, from
https://github.com/libjpeg-turbo/libjpeg-turbo/releases (IJG and BSD-3-Clause licences). Do not commit it.
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import ctypes as C
import struct
from pathlib import Path

DLL = Path(__file__).parent / "ljt" / "bin" / "turbojpeg.dll"
lib = C.CDLL(str(DLL))  # CDLL: ctypes releases the GIL for the duration of each call

TJINIT_TRANSFORM = 2
TJPARAM_SUBSAMP, TJPARAM_JPEGWIDTH, TJPARAM_JPEGHEIGHT = 4, 5, 6
TJPARAM_OPTIMIZE, TJPARAM_RESTARTBLOCKS, TJPARAM_RESTARTROWS = 15, 18, 19
OP = {90: 5, 180: 6, 270: 7}  # TJXOP_ROT90/180/270 (clockwise)
PERFECT, TRIM, CROP, COPYNONE, OPTIMIZE = 1, 2, 4, 64, 256
SUBSAMP = {0: "444", 1: "422", 2: "420", 3: "gray", 4: "440", 5: "411", 6: "441", -1: "unknown"}


class Region(C.Structure):
    _fields_ = [("x", C.c_int), ("y", C.c_int), ("w", C.c_int), ("h", C.c_int)]


class Transform(C.Structure):
    _fields_ = [("r", Region), ("op", C.c_int), ("options", C.c_int), ("data", C.c_void_p), ("customFilter", C.c_void_p)]


lib.tj3Init.argtypes = [C.c_int]; lib.tj3Init.restype = C.c_void_p  # noqa: E702
lib.tj3Set.argtypes = [C.c_void_p, C.c_int, C.c_int]
lib.tj3Get.argtypes = [C.c_void_p, C.c_int]
lib.tj3DecompressHeader.argtypes = [C.c_void_p, C.c_char_p, C.c_size_t]
lib.tj3Transform.argtypes = [C.c_void_p, C.c_char_p, C.c_size_t, C.c_int, C.POINTER(C.c_void_p),
                             C.POINTER(C.c_size_t), C.POINTER(Transform)]
lib.tj3Free.argtypes = [C.c_void_p]
lib.tj3GetErrorStr.argtypes = [C.c_void_p]; lib.tj3GetErrorStr.restype = C.c_char_p  # noqa: E702
lib.tj3GetErrorCode.argtypes = [C.c_void_p]


class Rotator:
    """One handle per thread (TurboJPEG handles are not thread safe)."""

    def __init__(self):
        self.h = lib.tj3Init(TJINIT_TRANSFORM)

    def header(self, jpeg: bytes):
        if lib.tj3DecompressHeader(self.h, jpeg, len(jpeg)):
            raise RuntimeError(lib.tj3GetErrorStr(self.h))
        return (lib.tj3Get(self.h, TJPARAM_JPEGWIDTH), lib.tj3Get(self.h, TJPARAM_JPEGHEIGHT),
                SUBSAMP.get(lib.tj3Get(self.h, TJPARAM_SUBSAMP)))

    def rotate(self, jpeg: bytes, angle: int, options: int = 0, restart_blocks: int = 0) -> bytes:
        lib.tj3Set(self.h, TJPARAM_RESTARTBLOCKS, restart_blocks)
        t = Transform(); t.op = OP[angle]; t.options = options  # noqa: E702
        dst = C.c_void_p(); size = C.c_size_t()  # noqa: E702
        self.warning = None
        if lib.tj3Transform(self.h, jpeg, len(jpeg), 1, C.byref(dst), C.byref(size), C.byref(t)):
            msg = lib.tj3GetErrorStr(self.h).decode()
            if lib.tj3GetErrorCode(self.h) != 0 or not dst.value:  # 0 = TJERR_WARNING: output is still written
                raise RuntimeError(msg)
            self.warning = msg
        try:
            return C.string_at(dst, size.value)
        finally:
            lib.tj3Free(dst)


def markers(jpeg: bytes) -> dict:
    """Marker summary up to SOS: names, DRI interval, sampling factors, RSTn count in the scan."""
    out = {"seq": [], "dri": 0, "sampling": None, "rst": 0}
    i = 2
    while i < len(jpeg):
        m = jpeg[i + 1]
        seg = struct.unpack(">H", jpeg[i + 2:i + 4])[0]
        name = {0xC0: "SOF0", 0xC4: "DHT", 0xDB: "DQT", 0xDD: "DRI", 0xDA: "SOS", 0xFE: "COM"}.get(m, f"APP{m - 0xE0}" if 0xE0 <= m <= 0xEF else hex(m))
        out["seq"].append(name)
        if m == 0xDD:
            out["dri"] = struct.unpack(">H", jpeg[i + 4:i + 6])[0]
        if m == 0xC0:
            n = jpeg[i + 9]
            out["sampling"] = [(jpeg[i + 11 + 3 * k] >> 4, jpeg[i + 11 + 3 * k] & 15) for k in range(n)]
        if m == 0xDA:
            scan = jpeg[i + 2 + seg:]
            out["rst"] = sum(scan.count(bytes([0xFF, 0xD0 + r])) for r in range(8))
            break
        i += 2 + seg
    return out
