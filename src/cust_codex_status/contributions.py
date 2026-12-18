"""Local observations only. A limit snapshot is not an invoice or an account join."""
import json
import os
import re
import stat
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from . import data
from .util import iso_ts

FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "total_tokens")
UUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
COVERAGE = ("Local Codex token_count events only · share of observed tokens, not quota. "
            "Account and exact debits unavailable. Cached input and reasoning are subsets. "
            "Dot Work and ordinary ChatGPT usage unavailable / not comparable.")


def signature(path):
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        raise OSError("untrusted file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def checked(path, key, reader):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (info.st_dev, info.st_ino) != key[:2] or signature(path) != key:
            raise OSError("changed source")
        result = reader(stream)
        if signature(path) != key:
            raise OSError("changed source")
        return result


def metadata(path, cap):
    key = signature(path)
    if key[2] > cap:
        raise OSError("oversized metadata")
    return checked(path, key, lambda f: f.read(cap + 1).decode())


def bridge(home, wanted):
    owners, names = defaultdict(set), defaultdict(set)
    base = Path(home) / "Library/Application Support/JetBrains"
    try:
        versions = [(tuple(map(int, m.groups())), p) for p in base.glob("IntelliJIdea*")
                    if (m := re.fullmatch(r"IntelliJIdea(\d+)\.(\d+)", p.name)) and not p.is_symlink()
                    and (p / "aia-task-history").is_dir()]
        if not versions:
            return {}
        root = max(versions)[1] / "aia-task-history"
        if root.is_symlink():
            return {}
        for path in root.glob("*.agentsession"):
            if not UUID.fullmatch(path.stem):
                continue
            try:
                agent, _, sid = metadata(path, 512).strip().partition(":")
            except (OSError, UnicodeError):
                continue
            if sid in wanted and re.fullmatch(r"acp\.codex(?:-[a-z0-9-]+)?", agent):
                owners[sid].add(path.stem)
        if not owners:
            return {}
        for line in metadata(Path(home) / ".claude/ide-chat-title-requests/chats.tsv", 8388608).splitlines():
            parts = line.split("\t", 3)
            if len(parts) == 4 and parts[2] in ("true", "false") and parts[3].strip() and parts[3].isprintable():
                names[parts[1]].add(parts[3])
    except (OSError, UnicodeError):
        return {}
    return {sid: next(iter(names[uid])) for sid, ids in owners.items() if len(ids) == 1
            for uid in ids if len(names[uid]) == 1}


def counts(obj):
    if not isinstance(obj, dict):
        return None
    values = [n if type(n) is int and 0 <= n < 2**63 else None for n in map(obj.get, FIELDS)]
    if values[-1] is None and values[0] is not None and values[2] is not None:
        values[-1] = values[0] + values[2]
    return values if values[-1] is not None else None


def events(stream):
    previous = model = previous_ts = None
    result = []
    seen = set()
    for line in stream:
        if b'"token_count"' not in line[:180] and b'"turn_context"' not in line[:100]:
            continue
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(event, dict) or not isinstance(p := event.get("payload"), dict):
            continue
        if event.get("type") == "turn_context":
            model = p.get("model") if isinstance(p.get("model"), str) else None
            continue
        if event.get("type") != "event_msg" or p.get("type") != "token_count":
            continue
        ts = iso_ts(event.get("timestamp"))
        info = p.get("info")
        if not ts or not isinstance(info, dict):
            continue
        total, last = counts(info.get("total_token_usage")), counts(info.get("last_token_usage"))
        key = ts, tuple(total or ()), tuple(last or ())
        if key in seen:
            continue
        seen.add(key)
        delta = last
        if total and previous:
            if total[-1] == previous[-1]:
                continue
            if total[-1] > previous[-1]:
                delta = [a-b if None not in (a, b) and a >= b else None for a, b in zip(total, previous)]
        baseline = previous_ts
        previous, previous_ts = total, ts
        rl = p.get("rate_limits")
        if not delta or not delta[-1] or not isinstance(rl, dict):
            continue
        for slot in ("primary", "secondary"):
            w = rl.get(slot)
            if not isinstance(w, dict):
                continue
            minutes, end = w.get("window_minutes"), w.get("resets_at")
            if type(minutes) is int and 0 < minutes <= 525600 and type(end) is int and end-60*minutes <= ts < end:
                pool = rl.get("limit_id")
                if isinstance(pool, str) and pool and pool.isprintable():
                    # A counter difference spanning a reset cannot safely be put in the new window.
                    measured = last if baseline is not None and baseline < end-60*minutes else delta
                    if measured and measured[-1]:
                        result.append(((pool, slot, minutes, end), ts, model, measured))
    return result


@lru_cache(maxsize=2048)
def observed(path, key):
    return checked(path, key, events)


def annotate(rows, usage, now=None, project=None):
    now = time.time() if now is None else now
    files = {}
    limits = (usage.get("utilization") or {}).get("limits") or []
    horizon = max([10080] + [limit["window_minutes"] for limit in limits]) * 60
    for path, stamp, _ in data.rollout_files():
        sid = data.sid_of(path)
        if UUID.fullmatch(sid) and stamp >= now-horizon and (stamp, path) > files.get(sid, (0, "")):
            files[sid] = stamp, path
    titles = bridge(data.HOME, set(files) | {r["session_id"] for r in rows})
    names = {k: v for k, v in data.session_index().items() if isinstance(v, str) and v.isprintable()}
    groups = defaultdict(dict)
    skipped = 0
    for sid, (_, path) in files.items():
        meta = data.head_meta(path)
        if project and project.lower() not in (path + " " + str(meta.get("cwd"))).lower():
            continue
        if meta.get("id") != sid or meta.get("forked_from_id"):
            skipped += 1
            continue
        try:
            records = observed(path, signature(path))
        except OSError:
            skipped += 1
            continue
        if not records:
            skipped += 1
        created = iso_ts(meta.get("timestamp")) if data.is_subagent_source(meta.get("source")) else None
        for key, ts, model, delta in records:
            if (created and ts < created) or not ts <= now < key[-1]:
                continue
            chat = groups[key].setdefault(sid, dict(session_id=sid, name=titles.get(sid) or names.get(sid) or sid,
                title_source="bridge" if sid in titles else "index" if sid in names else "id",
                surface="acp" if sid in titles else "subagent" if data.is_subagent_source(meta.get("source")) else
                data.entry_of(meta.get("source"), meta.get("originator")), models=[], last_seen=ts, **dict.fromkeys(FIELDS, 0)))
            chat["last_seen"] = max(ts, chat["last_seen"])
            chat["parent_id"] = data.parent_of(meta.get("source"))
            if model and model.isprintable() and model not in chat["models"]:
                chat["models"].append(model)
            for field, n in zip(FIELDS, delta):
                chat[field] = None if None in (chat[field], n) else chat[field] + n
    windows, badges = [], defaultdict(list)
    for (pool, slot, minutes, end), group in sorted(groups.items()):
        chats = sorted(group.values(), key=lambda c: (-c["total_tokens"], c["session_id"]))
        total = sum(c["total_tokens"] for c in chats)
        label = f"{pool} {slot} · {data.window_label(minutes)}"
        if sum(k[:3] == (pool, slot, minutes) for k in groups) > 1:
            label += time.strftime(" · %d %b %H:%M:%S", time.localtime(end))
        latest = max(c["last_seen"] for c in chats)
        stale = now-latest > 900
        for c in chats:
            c["share_pct"] = 100*c["total_tokens"]/total
            detail = " · ".join(f"{k} {c[f] if c[f] is not None else '—'}" for k, f in zip(("in","cached","out","reasoning"), FIELDS))
            c["detail"] = (c["surface"] or "source unknown") + " · " + detail + " · " + (", ".join(c["models"]) or "model unknown")
            c["pill"] = f"{label} · {c['total_tokens']:,} tokens · {c['share_pct']:.1f}%" + (" · stale" if stale else "")
            badges[c["session_id"]].append(c["pill"])
        windows.append(dict(label=label, period=data.window_label(minutes), limit_id=pool, slot=slot, window_minutes=minutes, resets_at=end,
                            start=end-minutes*60, last_seen=latest, stale=stale, total=total, chats=chats))
    for row in rows:
        sid = row["session_id"]
        if sid in titles:
            row.update(title=titles[sid], name=None, title_source="bridge")
        row["pills"] = badges[sid] or ["Window tokens unavailable"]
    usage["local"] = dict(windows=windows, coverage=COVERAGE + (" Project filter applied." if project else ""), skipped=skipped, account=None, quota_debit=None)
