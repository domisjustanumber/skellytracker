"""Driver of the telemetry study: run children under a watchdog, clean the telemetry state before each, record rows.

Evidence of ADR-C75N, for ADR-C9ME (the sleep-15 reproducer, --cmd child) and ADR-J9KX (the full run, --cmd measure).
It ran from 2026-11-19 to 2026-11-21 on Windows. A cleanup on 2026-12-02 replaced its local paths with the arguments
--old-project and --new-project and with paths relative to this file. The logic did not change. No test runs it.
--cmd measure runs wrap.py of ../c6a5_exit_hang/, and wrap.py runs measure.py of that folder (it needs JPEG_FRAMES_DIR
and MAIN_MODEL_ZOO). The run used copies of these two files that differed only in their cache folder.
OLD: a checkout of skellytracker at commit cb1fc310 (ONNX Runtime 1.31.1, cuda-cu13 0.3.0). NEW: a checkout of the
branch dom/native-jpeg of 2026-11-19 (ONNX Runtime 1.30.0, cuda-cu13 0.2.0). rows.jsonl and logs/ are raw output: do
not commit them. The cleanup deletes the telemetry folder and the registry key of ONNX Runtime of the user.

usage: drive.py --label L --env OLD|NEW --runs N [--switch unset|preset|inproc-before|inproc-after-import]
                [--ep cuda|cpu] [--iters 20] [--sleep 0] [--hang-after 20] [--no-clean] [--cmd measure]
A run is a HANG when the child is alive --hang-after s after its last output line (LAST, or the last write
for --cmd measure). The first HANG of a label gets a native-stack capture. Rows go to rows.jsonl.
Cleanup deletes only the folder `.onnxruntime` and the registry key `.onnxruntime` (never their parents).
Each `# noqa` keeps a lint finding of the code that ran (added 2026-12-02): a fix would change that code.
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import time
import winreg

import psutil

HERE = pathlib.Path(__file__).resolve().parent
C6A5 = HERE.parent / "c6a5_exit_hang"  # native_stacks.py, wrap.py and measure.py of ADR-C6A5
ENVS: dict = {}  # the project folder of each environment: filled in main() from --old-project and --new-project
DB_DIR = pathlib.Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "DeveloperTools" / ".onnxruntime"
PARENT_KEY = r"SOFTWARE\Microsoft\DeveloperTools"
REG_KEY = PARENT_KEY + r"\.onnxruntime"
NATIVE_STACKS = C6A5 / "native_stacks.py"


def reg_exists() -> bool:
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY))
        return True
    except OSError:
        return False


def parent_deviceid():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PARENT_KEY) as k:
            return winreg.QueryValueEx(k, "deviceid")[0]
    except OSError:
        return None


def delete_key_tree(path: str) -> None:
    assert path.startswith(REG_KEY), path  # never above the key .onnxruntime  # noqa: S101
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ) as k:
        subs = []
        i = 0
        while True:
            try:
                subs.append(winreg.EnumKey(k, i))
                i += 1
            except OSError:
                break
    for s in subs:
        delete_key_tree(path + "\\" + s)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def clean() -> None:
    if DB_DIR.exists():
        assert DB_DIR.name == ".onnxruntime"  # noqa: S101
        shutil.rmtree(DB_DIR)
    if reg_exists():
        delete_key_tree(REG_KEY)
    assert not DB_DIR.exists() and not reg_exists()  # noqa: S101


def other_gpu_pythons(mine: set) -> list:
    out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,name", "--format=csv,noheader"], capture_output=True, text=True, timeout=60).stdout  # noqa: S607
    return [ln for ln in out.splitlines() if "python" in ln.lower() and int(ln.split(",")[0]) not in mine]


def wait_gpu(log) -> None:
    t0 = time.time()
    while time.time() - t0 < 120:
        busy = other_gpu_pythons(set())
        if not busy:
            return
        log.write(f"{time.strftime('%H:%M:%S')} gpu busy {busy}\n")
        log.flush()
        time.sleep(15)
    log.write(f"{time.strftime('%H:%M:%S')} gpu still busy after 120 s: go on\n")


def end_tree(proc: subprocess.Popen) -> None:
    try:
        kids = psutil.Process(proc.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        kids = []
    for p in [*kids, psutil.Process(proc.pid)] if psutil.pid_exists(proc.pid) else kids:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass
    proc.wait(timeout=60)


def capture(proc: subprocess.Popen, path: pathlib.Path) -> None:
    with open(path, "w", encoding="utf-8", errors="replace") as f:
        try:
            kids = psutil.Process(proc.pid).children(recursive=True)
        except psutil.NoSuchProcess:
            kids = []
        for p in kids:
            if p.name().lower() != "python.exe":
                continue
            f.write(f"python pid {p.pid} threads {p.num_threads()}\n")
            mods = [m.path.rsplit("\\", 1)[-1] for m in p.memory_maps() if m.path.lower().endswith(".dll")]
            f.write("mapped network modules: " + str([m for m in mods if m.lower() in ("winhttp.dll", "webio.dll")]) + "\n")
            r = subprocess.run(["uv", "run", "--no-sync", "--project", ENVS["OLD"], "python", "-I", str(NATIVE_STACKS), str(p.pid)],  # noqa: S603, S607
                               capture_output=True, text=True, timeout=180, errors="replace")
            f.write(r.stdout + r.stderr + "\n")


def parse(text: str) -> dict:
    out = {}
    for ln in text.splitlines():
        if ln.startswith("STATE "):
            out["state"] = json.loads(ln[6:])
        elif ln.startswith("LAST t="):
            out["last_t"] = float(ln[7:])
        elif ln.startswith("LOADED "):
            out["loaded"] = ln[7:]
        elif ln.startswith("SWITCH "):
            out["switch_line"] = ln[7:]
        elif "Traceback" in ln or "Error" in ln:
            out.setdefault("errors", []).append(ln[:300])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--env", default="OLD", choices=["OLD", "NEW"])
    ap.add_argument("--old-project", help="the project folder of the OLD environment")
    ap.add_argument("--new-project", help="the project folder of the NEW environment")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--switch", default="unset", choices=["unset", "preset", "inproc-before", "inproc-after-import"])
    ap.add_argument("--ep", default="cuda")
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--sleep", type=float, default=0.0)
    ap.add_argument("--hang-after", type=float, default=20.0)
    ap.add_argument("--max-s", type=float, default=300.0)
    ap.add_argument("--no-clean", action="store_true")
    ap.add_argument("--cmd", default="child", choices=["child", "measure"])
    a = ap.parse_args()
    ENVS.update(OLD=a.old_project, NEW=a.new_project)
    logdir = HERE / "logs" / a.label
    logdir.mkdir(parents=True, exist_ok=True)
    rows = open(HERE / "rows.jsonl", "a")
    dlog = open(logdir / "drive.log", "a")
    parent0 = parent_deviceid()
    captured = any(logdir.glob("*.capture.txt"))
    first = len(list(logdir.glob("run*.log")))  # a later call with the same label appends, never overwrites
    for i in range(first, first + a.runs):
        if (HERE / "STOP").exists():
            break
        if not a.no_clean:
            clean()
        wait_gpu(dlog)
        env = dict(os.environ)
        env.pop("ORT_DISABLE_TELEMETRY", None)
        if a.switch == "preset":
            env["ORT_DISABLE_TELEMETRY"] = "1"
        if a.cmd == "child":
            sw = a.switch if a.switch.startswith("inproc") else "none"
            cmd = ["uv", "run", "--project", ENVS[a.env], "--no-sync", "python", "-B", str(HERE / "child.py"),
                   "--ep", a.ep, "--iters", str(a.iters), "--sleep", str(a.sleep), "--switch", sw]
        else:  # the full-length S3 config: wrap.py (EXIT_MODE normal) + measure.py of ../c6a5_exit_hang/
            env.update(EXIT_MODE="normal", EXIT_DUMP_S="60", EXIT_FH=str(logdir / f"run{i:03d}.faulthandler.txt"))
            cmd = ["uv", "run", "--project", ENVS[a.env], "--no-sync", "python", "-B", str(C6A5 / "wrap.py"),
                   "--ep", "cuda", "--mode", "M1", "--res", "1080", "--cams", "6", "--tag", f"TP_{a.label}"]
        log = logdir / f"run{i:03d}.log"
        fh = open(log, "wb")
        t0 = time.time()
        proc = subprocess.Popen(cmd, cwd=str(HERE), env=env, stdout=fh, stderr=subprocess.STDOUT)  # noqa: S603
        result, last_seen = None, None
        while True:
            code = proc.poll()
            now = time.time()
            if code is not None:
                result = "ok" if code == 0 else "fail"
                break
            text = log.read_bytes().decode("utf-8", "replace")
            done = ("LAST t=" in text) if a.cmd == "child" else ("MARK main-returned" in text)
            if done and last_seen is None:
                last_seen = now
            quiet = now - (last_seen if a.cmd == "child" else log.stat().st_mtime) if done else 0
            if done and quiet > a.hang_after:
                result = "HANG"
                break
            if now - t0 > a.max_s:
                result = "STUCK"
                break
            time.sleep(0.1)
        t_end = time.time()
        if result in ("HANG", "STUCK"):
            if not captured:
                capture(proc, logdir / f"run{i:03d}.capture.txt")
                captured = True
            end_tree(proc)
            code = proc.returncode
        fh.close()
        text = log.read_bytes().decode("utf-8", "replace")
        p = parse(text)
        last_t = p.get("last_t") or log.stat().st_mtime
        row = {"label": a.label, "i": i, "env": a.env, "switch": a.switch, "ep": a.ep, "iters": a.iters, "sleep": a.sleep, "cmd": a.cmd,
               "result": result, "exit": code, "total_s": round(t_end - t0, 1), "start": time.strftime("%H:%M:%S", time.localtime(t0)),
               "exit_latency_s": round(t_end - last_t, 2) if result in ("ok", "fail") else None,
               "db_after": DB_DIR.joinpath("onnxruntime.db").exists(), "db_dir_after": DB_DIR.exists(), "reg_after": reg_exists(),
               "parent_deviceid_same": parent_deviceid() == parent0, **{k: v for k, v in p.items() if k != "last_t"}}
        rows.write(json.dumps(row) + "\n")
        rows.flush()
        s = p.get("state", {})
        print(f"{a.label} {i} {result} exit={code} total={row['total_s']} lat={row['exit_latency_s']} loaded={p.get('loaded')} "
              f"net={s.get('network_modules')} tcp443={s.get('tcp_443')} db_in={s.get('db', {}).get('exists')} reg_in={s.get('registry')} "
              f"db_after={row['db_after']} reg_after={row['reg_after']} err={p.get('errors', [])[:1]}", flush=True)


if __name__ == "__main__":
    main()
