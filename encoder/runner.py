"""Run an ffmpeg plan with progress reporting and cancellation."""
import os
import subprocess
import threading
import time

from .errors import explain
from .sysutil import no_window_kwargs, popen_kwargs, stop_process
from .tools import clean_env

TEXT = {"text": True, "encoding": "utf-8", "errors": "replace"}


class RunResult:
    def __init__(self):
        self.ok = False
        self.returncode = None
        self.error = ""
        self.stderr = ""
        self.elapsed = 0.0
        self.used_fallback = False
        self.outputs = []
        self.hint = ""          # plain-language explanation of the error, if we recognise it


def _parse_progress(line, state):
    if "=" not in line:
        return
    k, _, v = line.partition("=")
    k, v = k.strip(), v.strip()
    if k == "out_time_us" or k == "out_time_ms":
        # ffmpeg historically mislabels out_time_ms (it is microseconds)
        try:
            state["out_time"] = max(0.0, int(v) / 1_000_000.0)
        except ValueError:
            pass
    elif k == "frame":
        try:
            state["frame"] = int(v)
        except ValueError:
            pass
    elif k == "fps":
        try:
            state["fps"] = float(v)
        except ValueError:
            pass
    elif k == "speed":
        state["speed"] = v
    elif k == "total_size":
        try:
            state["size"] = int(v)
        except ValueError:
            pass
    elif k == "progress":
        state["stage"] = v   # 'continue' | 'end'


def _cancel_watch(procs, cancel_event, flag):
    """Stop `procs` as soon as cancel is pressed, without waiting for ffmpeg's next
    progress line (an 8K ProRes 4444 frame can take seconds)."""
    if cancel_event is None:
        return None

    def loop():
        while any(p.poll() is None for p in procs):
            if cancel_event.wait(0.2):
                flag.append(True)
                for p in procs:
                    stop_process(p)
                return
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return t


def run(args, duration, on_progress=None, cancel_event=None, fallback_args=None):
    """Run ffmpeg. `duration` in seconds is used to compute percent."""
    res = RunResult()
    t0 = time.time()
    attempt_args = [args] + ([fallback_args] if fallback_args else [])
    for i, a in enumerate(attempt_args):
        rc, err, cancelled = _run_once(a, duration, on_progress, cancel_event)
        res.returncode = rc
        res.stderr = err
        if cancelled:
            res.error = "Cancelled"
            break
        if rc == 0:
            res.ok = True
            res.used_fallback = i > 0
            break
        # failed: try fallback (if any) unless cancelled
        if i + 1 < len(attempt_args):
            if on_progress:
                on_progress({"note": "Hardware encoder failed, retrying with software encoder.", "percent": 0})
            continue
        res.error = _short_error(err)
        res.hint = explain(err)
    res.elapsed = time.time() - t0
    return res


def _short_error(stderr):
    lines = [l for l in (stderr or "").strip().splitlines() if l.strip()]
    if not lines:
        return "ffmpeg failed"
    return lines[-1][:400]


def _run_once(args, duration, on_progress, cancel_event):
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            bufsize=1, env=clean_env(), **TEXT, **popen_kwargs())
    state = {"out_time": 0.0, "frame": 0, "fps": 0.0, "speed": "", "size": 0, "stage": ""}
    err_buf = []

    def read_err():
        for line in proc.stderr:
            err_buf.append(line)
    t = threading.Thread(target=read_err, daemon=True)
    t.start()

    stopped = []
    _cancel_watch([proc], cancel_event, stopped)
    last_emit = 0.0
    t_start = time.time()
    try:
        for line in proc.stdout:
            if stopped:
                break
            _parse_progress(line, state)
            now = time.time()
            if state["stage"] in ("continue", "end") and (now - last_emit > 0.25 or state["stage"] == "end"):
                last_emit = now
                state["stage"] = ""
                pct = min(99.9, 100.0 * state["out_time"] / duration) if duration else 0.0
                eta = None
                if pct > 0.5:
                    elapsed = now - t_start
                    eta = elapsed * (100.0 - pct) / pct
                if on_progress:
                    on_progress({"percent": round(pct, 1), "frame": state["frame"], "fps": state["fps"],
                                 "speed": state["speed"], "size": state["size"], "eta": eta})
    except Exception:
        pass
    finally:
        pass
    proc.wait()
    t.join(timeout=2)
    cancelled = bool(stopped)
    if cancelled:
        return -1, "".join(err_buf), True
    return proc.returncode, "".join(err_buf), False


def run_pipeline(pipeline, duration, nb_frames, on_progress=None, cancel_event=None):
    """Run a producer | consumer pipeline (ffmpeg -> nlc-host), optionally preceded by a 'pre' command.
    Progress comes from the consumer's stderr lines 'frame=N/M'."""
    res = RunResult()
    t0 = time.time()
    env = clean_env()
    try:
        if pipeline.get("pre"):
            pre = subprocess.run(pipeline["pre"], capture_output=True, env=env, **TEXT, **no_window_kwargs())
            if pre.returncode != 0:
                res.error = _short_error(pre.stderr) or "audio extraction failed"
                res.hint = explain(pre.stderr)
                res.stderr = pre.stderr
                return res
        prod = subprocess.Popen(pipeline["producer"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=env, **popen_kwargs())
        cons = subprocess.Popen(pipeline["consumer"], stdin=prod.stdout, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, bufsize=1, env=env, **TEXT, **popen_kwargs())
        prod.stdout.close()   # let the consumer own the read end

        prod_err = []
        def read_prod_err():
            for line in prod.stderr:
                prod_err.append(line.decode(errors="replace"))
        t = threading.Thread(target=read_prod_err, daemon=True)
        t.start()

        cons_err = []
        stopped = []
        _cancel_watch([prod, cons], cancel_event, stopped)
        last_emit = 0.0
        for line in cons.stderr:
            cons_err.append(line)
            if stopped:
                break
            if line.startswith("frame="):
                try:
                    cur = int(line[6:].split("/")[0])
                except ValueError:
                    continue
                now = time.time()
                if now - last_emit > 0.25 and on_progress:
                    last_emit = now
                    total = nb_frames or 0
                    pct = min(99.9, 100.0 * cur / total) if total else 0.0
                    elapsed = now - t0
                    eta = elapsed * (100.0 - pct) / pct if pct > 0.5 else None
                    on_progress({"percent": round(pct, 1), "frame": cur, "fps": round(cur / elapsed, 1) if elapsed else 0.0,
                                 "speed": "", "eta": eta})
        cons.wait()
        prod.wait()
        t.join(timeout=2)
        res.returncode = cons.returncode
        res.stderr = "".join(cons_err) + "".join(prod_err)
        if stopped:
            res.error = "Cancelled"
        elif cons.returncode == 0 and prod.returncode == 0:
            res.ok = True
        else:
            tail = [l for l in cons_err if "FAILED" in l or "error" in l.lower()]
            res.error = (tail[-1].strip() if tail else "") or _short_error("".join(prod_err)) or "pipeline failed"
            res.hint = explain(res.stderr)
    except Exception as e:
        res.error = str(e)
    finally:
        for tmp in pipeline.get("temp", []):
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass
    res.elapsed = time.time() - t0
    return res
