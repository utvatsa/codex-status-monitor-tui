"""Launch only explicitly pinned monitor releases. Never check out or install over the current tree."""
import importlib
import io
import json
from pathlib import Path
import re
import selectors
import subprocess
import sys
import tempfile
import threading
import zipfile

PACKAGE = "cust_codex_status"
ROOT = Path(__file__).resolve().parents[2]
RELEASES = {
    "v0.4.0": ("78277a9a7a6162839c72f5ab77dd648e418b0732", "18 Dec 2026"),
    "v0.3.0": ("80d5017e616b75136754623831f753c336571b00", "18 Dec 2026"),
    "v0.2.0": ("9cd12e9ef0caab58baddc01d64e4eaf1d73546e3", "31 Oct 2026"),
    "v0.1.0": ("0f133f3443fca0d0c59a46ada21ff702a88bfa41", "30 Oct 2026"),
}
_LOCK = threading.Lock()
_RUNNING = {}


def run(version, args):
    if version not in RELEASES or "--detach" in args or "--detached-child" in args:
        raise ValueError("Choose a listed release and run it in the foreground.")
    commit, date = RELEASES[version]
    git = ["git", "--no-replace-objects", "-C", str(ROOT)]
    if not (ROOT / ".git").exists():
        raise ValueError("Release switching requires a Git checkout.")
    actual = subprocess.check_output(git + ["rev-parse", "--verify", f"refs/tags/{version}^{{commit}}"],
                                     timeout=5, stderr=subprocess.DEVNULL).decode().strip()
    if actual != commit:
        raise ValueError("Release tag does not match its recorded commit.")
    raw = subprocess.check_output(git + ["archive", "--format=zip", commit, "src/" + PACKAGE],
                                  timeout=15, stderr=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory(prefix=PACKAGE + "-release-") as temp:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            archive.extractall(temp)
        src = Path(temp) / "src"
        # Only decorate the temporary copy. The original release supplies the UI and collector.
        strip = src / PACKAGE / "web/static/compare.js"
        with strip.open("a", encoding="utf-8") as stream:
            stream.write("\n;(()=>{function stamp(){const b=document.querySelector('.cmp');"
                         "if(b){const s=document.createElement('strong');s.textContent=" +
                         json.dumps(version + " · " + date) +
                         ";b.prepend(s)}}if(document.body)stamp();else document.addEventListener('DOMContentLoaded',stamp)})();\n")
        sys.path.insert(0, str(src))
        cli = importlib.import_module(PACKAGE + ".cli")
        return cli.main(args)


def launch(version):
    """One loopback server per selected release, automatically retired after inactivity."""
    if not isinstance(version, str) or version not in RELEASES:
        raise ValueError("Unknown release")
    with _LOCK:
        previous = _RUNNING.get(version)
        if previous and previous[0].poll() is None:
            return previous[1]
        child = subprocess.Popen([sys.executable, "-I", __file__, version, "--web", "--no-tui",
                                  "--no-open", "--port", "0", "--web-idle", "120"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        try:
            with selectors.DefaultSelector() as wait:
                wait.register(child.stdout, selectors.EVENT_READ)
                line = child.stdout.readline(256) if wait.select(20) else b""
            match = re.fullmatch(rb"cust-codex-status web view: (http://127\.0\.0\.1:[0-9]+/?)\s*", line)
            if not match:
                raise ValueError("Release could not start")
            url = match[1].decode().rstrip("/")
            _RUNNING[version] = (child, url)
            threading.Thread(target=child.wait, daemon=True).start()
            return url
        except Exception:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
            raise


def handle(handler, ask):
    if handler.headers.get("Origin") != "http://" + handler.headers.get("Host", "") or handler.headers.get("X-Monitor-Release") != "1":
        return handler._send(403, b"forbidden")
    try:
        url = launch(ask.get("version"))
    except (ValueError, OSError, subprocess.SubprocessError):
        return handler._send(400, b'{"error":"Release unavailable. Check local tags and web settings."}', "application/json")
    return handler._send(200, json.dumps({"url": url}).encode(), "application/json")


if __name__ == "__main__":
    try:
        sys.exit(run(sys.argv[1], sys.argv[2:]))
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile):
        sys.exit("Release unavailable. Check the installed Git checkout and pinned local tags.")
