"""Entry point of the packaged desktop app (Media Encoder.app / Media Encoder.exe).

Starts the local encoder server on 127.0.0.1 and shows the UI in a native window
(pywebview: WKWebView on macOS, WebView2 on Windows). If the native window can't be
created, it falls back to the default browser, like `python3 server.py`.

Run from source to try it:  python3 packaging/app_main.py   (pip install pywebview)
"""
import os
import sys
import threading
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from encoder import sysutil  # noqa: E402


def _redirect_output():
    """A windowed app has no console (sys.stdout is None on Windows); keep a log file instead."""
    if sys.stdout is not None and sys.stdout.isatty():
        return
    try:
        path = os.path.join(sysutil.logs_dir(), "app.log")
        if os.path.exists(path) and os.path.getsize(path) > 2_000_000:   # keep one old log
            os.replace(path, path + ".1")
        log = open(path, "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = log
    except OSError:
        pass


def _running_jobs(server):
    q = server.QUEUE
    return sum(1 for j in q.list() if j["status"] in ("running", "queued")) if q else 0


def selftest():
    """`Media Encoder --selftest`: used by CI on the built app. Prints what the bundled
    app sees and exits non-zero unless ffmpeg with HAP and ProRes is usable."""
    import json
    from encoder.tools import capabilities
    from encoder.doctor import run_checks
    caps = capabilities()
    report = {"frozen": bool(getattr(sys, "frozen", False)), "app_root": sysutil.app_root(),
              "ffmpeg": caps.get("ffmpeg"), "bundled": caps.get("bundled"), "version": caps.get("version"),
              "hap": caps.get("hap"), "prores_ks": caps.get("prores_ks"), "zscale": caps.get("zscale"),
              "notchlc": caps.get("notchlc"), "nlc_host": caps.get("nlc_host"), "nlc_detail": caps.get("nlc_detail"),
              "checks": {c["id"]: c["status"] for c in run_checks()["checks"]}}
    try:
        import webview  # noqa: F401
        report["pywebview"] = True
    except Exception as e:
        report["pywebview"] = f"missing: {e}"
    text = json.dumps(report, indent=2)
    print(text)
    if os.environ.get("SELFTEST_OUT"):   # a windowed .exe has no stdout
        with open(os.environ["SELFTEST_OUT"], "w") as f:
            f.write(text)
    ok = caps.get("ffmpeg") and caps.get("hap") and caps.get("prores_ks") and caps.get("zscale")
    if getattr(sys, "frozen", False):
        ok = ok and caps.get("bundled") and report["pywebview"] is True
    return 0 if ok else 1


def _bind_drop(window):
    """Finder/Explorer drag and drop. Browsers hide dropped files' paths, but pywebview
    hands them to Python (pywebviewFullPath); pass them to the page's addPaths()."""
    import json
    from webview.dom import DOMEventHandler

    def ignore(e):
        pass

    def on_drop(e):
        files = (e.get("dataTransfer") or {}).get("files") or []
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        if paths:
            window.evaluate_js(f"window.addDroppedPaths && window.addDroppedPaths({json.dumps(paths)})")

    try:
        doc = window.dom.document
        doc.events.dragenter += DOMEventHandler(ignore, True, True)
        doc.events.dragover += DOMEventHandler(ignore, True, True, debounce=500)
        doc.events.drop += DOMEventHandler(on_drop, True, True)
    except Exception as e:   # older pywebview: no drop support, the page still works
        print("drag and drop unavailable:", e)


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    _redirect_output()
    import server

    import time
    browser_only = "--browser" in sys.argv
    print(f"\n=== Media Encoder {server.app_version()} started {time.strftime('%Y-%m-%d %H:%M:%S')} "
          f"args={sys.argv[1:]} frozen={getattr(sys, 'frozen', False)}")
    srv, url = server.start()
    if srv is not None:
        threading.Thread(target=srv.serve_forever, daemon=True, name="http").start()

    if not browser_only:
        try:
            import webview
        except Exception as e:   # not bundled / not installed
            print("pywebview unavailable, using the browser:", e)
            webview = None
        if webview is not None:
            try:
                window = webview.create_window("Media Encoder", url, width=1400, height=920,
                                               min_size=(900, 600), background_color="#0e1013")

                def on_closing():
                    n = _running_jobs(server)
                    if n:
                        return window.create_confirmation_dialog(
                            "Quit Media Encoder?",
                            f"{n} job{'s' if n != 1 else ''} still queued or running. Quitting stops "
                            "them and deletes their unfinished files.")
                    return True
                window.events.closing += on_closing
                print("opening the app window (pywebview", getattr(webview, "__version__", "?"), ")")
                webview.start(_bind_drop, window, private_mode=False,
                              storage_path=os.path.join(sysutil.data_dir(), "webview"))
                print("app window closed")
                server.shutdown()
                return
            except Exception as e:
                import traceback
                print("native window failed, using the browser:", e)
                traceback.print_exc()

    print("opening the UI in the default browser:", "--browser given" if browser_only else "no app window")
    webbrowser.open(url)
    if srv is None:
        return   # another instance serves the UI
    print(f"Media Encoder UI: {url}")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
