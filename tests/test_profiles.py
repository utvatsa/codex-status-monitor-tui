"""Profile selection and isolation, using only disposable synthetic roots."""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from urllib.request import urlopen

import helpers
from cust_codex_status import config, data, profiles


def fake_auth(path, account):
    b64 = lambda v: base64.urlsafe_b64encode(json.dumps(v).encode()).decode().rstrip("=")
    claims = {"email": account + "@example.test", "sub": account,
              "https://api.openai.com/auth": {"chatgpt_account_id": account, "chatgpt_plan_type": "plus"}}
    path.write_text(json.dumps({"auth_mode": "chatgpt", "tokens": {"id_token": "x." + b64(claims) + ".x"}}))


def fixture(home):
    helpers.make_home(str(home), sessions=1)
    work_parent = home / "work-parent"
    helpers.make_home(str(work_parent), sessions=2)
    work = home / ".codex-work"
    shutil.move(str(work_parent / ".codex"), str(work))
    fake_auth(home / ".codex/auth.json", "personal-fixture")
    fake_auth(work / "auth.json", "work-fixture")
    for path in work.glob("sessions/*/*/*/*.jsonl"):
        path.write_text(path.read_text().replace('"used_percent":12.0', '"used_percent":47.0'))
    registry = home / ".config/cust-codex-status/profiles.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(json.dumps({"profiles": {"personal": {"home": "~/.codex"}, "work": {"home": "~/.codex-work"}}}))
    return registry


def env(home):
    result = dict(os.environ, HOME=str(home), NO_COLOR="1", CUST_CODEX_STATUS_WEB="1")
    result.pop("CODEX_HOME", None)
    return result


def run(home, *args):
    return subprocess.run([sys.executable, helpers.TOOL, *args], env=env(home),
                          capture_output=True, text=True, timeout=60)


class Profiles(unittest.TestCase):
    def test_one_profile_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            helpers.make_home(str(home))
            out = json.loads(run(home, "--list-profiles", "--json").stdout)
            self.assertEqual([(p["name"], p["port"]) for p in out["profiles"]], [("personal", 8765)])
            self.assertEqual(json.loads(run(home, "--json", "-A").stdout)["profile"], "personal")

    def test_selection_and_account_limits_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fixture(home)
            p = run(home, "--json")
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("choose --profile NAME", p.stderr)
            self.assertEqual(p.stdout, "")
            listed = json.loads(run(home, "--list-profiles", "--json").stdout)["profiles"]
            self.assertEqual([p["name"] for p in listed], ["personal", "work"])
            self.assertNotEqual(listed[0]["port"], listed[1]["port"])
            p = json.loads(run(home, "--profile", "personal", "--json", "-A").stdout)
            w = json.loads(run(home, "--profile", "work", "--json", "-A").stdout)
            self.assertEqual((p["profile"], w["profile"]), ("personal", "work"))
            self.assertEqual((p["account"]["email"], w["account"]["email"]), ("personal-fixture@example.test", "work-fixture@example.test"))
            self.assertEqual((len(p["sessions"]), len(w["sessions"])), (1, 2))
            a = p["usage"]["limits"][0]["percent"]
            b = w["usage"]["limits"][0]["percent"]
            self.assertEqual((a, b), (12, 47))
            self.assertIn("unknown profile", run(home, "--profile", "wrong", "--json").stderr)

    def test_auto_detection_only_distinct_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fixture(home).unlink()
            self.assertEqual(list(profiles.discover(home, {})), ["personal", "work"])
            shutil.copyfile(home / ".codex/auth.json", home / ".codex-work/auth.json")
            self.assertEqual(list(profiles.discover(home, {})), ["personal"])

    def test_selector_and_bad_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            registry = fixture(home)
            choices = profiles.discover(home, {})
            self.assertEqual(profiles.choose(choices, None, True, lambda: "2", io.StringIO())["name"], "work")
            with self.assertRaises(ValueError):
                profiles.choose(choices, None, True, lambda: "q", io.StringIO())
            registry.write_text(json.dumps({"profiles": {"personal": {"home": "~/.codex"}, "work": {"home": "~/.codex"}}}))
            with self.assertRaisesRegex(ValueError, "overlap"):
                profiles.discover(home, {})

    def test_only_verified_process_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            a, b = root + "/a", root + "/b"
            stdout = f"p1\nn{a}/state_5.sqlite\np2\nn{b}/state_5.sqlite\np3\nn{a}/state_5.sqlite\nn{b}/state_5.sqlite\np4\nn/tmp/random\n"
            processes = [{"pid": i} for i in range(1,5)]
            with mock.patch.object(config, "STRICT_PROFILE", True), mock.patch.object(config, "PROFILE_HOMES", (a,b)), mock.patch.object(data, "CODEX", a), mock.patch.object(data.subprocess, "run", return_value=mock.Mock(stdout=stdout)):
                self.assertEqual(data.profile_procs(processes), [{"pid": 1}])

    def test_profile_specific_settings_and_concurrent_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            fixture(home)
            self.assertEqual(run(home, "--profile", "work", "--set-window", "demo-model", "400k").returncode, 0)
            self.assertTrue((home / ".config/cust-codex-status/profiles/work/config.json").exists())
            self.assertFalse((home / ".config/cust-codex-status/config.json").exists())
            processes = []
            try:
                urls = []
                for name in ("personal", "work"):
                    proc = subprocess.Popen([sys.executable, helpers.TOOL, "--profile", name, "-A", "--web", "--no-tui", "--no-open", "--port", "0", "--web-idle", "30"], env=env(home), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    processes.append(proc)
                    line = proc.stdout.readline().strip()
                    self.assertIn("web view:", line)
                    urls.append(line.split("web view:", 1)[1].strip())
                self.assertNotEqual(*urls)
                self.assertNotEqual(run(home, "--release", "v0.3.0", "--web").returncode, 0)
                for name, url in zip(("personal", "work"), urls):
                    for _ in range(40):
                        try:
                            with urlopen(url + "api/state", timeout=3) as response:
                                state = json.load(response)
                            break
                        except OSError:
                            time.sleep(.25)
                    else:
                        self.fail("snapshot did not become ready")
                    self.assertEqual(state["profile"], name)
                    self.assertEqual(state["account"]["email"], name + "-fixture@example.test")
                    with urlopen(url + "api/releases", timeout=3) as response:
                        self.assertEqual(json.load(response)["versions"], {})
                    self.assertEqual(state["usage"]["limits"][0]["pct"], 12 if name == "personal" else 47)
                    self.assertIn("CODEX_HOME=", state["sessions"][0]["resume"])
            finally:
                for proc in processes:
                    proc.terminate()
                    proc.communicate(timeout=15)
