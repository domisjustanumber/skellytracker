"""Find the Microsoft 1DS telemetry client in ONNX Runtime libraries, and read its traces in this process.

Evidence of ADR-C75N, for ADR-C9ME, ADR-J9KX and ADR-BZ7X: child.py records telemetry_state() at each run, and
`static` made the library scan of 2026-11-19 (cuda-cu13 0.2.0 and 0.3.0, dl-cuda13 0.4.0, trt-rtx-cu13 0.5.0,
nvImageCodec 0.10.0.9, ONNX Runtime 1.31.1 and the Windows ML 1.30.0 core). It has no local path; the logic did not
change. No test runs it; `selftest` is its own check.

Standard library only, Python 3.9+. It never imports onnxruntime and never writes a file.

  static  [LABEL=]PATH ...   scan each native library (.dll .so .dylib .pyd) under PATH by a streamed byte
                             search; JSON with relative file names (LABEL/rel, or the base name of a file).
  runtime                    print telemetry_state() of this process as JSON (a fresh process: no ORT loaded).
  selftest                   assert-based check of the static scan.

Verdicts per file:
  telemetry_client    present when `OneCollector` or the collector host `mobile.events.data.microsoft.com`
                      is in the file (the 1DS SDK class name and its upload endpoint).
  kill_switch_string  present when `ORT_DISABLE_TELEMETRY` is in the file.
`WINHTTP.dll` (case-insensitive) and `libcurl` are hints only: many libraries import an HTTP stack.
Each marker is searched as ASCII and as UTF-16LE.

Runtime (importable): telemetry_state() -> dict with no path in it:
  network_modules     {winhttp.dll, webio.dll}: mapped in this process (GetModuleHandleW). The 0.3.0 CUDA
                      plugin imports WINHTTP.dll statically, so winhttp is mapped whenever that DLL is
                      loaded; webio.dll is mapped only when a WinHTTP session is opened.
  tcp_443             TCP connections of this process to a remote port 443 (IPv4 + IPv6), any state.
  db                  {exists, mtime, size} of %LOCALAPPDATA%/Microsoft/DeveloperTools/.onnxruntime/onnxruntime.db
  registry            {key_exists, deviceid_exists} of HKCU/SOFTWARE/Microsoft/DeveloperTools/.onnxruntime
  env                 the value of ORT_DISABLE_TELEMETRY in this process (None when unset)
On a platform other than Windows each check is "not-checked".
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import json
import os
import sys
import time

MARKERS = {
    "OneCollector": b"onecollector",
    "ORT_DISABLE_TELEMETRY": b"ort_disable_telemetry",
    "WINHTTP.dll": b"winhttp.dll",
    "mobile.events.data.microsoft.com": b"mobile.events.data.microsoft.com",
    "libcurl": b"libcurl",
}
NATIVE = (".dll", ".so", ".dylib", ".pyd")
CHUNK = 8 << 20
DB_PARTS = ("Microsoft", "DeveloperTools", ".onnxruntime", "onnxruntime.db")
REG_KEY = r"SOFTWARE\Microsoft\DeveloperTools\.onnxruntime"
NOT_CHECKED = "not-checked"


def scan_file(path):
    """Return the set of marker names in the file (case-insensitive, ASCII and UTF-16LE)."""
    needles = {}
    for name, ascii_form in MARKERS.items():
        needles[(name, "a")] = ascii_form
        needles[(name, "w")] = ascii_form.decode().encode("utf-16-le")
    overlap = max(len(n) for n in needles.values()) - 1
    found, tail = set(), b""
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            data = (tail + chunk).lower()  # bytes.lower() folds ASCII A-Z only: right for both encodings
            for (name, _), needle in needles.items():
                if name not in found and needle in data:
                    found.add(name)
            tail = data[-overlap:]
    return found


def native_files(root):
    if os.path.isfile(root):
        yield root, os.path.basename(root)
        return
    for folder, _, names in os.walk(root):
        for name in sorted(names):
            if name.lower().endswith(NATIVE) or ".so." in name:
                full = os.path.join(folder, name)
                yield full, os.path.relpath(full, root).replace(os.sep, "/")


def static_report(args):
    rows = []
    for arg in args:
        label, _, path = arg.partition("=") if "=" in arg and not os.path.exists(arg) else ("", "", arg)
        for full, rel in native_files(path):
            found = scan_file(full)
            rows.append({
                "file": f"{label}/{rel}" if label else rel,
                "size_mb": round(os.path.getsize(full) / 1e6, 1),
                "markers": sorted(found),
                "telemetry_client": "present" if found & {"OneCollector", "mobile.events.data.microsoft.com"} else "absent",
                "kill_switch_string": "present" if "ORT_DISABLE_TELEMETRY" in found else "absent",
            })
    return rows


def _modules():
    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetModuleHandleW.restype = ctypes.c_void_p
    k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    return {m: bool(k32.GetModuleHandleW(m)) for m in ("winhttp.dll", "webio.dll")}


def _tcp_443():
    """Count TCP rows owned by this process with remote port 443 (GetExtendedTcpTable, TCP_TABLE_OWNER_PID_ALL)."""
    import ctypes
    import struct

    iph = ctypes.WinDLL("iphlpapi")
    pid, count = os.getpid(), 0
    for family, row, rport_at, pid_at in ((2, 24, 16, 20), (23, 56, 44, 52)):  # AF_INET, AF_INET6
        size = ctypes.c_ulong(0)
        iph.GetExtendedTcpTable(None, ctypes.byref(size), False, family, 5, 0)
        buf = ctypes.create_string_buffer(size.value + 4096)
        size = ctypes.c_ulong(len(buf))
        if iph.GetExtendedTcpTable(buf, ctypes.byref(size), False, family, 5, 0) != 0:
            return NOT_CHECKED
        n = struct.unpack_from("<I", buf, 0)[0]
        for i in range(n):
            base = 4 + i * row
            rport = struct.unpack_from(">H", buf, base + rport_at)[0]  # network byte order in the low 2 bytes
            owner = struct.unpack_from("<I", buf, base + pid_at)[0]
            count += owner == pid and rport == 443
    return count


def db_path():
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), *DB_PARTS)


def telemetry_state():
    state = {"platform": sys.platform, "env": os.environ.get("ORT_DISABLE_TELEMETRY"), "time": time.time()}
    if sys.platform != "win32":
        return dict(state, network_modules=NOT_CHECKED, tcp_443=NOT_CHECKED, db=NOT_CHECKED, registry=NOT_CHECKED)
    import winreg

    state["network_modules"] = _modules()
    try:
        state["tcp_443"] = _tcp_443()
    except OSError:
        state["tcp_443"] = NOT_CHECKED
    p = db_path()
    st = os.stat(p) if os.path.exists(p) else None
    state["db"] = {"exists": st is not None, "mtime": st.st_mtime if st else None, "size": st.st_size if st else None}
    reg = {"key_exists": False, "deviceid_exists": False}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
            reg["key_exists"] = True
            try:
                winreg.QueryValueEx(key, "deviceid")
                reg["deviceid_exists"] = True
            except OSError:
                pass
    except OSError:
        pass
    state["registry"] = reg
    return state


def selftest():
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        a = os.path.join(d, "a.dll")
        with open(a, "wb") as f:  # a marker across the chunk boundary, one in UTF-16LE, one in upper case
            f.write(b"x" * (CHUNK - 5) + b"OneCollector" + b"\0" + "ORT_DISABLE_TELEMETRY".encode("utf-16-le") + b"WinHttp.DLL")
        with open(os.path.join(d, "b.so"), "wb") as f:
            f.write(b"libcurl.so.4\0nothing")
        with open(os.path.join(d, "c.txt"), "wb") as f:
            f.write(b"OneCollector")
        rows = {r["file"]: r for r in static_report([f"t={d}"])}
        assert set(rows) == {"t/a.dll", "t/b.so"}, rows  # noqa: S101
        assert rows["t/a.dll"]["markers"] == ["ORT_DISABLE_TELEMETRY", "OneCollector", "WINHTTP.dll"], rows  # noqa: S101
        assert rows["t/a.dll"]["telemetry_client"] == "present" and rows["t/a.dll"]["kill_switch_string"] == "present"  # noqa: S101
        assert rows["t/b.so"]["markers"] == ["libcurl"] and rows["t/b.so"]["telemetry_client"] == "absent"  # noqa: S101
        assert d not in json.dumps(list(rows.values()))  # noqa: S101
    s = telemetry_state()
    assert "network_modules" in s and "db" in s and "registry" in s  # noqa: S101
    print("selftest ok")


if __name__ == "__main__":
    mode, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if mode == "static" and rest:
        print(json.dumps(static_report(rest), indent=1))
    elif mode == "runtime":
        print(json.dumps(telemetry_state(), indent=1))
    elif mode == "selftest":
        selftest()
    else:
        sys.exit(__doc__)
