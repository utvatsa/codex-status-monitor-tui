import datetime
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import helpers
from cust_codex_status import contributions as local, data, report
from cust_codex_status.views import make_options
from cust_codex_status.web.bridge import snapshot


def event(ts, end, total, last=5, pool="codex"):
    def usage(n):
        return dict(total_tokens=n) if n is not None else None
    limits = dict(limit_id=pool, primary=dict(window_minutes=300, resets_at=end, used_percent=5),
                  secondary=dict(window_minutes=10080, resets_at=end, used_percent=2))
    return helpers.jline(timestamp=datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat(),
                         type="event_msg", payload=dict(type="token_count", rate_limits=limits,
                         info=dict(total_token_usage=usage(total), last_token_usage=usage(last))))


class LocalTests(unittest.TestCase):
    def test_boundaries_delta_reset_and_repeat(self):
        end = 2000000
        lines = [event(end-18001, end, 100), event(end-18000, end, 105),
                 event(end-120, end, 105), event(end-119, end, 112),
                 event(end-118, end, 3, 3), event(end-117, end, None),
                 event(end-117, end, None), event(end, end, 200)]
        records = local.events(io.BytesIO("\n".join(lines).encode()))
        self.assertEqual([v[-1] for k, _, _, v in records if k[1] == "primary"], [5, 7, 3, 5])
        self.assertEqual(sum(v[-1] for k, _, _, v in records if k[1] == "secondary"), 25)
        self.assertIsNone(records[0][-1][1])

    def test_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "Library/Application Support/JetBrains/IntelliJIdea2026.2/aia-task-history"
            base.mkdir(parents=True)
            uid = helpers.row()["session_id"]
            sid = uid[::-1]
            p = base / (uid + ".agentsession")
            p.write_text("acp.codex-fixture:" + sid)
            titles = Path(tmp) / ".claude/ide-chat-title-requests/chats.tsv"
            titles.parent.mkdir(parents=True)
            titles.write_text(f"0\t{uid}\ttrue\tExact  title · 1\n")
            self.assertEqual(local.bridge(tmp, {sid}), {sid: "Exact  title · 1"})
            (base / (uid.replace("1", "9") + ".agentsession")).write_text(p.read_text())
            self.assertEqual(local.bridge(tmp, {sid}), {})

    def test_replaced_and_linked_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "source"
            p.write_text("one")
            key = local.signature(p)
            def replace(stream):
                p.rename(p.with_suffix(".old"))
                p.write_text("two")
            with self.assertRaises(OSError):
                local.checked(p, key, replace)
            link = p.with_suffix(".link")
            link.symlink_to(p)
            with self.assertRaises(OSError):
                local.metadata(link, 512)

    def test_entrypoint_mirror_and_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            helpers.make_home(tmp, sessions=2)
            root = Path(tmp) / ".codex"
            now = int(time.time())
            for path in root.rglob("rollout*"):
                lines = path.read_text().splitlines()
                path.write_text("\n".join([lines[0], lines[1], lines[3], lines[5], event(now-1000, now+50, 100)]))
            mirror = root / "archived_sessions" / path.name
            mirror.parent.mkdir()
            mirror.write_bytes(path.read_bytes())
            for p in root.rglob("rollout*"):
                os.utime(p, (now-8000, now-8000))
            env = dict(os.environ, HOME=tmp, CODEX_HOME=str(root))
            def run(flag):
                return subprocess.check_output([helpers.TOOL, "-A", flag], env=env, text=True)
            raw = json.loads(run("--json"))
            self.assertEqual(len(raw["sessions"]), 2)
            self.assertIn("observed tokens", run("--no-tui"))
            with patch.object(data, "CODEX", str(root)), patch.object(data, "HOME", tmp), patch.object(data, "ps_table", return_value={}):
                opts = make_options(level=95)
                snap = snapshot(report.fetch(opts), opts)
                expired = {}
                local.annotate([], expired, now+50)
                self.assertEqual(expired["local"]["windows"], [])
            self.assertEqual(raw["local"], snap["usage"]["local"])
            for session in snap["sessions"]:
                self.assertEqual([m["percent"] for m in session["windowShares"]], [50, 50])
                self.assertEqual([m["tokens"] for m in session["windowShares"]], [5, 5])
            self.assertEqual(len(raw["local"]["windows"]), 2)
            for w in raw["local"]["windows"]:
                self.assertTrue(w["stale"])
                self.assertEqual(w["total"], 10)
                self.assertEqual([c["share_pct"] for c in w["chats"]], [50, 50])
                self.assertIn(w["chats"][0]["pill"], raw["sessions"][0]["pills"])

    def test_weekly_primary_nested_models_and_pools(self):
        now = int(time.time())
        with tempfile.TemporaryDirectory() as tmp:
            helpers.make_home(tmp, sessions=3)
            root = Path(tmp) / ".codex"
            paths = sorted(root.rglob("rollout*"))
            parent = data.sid_of(str(paths[0]))
            for i, path in enumerate(paths):
                lines = path.read_text().splitlines()
                header = json.loads(lines[0])
                if i == 1:
                    header["payload"]["source"] = {"subagent": {"thread_spawn": {"parent_thread_id": parent}}}
                record = json.loads(event(now-1, now+500, 13, pool="other" if i == 2 else "codex"))
                limits = record["payload"]["rate_limits"]
                limits["primary"] = limits.pop("secondary")
                record["payload"]["info"]["last_token_usage"] = dict(input_tokens=10, cached_input_tokens=6,
                    output_tokens=3, reasoning_output_tokens=1, total_tokens=13)
                path.write_text("\n".join([json.dumps(header), lines[3], json.dumps(record)]))
            usage = {}
            with patch.object(data, "CODEX", str(root)), patch.object(data, "HOME", tmp):
                local.annotate([], usage, now)
            main, other = usage["local"]["windows"]
            self.assertEqual((main["slot"], main["window_minutes"], main["total"], other["total"]), ("primary", 10080, 26, 13))
            child = main["chats"][1]
            self.assertEqual((child["parent_id"], child["cached_input_tokens"], child["reasoning_output_tokens"]), (parent, 6, 1))
            self.assertTrue(child["models"])

    def test_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(data, "CODEX", tmp), patch.object(data, "HOME", tmp):
            rows, usage = [helpers.row()], {}
            local.annotate(rows, usage)
            self.assertEqual(rows[0]["pills"], ["Window tokens unavailable"])
            self.assertIsNone(usage["local"]["quota_debit"])
