"""Hand-written minimal EXIF APP1 (Orientation 0x0112 only) and its insertion into JPEG bytes. No decode.

Evidence of ADR-C75N, for the study of 2026-11-17 of how to turn a JPEG frame (skellyspecs ADR-P245).
A cleanup on 2026-12-02 replaced the local frame folder with a command-line argument. The logic did not change.
No test runs it. It ran in a checkout of the branch dom/native-jpeg of 2026-11-17 (nvImageCodec 0.10.0,
cuda-cu13 0.3.0, trt-rtx-cu13), through run_gated.sh.
FRAMES: a folder of camera JPEG frames named <camera>_<W>x<H>_<median|max>.jpg. The run used 84 frames of four
USB camera models from a local folder of the skellycam checkout, not in git. The frames are read in place only.
bench_exif.py and probe_exif.py import it.
"""
import struct

TO_CV = {3: "ROTATE_180", 6: "ROTATE_90_CLOCKWISE", 8: "ROTATE_90_COUNTERCLOCKWISE"}


def app1(orientation: int) -> bytes:
    tiff = b"MM\x00\x2a" + struct.pack(">I", 8)  # big-endian TIFF header, IFD0 at offset 8
    ifd = struct.pack(">H", 1) + struct.pack(">HHIHH", 0x0112, 3, 1, orientation, 0) + struct.pack(">I", 0)
    payload = b"Exif\x00\x00" + tiff + ifd
    return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload


def segment_offsets(jpeg: bytes):
    """[(marker, start, end)] of the segments between SOI and SOS (SOS start included as end marker)."""
    out, i = [], 2
    while i < len(jpeg):
        m = jpeg[i + 1]
        if m == 0xDA:
            out.append((m, i, i))
            break
        n = struct.unpack(">H", jpeg[i + 2:i + 4])[0]
        out.append((m, i, i + 2 + n))
        i += 2 + n
    return out


def insert(jpeg: bytes, seg: bytes, where: str = "soi") -> bytes:
    """where: 'soi' right after SOI; 'app0' right after the first APP0; 'sos' right before SOS."""
    if where == "soi":
        pos = 2
    elif where == "app0":
        pos = next(e for m, s, e in segment_offsets(jpeg) if m == 0xE0)
    else:
        pos = segment_offsets(jpeg)[-1][1]
    return jpeg[:pos] + seg + jpeg[pos:]


SEGS = {o: app1(o) for o in (1, 3, 6, 8)}


def insert_soi(jpeg: bytes, orientation: int) -> bytes:
    """The hot path: one concatenation with a prebuilt segment."""
    return b"".join((jpeg[:2], SEGS[orientation], jpeg[2:]))
