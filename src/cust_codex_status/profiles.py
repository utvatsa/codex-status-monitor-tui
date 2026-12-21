"""Monitor profiles identify independent native CODEX_HOME roots, not Codex model profiles.

No authentication changes, no creation of native roots, no global account switch.
A process pins its selected root before any data access or web startup.
"""
import json
import os
import re
import sys
import zlib
from pathlib import Path

from . import config

NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")


def inside(root, path):
    try:
        return os.path.commonpath((str(root), os.path.realpath(path))) == str(root)
    except (OSError, ValueError):
        return False


def _account_identity(root):
    # Only decode existing non-secret account claims via the same bounded auth
    # reader the monitor already uses; never print auth data or invent identities.
    from .contributions import metadata
    from .data import jwt_claims
    try:
        path = Path(root) / "auth.json"
        if not inside(root, path):
            return None
        auth = json.loads(metadata(path, 1048576))
        claims = jwt_claims(auth.get("tokens", {}).get("id_token", ""))
        api = claims.get("https://api.openai.com/auth") or {}
        return (api.get("chatgpt_account_id"), claims.get("sub"), claims.get("email"))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def discover(home=None, env=None):
    """Single legacy root is available even when empty. Other roots are registered
    explicitly, or a conventionally named Work root is discovered if its account
    identity is demonstrably different. Do not infer profiles from backup folders.
    """
    home = Path(home or config.HOME)
    env = os.environ if env is None else env
    registry = home / ".config/cust-codex-status/profiles.json"
    if registry.exists():
        try:
            raw = json.loads(registry.read_text())
            entries = raw["profiles"]
        except (OSError, KeyError, TypeError, ValueError) as e:
            raise ValueError("invalid profiles.json; expected a profiles object") from e
        if not isinstance(entries, dict) or not entries:
            raise ValueError("profiles.json must contain at least one named profile")
    else:
        entries = {"personal": {"home": env.get("CODEX_HOME") or str(home / ".codex")}}
        # No scan of arbitrary similarly named directories or secrets beyond
        # the two documented independent roots.
        work = (home / ".codex-work").resolve()
        personal = Path(entries["personal"]["home"]).expanduser().resolve()
        if work != personal and work.is_dir() and (work / "auth.json").is_file():
            a, b = _account_identity(personal), _account_identity(work)
            if a and b and next((x != y for x, y in zip(a, b) if x and y), False):
                entries["work"] = {"home": str(work)}
    profiles, ports = {}, set()
    for name, spec in sorted(entries.items(), key=lambda p: (p[0] != "personal", p[0])):
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ValueError("invalid profile name; use 1–32 lowercase letters, digits, _ or -; start with a letter")
        if not isinstance(spec, dict) or not isinstance(spec.get("home"), str) or not spec["home"]:
            raise ValueError(f"profile {name} needs a home path")
        raw_home = spec["home"]
        expanded = str(home / raw_home[2:]) if raw_home.startswith("~/") else os.path.expanduser(raw_home)
        if not os.path.isabs(expanded):
            raise ValueError(f"profile {name} home must be absolute or start with ~/")
        root = str(Path(expanded).resolve())
        if registry.exists() and not Path(root).is_dir():
            raise ValueError(f"profile {name} home is not an existing directory")
        if any(inside(p["home"], root) or inside(root, p["home"]) for p in profiles.values()):
            raise ValueError(f"profile {name} overlaps another profile home")
        # Shared/symlinked native data would silently mix accounts. Reject it.
        for native in ("sessions", "archived_sessions", "auth.json", "session_index.jsonl", "models_cache.json", "config.toml"):
            p = Path(root) / native
            if p.is_symlink() and not inside(root, p):
                raise ValueError(f"profile {name} has shared native data: {native}")
        port = spec.get("port")
        if port is None:
            port = config.WEB_PORT if name == "personal" else 8820 + 21 * (zlib.crc32(name.encode()) % 100)
            while port in ports:
                port += 21
        if type(port) is not int or not 1024 <= port <= 65515 or port in ports:
            raise ValueError(f"profile {name} needs a unique port between 1024 and 65515")
        profiles[name] = dict(name=name, home=root, port=port)
        ports.add(port)
    return profiles


def choose(profiles, requested, interactive=False, input_fn=None, output=None):
    if requested:
        if requested not in profiles:
            raise ValueError(f"unknown profile {requested!r}; available: {', '.join(profiles)}")
        return profiles[requested]
    if len(profiles) == 1:
        return next(iter(profiles.values()))
    if not interactive:
        raise ValueError(f"choose --profile NAME: {', '.join(profiles)} (see --list-profiles)")
    output = output or sys.stderr
    input_fn = input_fn or input
    names = list(profiles)
    print("Choose Codex profile:", file=output)
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}", file=output)
    try:
        while True:
            print("Profile number or name (q to quit): ", end="", file=output, flush=True)
            answer = input_fn().strip().lower()
            if answer in ("q", "quit", "exit"):
                raise ValueError("profile selection cancelled")
            if answer in profiles:
                return profiles[answer]
            if answer.isdigit() and 1 <= int(answer) <= len(names):
                return profiles[names[int(answer)-1]]
            print("Invalid choice.", file=output)
    except (EOFError, KeyboardInterrupt):
        raise ValueError("profile selection cancelled") from None


def activate(selected, profiles):
    """Pin the root and monitor-only config for this process. All dashboards
    are independent processes and never mutate another's active profile."""
    from . import data
    config.PROFILE = selected["name"]
    config.PROFILE_HOMES = tuple(p["home"] for p in profiles.values())
    config.STRICT_PROFILE = len(profiles) > 1 or selected["home"] != str((Path(config.HOME) / ".codex").resolve()) or (Path(config.HOME) / ".codex-work").exists()
    config.CODEX = data.CODEX = selected["home"]
    config.USER_CONFIG = (config.BASE_USER_CONFIG if selected["name"] == "personal" else
                          str(Path(config.BASE_USER_CONFIG).parent / "profiles" / selected["name"] / "config.json"))
