import os

os.environ.setdefault("MALLOC_ARENA_MAX", "2")

import asyncio
import base64
import ctypes
import gc
import html
import io
import json
import logging
import random
import re
import shutil
import signal
import socket
import subprocess
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import aiohttp
from aiohttp import web

try:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
    from telegram.error import BadRequest
    from telegram.ext import (
        Application,
        ApplicationBuilder,
        CallbackQueryHandler,
        CommandHandler,
        ContextTypes,
        MessageHandler,
        filters,
    )
    HAS_TELEGRAM = True
except ImportError:
    HAS_TELEGRAM = False

# ==================== ALL SETTINGS HARDCODED HERE (NO RAILWAY VARIABLES NEEDED) ====================
ACCESS_KEY = "ishaxann1234"        # Netlify Dashboard API Key + Telegram Access Key
VNC_PASS = "ishaxann1234"          # noVNC + RealVNC Viewer Password
PORT = 8080                        # Railway Public Domain Target Port
NOVNC_INTERNAL_PORT = 6080         # Internal noVNC WebSocket/HTTP port (do not change)
NODE_NAME = "Ishaxann-Node"        # Display name on Landing Page & Dashboard
AUTO_START_CHROME = True           # Auto-boot Ultra-Light Chrome + VNC on container start/restart
TEXTBOX_ONLY_DEFAULT = True        # Hide IG chat feed & sidebar while sending (keeps RAM & CPU low)
SPAM_SHIELD_DEFAULT = False        # OFF by default: keeps IG MQTT send confirmations 100% intact
SHIELD_MIN_BYTES = 1800            # If manually enabled, only drops massive incoming payloads (>1800B)
AUTO_SLEEP_VNC_ON_SEND = True      # Auto-sleep x11vnc/noVNC when sending starts (frees CPU & RAM)
LEXICAL_PASTE_WAIT_SEC = 0.032     # Clean 32ms sync gap so IG Lexical registers pasted text before Enter
SEND_CONFIRM_WAIT_SEC = 0.045      # 45ms wait before confirming textbox cleared (real delivery only)
MAX_CONSECUTIVE_TIMEOUTS = 3       # Auto hard-restart Chrome after 3 consecutive TimeoutErrors/freezes
MAX_STUCK_SEND_STREAK = 4          # Auto-reload tab if 4 consecutive sends fail to clear the textbox
RAM_GUARD_PERCENT = 0.78           # Flush only when REAL active RAM hits 78% of container limit (~745 MB)
RAM_GUARD_FALLBACK_MB = 740        # Fallback threshold if container limit is unlimited
DOM_GROWTH_FLUSH_DELTA = 4500      # Flush only if DOM grows by +4500 nodes above clean baseline
MIN_MSGS_BEFORE_GUARD_FLUSH = 30   # Never thrash-reload on startup
MAX_NO_TEXTBOX_STREAK = 10         # Auto-unblock & reload if stuck on skeleton screen (~15s)
BOT_TOKEN = ""                     # Optional: paste Telegram Bot Token here if you also want TG panel
PROXY_URL = ""                     # Optional: paste HTTP/SOCKS proxy URL here if needed
CDP_HTTP_URL = "http://127.0.0.1:9222/json"

DATA_DIR = Path(
    "/data" if os.path.isdir("/data") and os.access("/data", os.W_OK) else str(Path(__file__).resolve().parent)
).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = DATA_DIR / "node_state_v19.json"
VAULT_FILE = DATA_DIR / "fleet_vault.json"
LEGACY_STATE_FILE = DATA_DIR / "panel_state_v18_5.json"

# Persistent Chrome profile on Railway Volume (/data/chrome-profile) for VPN + IG Login
RDP_PROFILE_DIR = DATA_DIR / "chrome-profile"

BG_EXECUTOR = ThreadPoolExecutor(max_workers=2)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

# ==================== MESSAGE PACKS ({target} auto-replaced) ====================
CUSTOM_SPAM_TEXT = (
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪\n\n\n"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪\n\n\n"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪\n\n\n"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪\n\n\n"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪\n\n\n"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪\n\n\n"
    "⌈{target}⌋ #𝙏𝙀𝙍𝘼 #𝘽𝘼𝘼𝙋 #𝙄𝙎𝙃𝘼𝙓𝘼𝙉𝙉 #𝙆𝙀𝙉𝙂 𓆰❤️𓆪"
)

_ATTACK_EMOJIS = ("♠️", "🚀", "❤️", "⚡", "❄️", "🧭", "🤢", "💐", "🥂", "💠", "🌠", "🎐", "♨️", "➿")
ATTACK_PACK = [
    "\n\n".join(
        [f" [ {{target}}  👞  ] Tᴇʀɪ Mᴀ Kᴏ Kᴜᴛɪʏᴀ Bᴀɴᴀ Kᴀʀ Cʜᴏᴅᴜɴɢᴀ -/--  ({em})"] * 12
    )
    for em in _ATTACK_EMOJIS
]

_NEWGEN_HEARTS = ("🤍", "🖤", "💜")
NEWGEN_PACK = [
    "\n\n\n\n\n\n\n".join(
        [f"[ {{target}} ] ɴᴇᴡ ɢᴇɴ ᴘɪʟʟᴀ ⃖‹{h}›⃗"] * 16
    )
    for h in _NEWGEN_HEARTS
]

_TIMER_CLOCKS = ("🕛", "🕐", "🕑", "🕒", "🕓", "🕔", "🕕", "🕖", "🕗", "🕘", "🕙", "🕚")
_TIMER_GAP = "\n" * 30
TIMER_PACK = [
    f"𓆩24:00:00:00 🕛𓆪 𝗕ᴀᴊ ɢʏᴇ 𝗧𝚎𝚛𝚒 [ {{target}} ] 𝗫ᴅᴀɪ 𝚛𝚞𝚔 𝙷𝚒𝗡ʏ 𝗥ᴀʜɪ ˣᵘᵈᵃⁱ ᵏᵃ ᵐᵈᶜ𓆩24:00:00:00 🕛𓆪"
    f"{_TIMER_GAP}"
    f"𓆩24:00:00:00 🕛𓆪 𝗕ᴀᴊ ɢʏᴇ 𝗧𝚎𝚛𝚒 [ {{target}} ] 𝗫ᴅᴀɪ 𝚛𝚞𝚔 𝙷𝚒𝗡ʏ 𝗥ᴀʜɪ ˣᵘᵈᵃⁱ ᵏᵃ ᵐᵈᶜ𓆩24:00:00:00 🕛𓆪"
]
for _i, _sec in enumerate(range(99, 36, -1)):
    _clk = _TIMER_CLOCKS[_i % len(_TIMER_CLOCKS)]
    _ts = f"23:59:59:{_sec:02d}"
    TIMER_PACK.append(
        f"𓆩{_ts} {_clk}𓆪 𝗕ᴀᴊ ɢʏᴇ 𝗧𝚎𝚛𝚒 [ {{target}} ] 𝗫ᴅᴀɪ 𝚛𝚞𝚔 𝙷𝚒𝗡ʏ 𝗥ᴀʜɪ ˣᵘᵈᵃⁱ ᵏᵃ ᵐᵈᶜ 𓆩{_ts} {_clk}𓆪"
        f"{_TIMER_GAP}"
        f"𓆩{_ts} {_clk}𓆪 𝗕ᴀᴊ ɢʏᴇ 𝗧𝚎𝚛𝚒 [ {{target}} ] 𝗫ᴅᴀɪ 𝚛𝚞𝚔 𝙷𝚒𝗡ʏ 𝗥ᴀʜɪ ˣᵘᵈᵃⁱ ᵏᵃ ᵐᵈᶜ 𓆩{_ts} {_clk}𓆪"
    )
TIMER_PACK.append(
    f"𓆩00:00:00:00 🕓𓆪 𝗕ᴀᴊ ɢʏᴇ 𝗧𝚎𝚛𝚒 [ {{target}} ] 𝗫ᴅᴀɪ 𝚛𝚞𝚔 𝙷𝚒𝗡ʏ 𝗥ᴀʜɪ ˣᵘᵈᵃⁱ ᵏᵃ ᵐᵈᶜ 𓆩00:00:00:00 🕓𓆪"
    f"{_TIMER_GAP}"
    f"𓆩00:00:00:00 🕓𓆪 𝗕ᴀᴊ ɢʏᴇ 𝗧𝚎𝚛𝚒 [ {{target}} ] 𝗫ᴅᴀɪ 𝚛𝚞𝚔 𝙷𝚒𝗡ʏ 𝗥ᴀʜɪ ˣᵘᵈᵃⁱ ᵏᵃ ᵐᵈᶜ 𓆩00:00:00:00 🕓𓆪"
)
TIMER_PACK.append(
    "𝗔ᴩɴɪ 𝗫ᴅᴀɪ 𝙺𝚒 𝚝𝚒𝚖𝚎 𝗗𝗘𝗞𝗛                                           𝐈sʜᴀxᴀɴɴ 𝗔𝚋𝚋ᴜ 𝕟𝕖 𝔾𝕩ɴD 𝐅𝐀𝐃 ᴅɪ🚬 ⛩️"
)

MESSAGE_PACKS = {
    "Attack": ATTACK_PACK,
    "NewGen": NEWGEN_PACK,
    "Timer": TIMER_PACK,
    "Original": [CUSTOM_SPAM_TEXT],
    "All Mix": ATTACK_PACK + NEWGEN_PACK + TIMER_PACK + [CUSTOM_SPAM_TEXT],
}
PACK_ORDER = ("Attack", "NewGen", "Timer", "Original", "All Mix")

EMBEDDED_SPAM_EMOJIS = [
    "❤️", "🧡", "💛", "💚", "💙", "💜", "🩷", "🩵", "🤍", "🖤", "🩶",
]
ZERO_WIDTH_CHARS = ("\u200b", "\u200c", "\u200d")
SPAM_MODES = ("custom_list", "emoji_mix", "raw_target")

SPEED_PROFILES = {
    "Turbo Web": {"delay": 0.08, "burst": 35, "rest": 1.2, "cooldown": 90.0},
    "Fast Safe": {"delay": 0.28, "burst": 25, "rest": 2.0, "cooldown": 120.0},
    "Stealth 24/7": {"delay": 1.00, "burst": 14, "rest": 5.0, "cooldown": 180.0},
}
PROFILE_ORDER = ("Turbo Web", "Fast Safe", "Stealth 24/7")
RELOAD_EVERY_OPTIONS = (30, 45, 70, 0)

# Safe media-only block: NEVER blocks /api/v1/* endpoints so IG Direct hydrates & sends cleanly
LITE_BLOCKED_URLS = [
    "*.mp4*", "*.webm*", "*.m4a*", "*.m3u8*", "*.mp3*", "*.ogg*",
    "*.jpg*", "*.jpeg*", "*.webp*", "*.gif*", "*.heic*", "*.avif*",
    "*.woff2*", "*.ttf*", "*.otf*",
    "*video*.cdninstagram.com*",
    "*scontent*.cdninstagram.com*",
    "*scontent*.fbcdn.net*",
    "*/logging_client_events*",
    "*/ajax/bz*",
    "*graph.instagram.com/logging*",
]

# ==================== UNIFIED NODE STATE ====================
NODE_STATE: dict = {
    "gc_link": "Current Tab",
    "last_gc_url": "",
    "target": "Not Set",
    "message_pack": "Attack",
    "spam_mode": "custom_list",
    "speed_profile": "Fast Safe",
    "reload_every": 70,
    "lite_media_block": True,
    "textbox_only_mode": TEXTBOX_ONLY_DEFAULT,
    "spam_shield": SPAM_SHIELD_DEFAULT,
    "running": False,
    "rdp_mode": True,
    "sent_count": 0,
    "missed_count": 0,
    "reload_count": 0,
    "chrome_restart_count": 0,
    "shield_dropped": 0,
    "error_count": 0,
    "dom_nodes": 0,
    "step_counter": 0,
    "start_ts": 0.0,
    "last_error": None,
    "last_alert_ts": 0.0,
    "auth_tg_users": [],
    "notify_chat_id": None,
}

RUNTIME = {
    "worker_task": None,
    "tg_bot": None,
    "tg_awaiting": {},
    "rdp_lock": None,
    "vnc_manual_wake_until": 0.0,
    "recent_send_ts": deque(maxlen=400),  # Rolling 10s real confirmed send timestamps
}

BROWSER_STATE = {
    "active": False,
    "booting": False,
    "vnc_active": False,
    "core_procs": [],
    "vnc_procs": [],
}


def _trim_memory() -> None:
    try:
        gc.collect()
    except Exception:
        pass
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def _record_confirmed_send() -> None:
    now = time.monotonic()
    dq = RUNTIME["recent_send_ts"]
    dq.append(now)
    cutoff = now - 10.0
    while dq and dq[0] < cutoff:
        dq.popleft()


def get_live_speed_mps() -> float:
    """Real-time confirmed messages/sec over the last 10 seconds (never fake/inflated)."""
    if not NODE_STATE["running"]:
        return 0.0
    now = time.monotonic()
    dq = RUNTIME["recent_send_ts"]
    cutoff = now - 10.0
    while dq and dq[0] < cutoff:
        dq.popleft()
    if not dq:
        return 0.0
    elapsed = min(10.0, max(1.0, now - NODE_STATE.get("start_ts", now)))
    return round(len(dq) / elapsed, 2)


def _is_tcp_open(host: str, port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _wait_tcp_open(host: str, port: int, max_wait: float = 8.0) -> bool:
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        if _is_tcp_open(host, port, timeout=0.35):
            return True
        time.sleep(0.25)
    return False


def get_container_ram_stats() -> tuple[float | None, float | None, float | None]:
    """Returns (working_set_mb, total_mb, limit_mb), excluding reclaimable Linux file cache."""
    try:
        cg2_cur = Path("/sys/fs/cgroup/memory.current")
        if cg2_cur.exists():
            total_b = int(cg2_cur.read_text().strip())
            max_p = Path("/sys/fs/cgroup/memory.max")
            limit_txt = max_p.read_text().strip() if max_p.exists() else "max"
            lim_mb = int(limit_txt) / (1024 * 1024) if limit_txt.isdigit() else None

            working_b = total_b
            stat_p = Path("/sys/fs/cgroup/memory.stat")
            if stat_p.exists():
                stats = {}
                for line in stat_p.read_text().splitlines():
                    parts = line.split()
                    if len(parts) == 2 and parts[1].isdigit():
                        stats[parts[0]] = int(parts[1])
                if "inactive_file" in stats:
                    working_b = max(0, total_b - stats["inactive_file"])
                elif "anon" in stats:
                    working_b = stats["anon"]

            return working_b / (1024 * 1024), total_b / (1024 * 1024), lim_mb

        cg1 = Path("/sys/fs/cgroup/memory/memory.usage_in_bytes")
        if cg1.exists():
            total_mb = int(cg1.read_text().strip()) / (1024 * 1024)
            return total_mb, total_mb, None
    except Exception:
        pass
    return None, None, None


def get_container_ram_str() -> str:
    work_mb, total_mb, lim_mb = get_container_ram_stats()
    shown_mb = work_mb if work_mb is not None else total_mb
    if shown_mb is None:
        return "N/A"
    if lim_mb is not None:
        return f"{shown_mb:.0f} / {lim_mb:.0f} MB"
    return f"{shown_mb:.0f} MB"


def is_ram_pressure_high() -> tuple[bool, str]:
    work_mb, _, lim_mb = get_container_ram_stats()
    if work_mb is None:
        return False, ""
    threshold = float(RAM_GUARD_FALLBACK_MB)
    if lim_mb is not None and lim_mb > 300:
        threshold = max(620.0, lim_mb * RAM_GUARD_PERCENT)
    if work_mb >= threshold:
        return True, f"{work_mb:.0f}MB >= {threshold:.0f}MB"
    return False, ""


def compute_staggered_reload_limit(base_reload: int) -> int:
    """Adds +/-15% stagger so multiple Railway nodes never reload at the exact same second."""
    if base_reload <= 0:
        return 0
    jitter = max(3, int(round(base_reload * 0.15)))
    return max(20, base_reload + random.randint(-jitter, jitter))


def save_state_to_disk() -> None:
    try:
        payload = {
            "gc_link": NODE_STATE["gc_link"],
            "last_gc_url": NODE_STATE["last_gc_url"],
            "target": NODE_STATE["target"],
            "message_pack": NODE_STATE["message_pack"],
            "spam_mode": NODE_STATE["spam_mode"],
            "speed_profile": NODE_STATE["speed_profile"],
            "reload_every": int(NODE_STATE["reload_every"]),
            "lite_media_block": bool(NODE_STATE["lite_media_block"]),
            "textbox_only_mode": bool(NODE_STATE["textbox_only_mode"]),
            "spam_shield": bool(NODE_STATE["spam_shield"]),
            "running": bool(NODE_STATE["running"]),
            "rdp_mode": bool(NODE_STATE["rdp_mode"]),
            "sent_count": int(NODE_STATE["sent_count"]),
            "reload_count": int(NODE_STATE["reload_count"]),
            "chrome_restart_count": int(NODE_STATE["chrome_restart_count"]),
            "error_count": int(NODE_STATE["error_count"]),
            "auth_tg_users": list(set(NODE_STATE.get("auth_tg_users", []))),
            "notify_chat_id": NODE_STATE.get("notify_chat_id"),
        }
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(STATE_FILE)
    except Exception as exc:
        logger.warning("Failed to save state: %s", exc)


def load_state_from_disk() -> None:
    if STATE_FILE.exists():
        try:
            saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                _apply_loaded_dict(saved)
                return
        except Exception as exc:
            logger.warning("Failed to load v19 state: %s", exc)
    if LEGACY_STATE_FILE.exists():
        try:
            raw = json.loads(LEGACY_STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw:
                first_uid = next(iter(raw))
                saved = raw[first_uid]
                if isinstance(saved, dict):
                    _apply_loaded_dict(saved)
                    if first_uid.isdigit() and saved.get("authenticated"):
                        NODE_STATE["auth_tg_users"] = [int(first_uid)]
                        NODE_STATE["notify_chat_id"] = saved.get("chat_id", int(first_uid))
        except Exception as exc:
            logger.warning("Failed to migrate v18.5 state: %s", exc)


def _apply_loaded_dict(saved: dict) -> None:
    profile = saved.get("speed_profile", "Fast Safe")
    if profile not in SPEED_PROFILES:
        profile = "Fast Safe"
    pack = saved.get("message_pack", "Attack")
    if pack not in MESSAGE_PACKS:
        pack = "Attack"
    try:
        reload_every = int(saved.get("reload_every", 70))
    except Exception:
        reload_every = 70
    if reload_every not in RELOAD_EVERY_OPTIONS:
        reload_every = 70
    mode = saved.get("spam_mode", "custom_list")
    if mode not in SPAM_MODES:
        mode = "custom_list"

    # Force spam_shield back to safe default (False) on v19.8 upgrade so v19.7 saved state doesn't keep it stuck ON
    NODE_STATE.update(
        {
            "gc_link": saved.get("gc_link", "Current Tab"),
            "last_gc_url": saved.get("last_gc_url", ""),
            "target": saved.get("target", "Not Set"),
            "message_pack": pack,
            "spam_mode": mode,
            "speed_profile": profile,
            "reload_every": reload_every,
            "lite_media_block": bool(saved.get("lite_media_block", True)),
            "textbox_only_mode": bool(saved.get("textbox_only_mode", TEXTBOX_ONLY_DEFAULT)),
            "spam_shield": SPAM_SHIELD_DEFAULT,
            "running": bool(saved.get("running", False)),
            "rdp_mode": bool(saved.get("rdp_mode", AUTO_START_CHROME)),
            "sent_count": int(saved.get("sent_count", 0) or 0),
            "reload_count": int(saved.get("reload_count", 0) or 0),
            "chrome_restart_count": int(saved.get("chrome_restart_count", 0) or 0),
            "error_count": int(saved.get("error_count", 0) or 0),
            "auth_tg_users": [int(u) for u in saved.get("auth_tg_users", []) if str(u).isdigit()],
            "notify_chat_id": saved.get("notify_chat_id"),
        }
    )


# ==================== ULTRA-LIGHT CHROMIUM + DETACHABLE VNC STACK ====================
def _find_chromium_bin() -> str:
    for candidate in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        path = shutil.which(candidate)
        if path:
            return path
    raise RuntimeError("Chromium binary not found. Check Dockerfile.")


def _clear_chromium_locks(profile_dir: Path) -> None:
    for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        lock_path = profile_dir / lock_name
        try:
            if lock_path.exists() or lock_path.is_symlink():
                lock_path.unlink()
        except Exception:
            pass


def _safe_pkill_names(exact_names: tuple[str, ...]) -> None:
    """Kills ONLY exact helper process names so main.py itself can NEVER be killed."""
    for name in exact_names:
        try:
            subprocess.run(
                ["pkill", "-9", "-x", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        except Exception:
            pass


def _kill_vnc_only(vnc_procs: list | None = None) -> None:
    for p in vnc_procs or []:
        try:
            if p and p.poll() is None:
                p.terminate()
        except Exception:
            pass
    if vnc_procs:
        time.sleep(0.35)
    for p in vnc_procs or []:
        try:
            if p and p.poll() is None:
                p.kill()
        except Exception:
            pass
    _safe_pkill_names(("websockify", "x11vnc"))
    _trim_memory()


def _start_vnc_only() -> list:
    """Starts x11vnc on 5900 (TCP Proxy) + websockify on 127.0.0.1:6080 (proxied via PORT 8080)."""
    _kill_vnc_only([])
    env = os.environ.copy()
    env["DISPLAY"] = ":99"
    env["TZ"] = "Asia/Kolkata"

    procs = []
    procs.append(
        subprocess.Popen(
            [
                "x11vnc",
                "-display",
                ":99",
                "-rfbport",
                "5900",
                "-forever",
                "-shared",
                "-noxdamage",
                "-defer",
                "40",
                "-wait",
                "40",
                "-passwd",
                VNC_PASS,
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    )
    _wait_tcp_open("127.0.0.1", 5900, max_wait=5.0)

    novnc_web = "/usr/share/novnc/" if os.path.isdir("/usr/share/novnc") else "/usr/share/novnc"
    procs.append(
        subprocess.Popen(
            [
                "websockify",
                f"--web={novnc_web}",
                f"127.0.0.1:{NOVNC_INTERNAL_PORT}",
                "127.0.0.1:5900",
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    )
    ready = _wait_tcp_open("127.0.0.1", NOVNC_INTERNAL_PORT, max_wait=6.0)
    logger.info(
        "[VNC] x11vnc (5900) + internal noVNC (127.0.0.1:%s) ready=%s.",
        NOVNC_INTERNAL_PORT,
        ready,
    )
    return procs


def _kill_browser_stack(core_procs: list | None = None, vnc_procs: list | None = None) -> None:
    all_procs = (vnc_procs or []) + (core_procs or [])
    for p in all_procs:
        try:
            if p and p.poll() is None:
                p.terminate()
        except Exception:
            pass
    if all_procs:
        time.sleep(0.5)
    for p in all_procs:
        try:
            if p and p.poll() is None:
                p.kill()
        except Exception:
            pass

    _safe_pkill_names(("chromium", "chrome", "chromium-browser", "websockify", "x11vnc", "fluxbox", "Xvfb"))

    _clear_chromium_locks(RDP_PROFILE_DIR)
    try:
        if os.path.exists("/tmp/.X99-lock"):
            os.remove("/tmp/.X99-lock")
    except Exception:
        pass
    _trim_memory()


def _start_chromium_stack(
    start_url: str = "https://www.instagram.com/direct/inbox/",
    with_vnc: bool = True,
) -> tuple[list, list]:
    _kill_browser_stack([], [])

    env = os.environ.copy()
    env["DISPLAY"] = ":99"
    env["TZ"] = "Asia/Kolkata"

    os.makedirs("/tmp/.X11-unix", exist_ok=True)
    try:
        os.chmod("/tmp/.X11-unix", 0o1777)
    except Exception:
        pass

    chromium_bin = _find_chromium_bin()
    core_procs = []

    xvfb = subprocess.Popen(
        ["Xvfb", ":99", "-screen", "0", "860x560x16", "-ac", "-nolisten", "tcp"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    core_procs.append(xvfb)

    socket_ready = False
    for _ in range(30):
        if os.path.exists("/tmp/.X11-unix/X99"):
            socket_ready = True
            break
        if xvfb.poll() is not None:
            raise RuntimeError("Xvfb exited unexpectedly during startup.")
        time.sleep(0.4)

    if not socket_ready:
        _kill_browser_stack(core_procs, [])
        raise RuntimeError("Timed out waiting for Xvfb socket :99.")

    core_procs.append(
        subprocess.Popen(
            ["fluxbox"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    )
    time.sleep(0.35)

    vnc_procs = _start_vnc_only() if with_vnc else []

    RDP_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    _clear_chromium_locks(RDP_PROFILE_DIR)

    chrome_cmd = [
        chromium_bin,
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--disable-software-rasterizer",
        "--disable-webgl",
        "--disable-webgl2",
        "--disable-3d-apis",
        "--disable-renderer-accessibility",
        "--disable-ipc-flooding-protection",
        "--disable-spell-checking",
        "--disable-background-networking",
        "--disable-client-side-phishing-detection",
        "--disable-hang-monitor",
        "--disable-prompt-on-repost",
        "--disable-domain-reliability",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        "--disable-notifications",
        "--mute-audio",
        "--disable-smooth-scrolling",
        "--disable-component-update",
        "--disable-breakpad",
        "--disable-sync",
        "--disable-default-apps",
        "--metrics-recording-only",
        "--no-pings",
        "--renderer-process-limit=1",
        "--process-per-site",
        "--disk-cache-size=33554432",
        "--media-cache-size=1048576",
        "--js-flags=--max-old-space-size=256",
        "--disable-features=Translate,BackForwardCache,MediaRouter,OptimizationHints,PaintHolding,CalculateNativeWinOcclusion,InterestFeedContentSuggestions,AutofillServerCommunication",
        "--window-size=860,560",
        "--window-position=0,0",
        f"--user-data-dir={str(RDP_PROFILE_DIR)}",
        "--remote-debugging-address=127.0.0.1",
        "--remote-debugging-port=9222",
    ]
    if PROXY_URL:
        chrome_cmd.append(f"--proxy-server={PROXY_URL}")
    chrome_cmd.append(start_url)

    core_procs.append(
        subprocess.Popen(
            chrome_cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    )
    logger.info(
        "[RDP] Ultra-Light Chromium launched (860x560x16, profile=%s, cdp=9222, vnc=%s).",
        RDP_PROFILE_DIR,
        "ON" if with_vnc else "SLEEP",
    )
    return core_procs, vnc_procs


# ==================== OPTIONAL WS SPAM SHIELD (OFF BY DEFAULT FOR MAX DELIVERY) ====================
JS_WS_SPAM_SHIELD_PRELOAD = f"""
(() => {{
  if (window.__ixWsShieldInstalled) return;
  window.__ixWsShieldInstalled = true;
  window.__ixShieldActive = false;
  window.__ixShieldDropped = 0;

  const MIN_DROP_BYTES = {SHIELD_MIN_BYTES};
  const OrigWS = window.WebSocket;
  if (!OrigWS) return;
  const origSend = OrigWS.prototype.send;

  function shouldDropMqttFrame(ws, data) {{
    if (!window.__ixShieldActive) return false;
    if (!(data instanceof ArrayBuffer)) return false;
    const len = data.byteLength;
    if (len <= MIN_DROP_BYTES) return false;

    const u8 = new Uint8Array(data);
    const b0 = u8[0];
    const pktType = (b0 >> 4) & 0x0f;
    if (pktType !== 3) return false;

    const qos = (b0 >> 1) & 0x03;
    let pos = 1;
    for (let i = 0; i < 4; i++) {{
      if (pos >= len) return false;
      const b = u8[pos++];
      if ((b & 0x80) === 0) break;
    }}
    if (pos + 2 > len) return false;
    const topicLen = (u8[pos] << 8) | u8[pos + 1];
    pos += 2;
    if (pos + topicLen > len) return false;

    if (qos === 1 && pos + 2 <= len && ws.readyState === 1) {{
      try {{
        origSend.call(ws, new Uint8Array([0x40, 0x02, u8[pos], u8[pos + 1]]));
      }} catch (e) {{}}
    }}
    window.__ixShieldDropped = (window.__ixShieldDropped || 0) + 1;
    return true;
  }}

  function wrapChatSocket(ws, urlStr) {{
    if (!/edge-chat|chat\\.instagram|mqtt|direct/i.test(urlStr || "")) return ws;
    const origAdd = ws.addEventListener.bind(ws);
    const origRemove = ws.removeEventListener.bind(ws);
    const listenerMap = new WeakMap();

    ws.addEventListener = function(type, listener, options) {{
      if (type === "message" && typeof listener === "function") {{
        const wrapped = function(ev) {{
          try {{
            if (shouldDropMqttFrame(ws, ev && ev.data)) return;
          }} catch (e) {{}}
          return listener.call(this, ev);
        }};
        listenerMap.set(listener, wrapped);
        return origAdd(type, wrapped, options);
      }}
      return origAdd(type, listener, options);
    }};

    ws.removeEventListener = function(type, listener, options) {{
      if (type === "message" && listenerMap.has(listener)) {{
        return origRemove(type, listenerMap.get(listener), options);
      }}
      return origRemove(type, listener, options);
    }};
    return ws;
  }}

  function ShieldedWebSocket(url, protocols) {{
    const ws = protocols !== undefined ? new OrigWS(url, protocols) : new OrigWS(url);
    return wrapChatSocket(ws, String(url || ""));
  }}
  ShieldedWebSocket.prototype = OrigWS.prototype;
  ShieldedWebSocket.CONNECTING = OrigWS.CONNECTING;
  ShieldedWebSocket.OPEN = OrigWS.OPEN;
  ShieldedWebSocket.CLOSING = OrigWS.CLOSING;
  ShieldedWebSocket.CLOSED = OrigWS.CLOSED;
  Object.setPrototypeOf(ShieldedWebSocket, OrigWS);

  window.WebSocket = ShieldedWebSocket;
}})();
"""


# ==================== PIPELINED CHROMIUM CDP CONTROLLER ====================
async def find_instagram_cdp_target(session: aiohttp.ClientSession) -> dict | None:
    try:
        async with session.get(CDP_HTTP_URL, timeout=aiohttp.ClientTimeout(total=4)) as resp:
            if resp.status != 200:
                return None
            targets = await resp.json()
    except Exception:
        return None

    pages = [
        t
        for t in targets
        if t.get("type") == "page"
        and t.get("webSocketDebuggerUrl")
        and not str(t.get("url", "")).startswith(("chrome-extension://", "devtools://"))
    ]
    if not pages:
        return None

    for t in pages:
        if "instagram.com/direct/t/" in str(t.get("url", "")):
            return t
    for t in pages:
        if "instagram.com" in str(t.get("url", "")):
            return t
    return pages[0]


async def wait_for_cdp_ready(timeout_sec: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    async with aiohttp.ClientSession() as session:
        while time.monotonic() < deadline:
            if await find_instagram_cdp_target(session):
                return True
            await asyncio.sleep(0.7)
    return False


class CDPPageController:
    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self.ws = ws
        self._req_id = 0

    async def _wait_for_id(self, target_id: int, method_label: str, timeout: float = 7.0) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise asyncio.TimeoutError(f"CDP timeout on {method_label}")
            msg = await self.ws.receive(timeout=rem)
            if msg.type == aiohttp.WSMsgType.TEXT:
                data = json.loads(msg.data)
                if data.get("method") == "Inspector.targetCrashed":
                    raise RuntimeError("Tab crashed (Aw, Snap!)")
                if data.get("id") == target_id:
                    if "error" in data:
                        raise RuntimeError(f"CDP error ({method_label}): {data['error']}")
                    return data.get("result", {})
            elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSE):
                raise ConnectionError("Chromium CDP WebSocket disconnected.")

    async def send(self, method: str, params: dict | None = None, timeout: float = 7.0) -> dict:
        self._req_id += 1
        cid = self._req_id
        payload = {"id": cid, "method": method}
        if params:
            payload["params"] = params
        await self.ws.send_json(payload)
        return await self._wait_for_id(cid, method, timeout=timeout)

    async def send_pipelined(self, commands: list[tuple[str, dict]], timeout: float = 7.0) -> dict:
        last_id = 0
        for method, params in commands:
            self._req_id += 1
            last_id = self._req_id
            await self.ws.send_json({"id": last_id, "method": method, "params": params})
        return await self._wait_for_id(last_id, commands[-1][0], timeout=timeout)

    async def evaluate(self, expression: str, timeout: float = 6.5):
        res = await self.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            timeout=timeout,
        )
        if "exceptionDetails" in res:
            desc = res["exceptionDetails"].get("text", "JS exception")
            raise RuntimeError(f"JS eval error: {desc}")
        return res.get("result", {}).get("value")

    async def install_ws_shield_on_new_doc(self) -> None:
        try:
            await self.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": JS_WS_SPAM_SHIELD_PRELOAD},
                timeout=5.0,
            )
        except Exception as exc:
            logger.debug("WS shield preload hook skipped: %s", exc)

    async def set_ws_shield_active(self, active: bool) -> None:
        flag = "true" if active else "false"
        try:
            await self.evaluate(f"window.__ixShieldActive = {flag};", timeout=3.0)
        except Exception:
            pass

    async def navigate(self, url: str) -> None:
        await self.send("Page.navigate", {"url": url}, timeout=10.0)

    async def reload(self, ignore_cache: bool = False) -> None:
        await self.send("Page.reload", {"ignoreCache": ignore_cache}, timeout=10.0)

    async def set_lite_network(self, enable: bool) -> None:
        try:
            await self.send("Network.enable", timeout=5.0)
            await self.send("Network.setBlockedURLs", {"urls": LITE_BLOCKED_URLS if enable else []}, timeout=5.0)
        except Exception:
            pass

    async def force_v8_gc(self) -> None:
        try:
            await self.send("HeapProfiler.collectGarbage", timeout=3.5)
        except Exception:
            pass

    async def click_point(self, x: float, y: float) -> None:
        await self.send_pipelined(
            [
                ("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1}),
                ("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1}),
            ]
        )

    async def press_enter(self) -> None:
        key_params = {
            "key": "Enter",
            "code": "Enter",
            "windowsVirtualKeyCode": 13,
            "nativeVirtualKeyCode": 13,
            "text": "\r",
            "unmodifiedText": "\r",
        }
        await self.send_pipelined(
            [
                ("Input.dispatchKeyEvent", {"type": "rawKeyDown", **key_params}),
                ("Input.dispatchKeyEvent", {"type": "char", **key_params}),
                (
                    "Input.dispatchKeyEvent",
                    {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13},
                ),
            ]
        )

    async def clear_focused_textbox(self) -> None:
        """Select-all + Backspace via CDP so stacked text (>1000 chars) can NEVER jam the Lexical box."""
        await self.send_pipelined(
            [
                ("Input.dispatchKeyEvent", {"type": "rawKeyDown", "modifiers": 2, "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65}),
                ("Input.dispatchKeyEvent", {"type": "keyUp", "modifiers": 2, "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65}),
                ("Input.dispatchKeyEvent", {"type": "rawKeyDown", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8}),
                ("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8}),
            ]
        )

    async def insert_text(self, text: str) -> None:
        await self.send("Input.insertText", {"text": text})

    async def screenshot_png(self) -> bytes:
        res = await self.send("Page.captureScreenshot", {"format": "png"}, timeout=15.0)
        return base64.b64decode(res["data"])


# ==================== ZERO-PAINT TEXTBOX-ONLY + VERIFIED LEXICAL HELPERS ====================
JS_RESTORE_PAGE = r"""
(() => {
  window.__ixShieldActive = false;
  const st1 = document.getElementById("ishaxann-textbox-only-css");
  if (st1) st1.remove();
  const st2 = document.getElementById("ishaxann-lite-css");
  if (st2) st2.remove();
  const hidden = document.querySelectorAll('[data-ix-hide="1"]');
  for (let i = 0; i < hidden.length; i++) hidden[i].removeAttribute("data-ix-hide");
  const kept = document.querySelectorAll('[data-ix-keep="1"]');
  for (let i = 0; i < kept.length; i++) kept[i].removeAttribute("data-ix-keep");
  return { restored: true };
})()
"""


def _js_inspect_page(textbox_only: bool) -> str:
    tb_flag = "true" if textbox_only else "false"
    return f"""
(() => {{
  const TEXTBOX_ONLY = {tb_flag};
  const url = window.location.href || "";

  if (!window.__ixHelpersReady) {{
    window.__ixHelpersReady = true;

    window.__ixGetBox = function() {{
      let el = window.__igBox;
      if (!el || !el.isConnected) {{
        el = document.querySelector('div[role="textbox"][contenteditable="true"]')
          || document.querySelector('div[aria-label*="Message"][contenteditable="true"]')
          || document.querySelector('[data-lexical-editor="true"][contenteditable="true"]');
        window.__igBox = el;
      }}
      return el;
    }};

    window.__ixBoxLen = function() {{
      const el = window.__ixGetBox();
      if (!el) return -1;
      return (el.innerText || el.textContent || "").trim().length;
    }};

    window.__ixPaste = function(text) {{
      const el = window.__ixGetBox();
      if (!el) return -1;
      el.focus();
      try {{
        const dt = new DataTransfer();
        dt.setData("text/plain", text);
        el.dispatchEvent(new ClipboardEvent("paste", {{
          clipboardData: dt,
          bubbles: true,
          cancelable: true
        }}));
      }} catch (e) {{}}
      return (el.innerText || el.textContent || "").trim().length;
    }};

    window.__ixCheckSend = function() {{
      const el = window.__ixGetBox();
      if (!el) return -1;
      const rem = (el.innerText || el.textContent || "").trim().length;
      if (rem === 0) return 0;
      const btns = document.querySelectorAll('div[role="button"], button');
      for (let i = 0; i < btns.length; i++) {{
        const t = (btns[i].innerText || "").trim().toLowerCase();
        if (t === "send") {{
          const r = btns[i].getBoundingClientRect();
          if (r.width > 10 && r.height > 10) {{
            return [r.left + r.width / 2, r.top + r.height / 2];
          }}
        }}
      }}
      return 1;
    }};
  }}

  function restoreFullUi() {{
    const st1 = document.getElementById("ishaxann-textbox-only-css");
    if (st1) st1.remove();
    const hidden = document.querySelectorAll('[data-ix-hide="1"]');
    for (let i = 0; i < hidden.length; i++) hidden[i].removeAttribute("data-ix-hide");
    const kept = document.querySelectorAll('[data-ix-keep="1"]');
    for (let i = 0; i < kept.length; i++) kept[i].removeAttribute("data-ix-keep");
  }}

  if (url.includes("/accounts/login") || url.includes("/challenge/")) {{
    window.__ixShieldActive = false;
    restoreFullUi();
    return {{ status: "login_required", url, dom_nodes: 0, shield_installed: !!window.__ixWsShieldInstalled, shield_dropped: window.__ixShieldDropped || 0 }};
  }}

  if (!document.getElementById("ishaxann-lite-css")) {{
    const st = document.createElement("style");
    st.id = "ishaxann-lite-css";
    st.textContent = `
      *, *::before, *::after {{
        animation: none !important;
        transition: none !important;
        scroll-behavior: auto !important;
        box-shadow: none !important;
        text-shadow: none !important;
        filter: none !important;
        backdrop-filter: none !important;
      }}
      img, video, svg, canvas {{
        visibility: hidden !important;
      }}
    `;
    (document.head || document.documentElement).appendChild(st);
  }}

  const btns = document.querySelectorAll('button, div[role="button"]');
  for (let i = 0; i < btns.length; i++) {{
    const b = btns[i];
    const t = (b.innerText || "").trim().toLowerCase();
    if (t === "not now" || t === "decline" || t === "dismiss") {{
      const r = b.getBoundingClientRect();
      if (r.width > 20 && r.height > 15) {{
        b.click();
        break;
      }}
    }}
  }}

  const dialogs = document.querySelectorAll('[role="dialog"], [role="alert"]');
  for (let i = 0; i < dialogs.length; i++) {{
    const txt = (dialogs[i].innerText || "").toLowerCase();
    if (
      txt.includes("try again later") ||
      txt.includes("restrict certain activity") ||
      txt.includes("can't send messages") ||
      txt.includes("cannot send messages") ||
      txt.includes("action blocked") ||
      txt.includes("temporarily blocked")
    ) {{
      return {{ status: "rate_limited", detail: (dialogs[i].innerText || "").slice(0, 140), url, dom_nodes: 0, shield_installed: !!window.__ixWsShieldInstalled, shield_dropped: window.__ixShieldDropped || 0 }};
    }}
  }}

  const selectors = [
    'div[role="textbox"][contenteditable="true"]',
    'div[aria-label="Message"][contenteditable="true"]',
    'div[aria-label*="Message"][contenteditable="true"]',
    '[data-lexical-editor="true"][contenteditable="true"]',
    'p[contenteditable="true"]'
  ];
  let el = null;
  for (let i = 0; i < selectors.length; i++) {{
    const found = document.querySelector(selectors[i]);
    if (found) {{
      const rect = found.getBoundingClientRect();
      if (rect.width > 20 && rect.height > 10) {{
        el = found;
        break;
      }}
    }}
  }}

  if (!el) {{
    if (!url.includes("/direct/t/")) restoreFullUi();
    return {{
      status: "no_textbox",
      url,
      dom_nodes: document.getElementsByTagName("*").length,
      shield_installed: !!window.__ixWsShieldInstalled,
      shield_dropped: window.__ixShieldDropped || 0
    }};
  }}

  let tbApplied = false;
  if (TEXTBOX_ONLY && url.includes("/direct/t/")) {{
    let composerRoot = el;
    let cur = el.parentElement;
    while (cur && cur !== document.body && cur !== document.documentElement) {{
      const hasFeed = cur.querySelector('[role="grid"], [role="row"], [aria-label*="Messages in conversation"], nav, [role="navigation"]');
      const rect = cur.getBoundingClientRect();
      if (hasFeed || rect.height > 250) break;
      composerRoot = cur;
      cur = cur.parentElement;
    }}

    if (composerRoot && composerRoot !== document.body && composerRoot !== document.documentElement) {{
      if (!document.getElementById("ishaxann-textbox-only-css")) {{
        const st = document.createElement("style");
        st.id = "ishaxann-textbox-only-css";
        st.textContent = `
          html, body {{
            background: #08080c !important;
            overflow: hidden !important;
          }}
          [data-ix-hide="1"] {{
            display: none !important;
            visibility: hidden !important;
            content-visibility: hidden !important;
            contain: strict !important;
            pointer-events: none !important;
            font-size: 0 !important;
            line-height: 0 !important;
          }}
        `;
        (document.head || document.documentElement).appendChild(st);
      }}

      let node = composerRoot;
      while (node && node !== document.body && node !== document.documentElement) {{
        node.setAttribute("data-ix-keep", "1");
        node.removeAttribute("data-ix-hide");
        const parent = node.parentElement;
        if (parent) {{
          const children = parent.children;
          for (let i = 0; i < children.length; i++) {{
            const sib = children[i];
            if (sib === node) continue;
            const tag = sib.tagName;
            if (tag === "STYLE" || tag === "SCRIPT" || tag === "LINK") continue;
            if (
              sib.getAttribute("role") === "dialog" ||
              sib.getAttribute("role") === "alert" ||
              sib.querySelector('[role="dialog"], [role="alert"]')
            ) {{
              continue;
            }}
            if (sib.getAttribute("data-ix-keep") !== "1") {{
              sib.setAttribute("data-ix-hide", "1");
            }}
          }}
        }}
        node = parent;
      }}

      const checkRect = el.getBoundingClientRect();
      if (checkRect.width > 20 && checkRect.height > 10) {{
        tbApplied = true;
      }} else {{
        restoreFullUi();
      }}
    }}
  }} else {{
    restoreFullUi();
  }}

  window.__igBox = el;
  const r = el.getBoundingClientRect();
  return {{
    status: "ready",
    url,
    textbox_only: tbApplied,
    dom_nodes: document.getElementsByTagName("*").length,
    shield_installed: !!window.__ixWsShieldInstalled,
    shield_dropped: window.__ixShieldDropped || 0,
    x: r.left + r.width / 2,
    y: r.top + r.height / 2
  }};
}})()
"""


def _js_call_paste(text: str) -> str:
    return f"window.__ixPaste ? window.__ixPaste({json.dumps(text, ensure_ascii=False)}) : -1"


JS_CALL_CHECK_SEND = "window.__ixCheckSend ? window.__ixCheckSend() : -1"
JS_CALL_BOX_LEN = "window.__ixBoxLen ? window.__ixBoxLen() : -1"


async def wait_for_textbox_ready(
    cdp: CDPPageController,
    textbox_only: bool = True,
    timeout_sec: float = 16.0,
) -> dict | None:
    deadline = time.monotonic() + timeout_sec
    expr = _js_inspect_page(textbox_only)
    while time.monotonic() < deadline:
        try:
            info = await cdp.evaluate(expr, timeout=5.5)
            if isinstance(info, dict) and info.get("status") in ("ready", "login_required", "rate_limited"):
                return info
        except Exception:
            pass
        await asyncio.sleep(0.6)
    return None


async def capture_browser_screenshot() -> tuple[bytes | None, str]:
    if not BROWSER_STATE["active"]:
        return None, "Chrome is OFF. Start Chrome RDP first."
    async with aiohttp.ClientSession() as session:
        target = await find_instagram_cdp_target(session)
        if not target:
            return None, "Chromium CDP not reachable yet."
        ws_url = target["webSocketDebuggerUrl"]
        cur_url = target.get("url", "unknown")
        async with session.ws_connect(ws_url, heartbeat=25, max_msg_size=0) as ws:
            cdp = CDPPageController(ws)
            await cdp.send("Page.enable")
            png_bytes = await cdp.screenshot_png()
            return png_bytes, cur_url


async def get_live_browser_url() -> str:
    if BROWSER_STATE["booting"]:
        return "Starting Chrome..."
    if not BROWSER_STATE["active"]:
        return "OFF"
    try:
        async with aiohttp.ClientSession() as session:
            target = await find_instagram_cdp_target(session)
            if not target:
                return "Booting CDP..."
            url = str(target.get("url", "about:blank"))
            return url[:56] + "..." if len(url) > 59 else url
    except Exception:
        return "CDP Unreachable"


def extract_thread_id(gc_link: str) -> str | None:
    cleaned = (gc_link or "").strip()
    if not cleaned or cleaned.lower() in ("current tab", "current", "not set"):
        return None
    match = re.search(r"/direct/t/(\d+)", cleaned)
    if match:
        return match.group(1)
    match_digits = re.search(r"(\d{12,})", cleaned)
    if match_digits:
        return match_digits.group(1)
    return None


def apply_anti_hash_entropy(text: str) -> str:
    salt = "".join(random.choice(ZERO_WIDTH_CHARS) for _ in range(random.randint(1, 3)))
    return f"{text}{salt}"


def build_next_spam_message(
    target_text: str, pack_name: str, mode: str, step: int, last_emoji: str | None
) -> tuple[str, str]:
    possible_emojis = [e for e in EMBEDDED_SPAM_EMOJIS if e != last_emoji]
    emoji_1 = random.choice(possible_emojis if possible_emojis else EMBEDDED_SPAM_EMOJIS)
    emoji_2 = random.choice(EMBEDDED_SPAM_EMOJIS)

    pack_lines = MESSAGE_PACKS.get(pack_name, ATTACK_PACK)
    line_item = pack_lines[step % len(pack_lines)]
    line_item = line_item.replace("{targer}", "{target}")
    clean_target = (
        target_text.strip()
        if target_text and target_text.strip() != "Not Set"
        else "𝐈sʜᴀxᴀɴɴ 𝐇8𝐑𝐒"
    )

    if mode == "custom_list":
        msg = line_item.replace("{target}", clean_target).strip()
    elif mode == "raw_target":
        msg = clean_target
    else:
        formatted = line_item.replace("{target}", clean_target).strip()
        msg = f"{formatted} {emoji_1}{emoji_2}".strip()

    # Safety clamp under Instagram's 1000-char DM limit so Enter never refuses to send
    if len(msg) > 960:
        msg = msg[:960].rstrip()

    return apply_anti_hash_entropy(msg), emoji_1


async def _notify_tg(text: str) -> None:
    bot = RUNTIME.get("tg_bot")
    chat_id = NODE_STATE.get("notify_chat_id")
    if bot and chat_id:
        try:
            await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview=True)
        except Exception:
            pass


# ==================== SHARED ENGINE ACTIONS ====================
def _get_rdp_lock() -> asyncio.Lock:
    if RUNTIME["rdp_lock"] is None:
        RUNTIME["rdp_lock"] = asyncio.Lock()
    return RUNTIME["rdp_lock"]


async def action_start_rdp(notify_tg: bool = False, with_vnc: bool = True) -> dict:
    async with _get_rdp_lock():
        if BROWSER_STATE["active"]:
            return {"ok": True, "message": "Chrome RDP already running"}

        BROWSER_STATE["booting"] = True
        NODE_STATE["rdp_mode"] = True
        save_state_to_disk()

        wanted_tid = extract_thread_id(NODE_STATE.get("gc_link", ""))
        start_url = (
            f"https://www.instagram.com/direct/t/{wanted_tid}/"
            if wanted_tid
            else (NODE_STATE.get("last_gc_url") or "https://www.instagram.com/direct/inbox/")
        )

        loop = asyncio.get_running_loop()
        try:
            core_procs, vnc_procs = await loop.run_in_executor(
                BG_EXECUTOR, _start_chromium_stack, start_url, with_vnc
            )
            BROWSER_STATE["core_procs"] = core_procs
            BROWSER_STATE["vnc_procs"] = vnc_procs
            BROWSER_STATE["active"] = True
            BROWSER_STATE["vnc_active"] = bool(with_vnc)
            BROWSER_STATE["booting"] = False
            if notify_tg:
                await _notify_tg(
                    f"<b>Verified Fast Chrome (v19.8) LIVE!</b>\n"
                    f"<b>VNC Path:</b> <code>/vnc.html?resize=scale</code>\n"
                    f"<b>VNC Pass:</b> <code>{html.escape(VNC_PASS)}</code>"
                )
            return {"ok": True, "message": "Chrome RDP started"}
        except Exception as exc:
            BROWSER_STATE["active"] = False
            BROWSER_STATE["vnc_active"] = False
            BROWSER_STATE["booting"] = False
            BROWSER_STATE["core_procs"] = []
            BROWSER_STATE["vnc_procs"] = []
            NODE_STATE["rdp_mode"] = False
            NODE_STATE["last_error"] = f"RDP Error: {repr(exc)[:140]}"
            save_state_to_disk()
            return {"ok": False, "error": repr(exc)}


async def action_hard_restart_chrome(keep_vnc: bool) -> dict:
    async with _get_rdp_lock():
        BROWSER_STATE["booting"] = True
        BROWSER_STATE["active"] = False
        old_core = list(BROWSER_STATE.get("core_procs") or [])
        old_vnc = list(BROWSER_STATE.get("vnc_procs") or [])
        BROWSER_STATE["core_procs"] = []
        BROWSER_STATE["vnc_procs"] = []
        BROWSER_STATE["vnc_active"] = False

        wanted_tid = extract_thread_id(NODE_STATE.get("gc_link", ""))
        start_url = (
            f"https://www.instagram.com/direct/t/{wanted_tid}/"
            if wanted_tid
            else (NODE_STATE.get("last_gc_url") or "https://www.instagram.com/direct/inbox/")
        )

        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(BG_EXECUTOR, _kill_browser_stack, old_core, old_vnc)
            await asyncio.sleep(0.8)
            core_procs, vnc_procs = await loop.run_in_executor(
                BG_EXECUTOR, _start_chromium_stack, start_url, keep_vnc
            )
            BROWSER_STATE["core_procs"] = core_procs
            BROWSER_STATE["vnc_procs"] = vnc_procs
            BROWSER_STATE["active"] = True
            BROWSER_STATE["vnc_active"] = bool(keep_vnc)
            BROWSER_STATE["booting"] = False
            NODE_STATE["chrome_restart_count"] += 1
            save_state_to_disk()
            logger.info(
                "[WATCHDOG] Hard-restarted Chrome cleanly (#%s, vnc=%s).",
                NODE_STATE["chrome_restart_count"],
                "ON" if keep_vnc else "SLEEP",
            )
            return {"ok": True, "restarts": NODE_STATE["chrome_restart_count"]}
        except Exception as exc:
            BROWSER_STATE["active"] = False
            BROWSER_STATE["vnc_active"] = False
            BROWSER_STATE["booting"] = False
            NODE_STATE["last_error"] = f"Auto-restart error: {repr(exc)[:120]}"
            logger.warning("[WATCHDOG] Chrome hard-restart failed: %s", exc)
            return {"ok": False, "error": repr(exc)}


async def action_stop_rdp() -> dict:
    await action_stop_sender()
    async with _get_rdp_lock():
        core_procs = list(BROWSER_STATE.get("core_procs") or [])
        vnc_procs = list(BROWSER_STATE.get("vnc_procs") or [])
        BROWSER_STATE["active"] = False
        BROWSER_STATE["vnc_active"] = False
        BROWSER_STATE["booting"] = False
        BROWSER_STATE["core_procs"] = []
        BROWSER_STATE["vnc_procs"] = []
        NODE_STATE["rdp_mode"] = False
        save_state_to_disk()
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(BG_EXECUTOR, _kill_browser_stack, core_procs, vnc_procs)
        return {"ok": True, "message": "Chrome RDP stopped"}


async def action_set_vnc(enable: bool, manual: bool = False) -> dict:
    async with _get_rdp_lock():
        if not BROWSER_STATE["active"]:
            return {"ok": False, "error": "Start Chrome RDP first"}
        loop = asyncio.get_running_loop()
        if enable:
            if manual:
                RUNTIME["vnc_manual_wake_until"] = time.monotonic() + 180.0
            if not BROWSER_STATE["vnc_active"] or not _is_tcp_open("127.0.0.1", NOVNC_INTERNAL_PORT, 0.3):
                vnc_procs = await loop.run_in_executor(BG_EXECUTOR, _start_vnc_only)
                BROWSER_STATE["vnc_procs"] = vnc_procs
                BROWSER_STATE["vnc_active"] = True
            return {"ok": True, "vnc_active": True}
        else:
            RUNTIME["vnc_manual_wake_until"] = 0.0
            if BROWSER_STATE["vnc_active"]:
                vnc_procs = list(BROWSER_STATE.get("vnc_procs") or [])
                BROWSER_STATE["vnc_active"] = False
                BROWSER_STATE["vnc_procs"] = []
                await loop.run_in_executor(BG_EXECUTOR, _kill_vnc_only, vnc_procs)
            return {"ok": True, "vnc_active": False}


async def action_reload_tab() -> dict:
    if not BROWSER_STATE["active"]:
        return {"ok": False, "error": "Chrome is OFF"}
    try:
        async with aiohttp.ClientSession() as session:
            target = await find_instagram_cdp_target(session)
            if not target:
                return {"ok": False, "error": "CDP tab not ready"}
            async with session.ws_connect(target["webSocketDebuggerUrl"], heartbeat=20) as ws:
                cdp = CDPPageController(ws)
                await cdp.send("Page.enable")
                await cdp.set_ws_shield_active(False)
                await cdp.set_lite_network(False)
                await cdp.reload(ignore_cache=False)
                NODE_STATE["reload_count"] += 1
        return {"ok": True, "message": "Tab reloaded"}
    except Exception as exc:
        NODE_STATE["last_error"] = f"Reload error: {repr(exc)[:100]}"
        return {"ok": False, "error": repr(exc)}


async def _restore_browser_ui_on_stop() -> None:
    if not BROWSER_STATE["active"]:
        return
    try:
        async with aiohttp.ClientSession() as session:
            target = await find_instagram_cdp_target(session)
            if not target:
                return
            async with session.ws_connect(target["webSocketDebuggerUrl"], heartbeat=15) as ws:
                cdp = CDPPageController(ws)
                await cdp.set_ws_shield_active(False)
                await cdp.set_lite_network(False)
                await cdp.evaluate(JS_RESTORE_PAGE, timeout=4.0)
    except Exception:
        pass


async def action_start_sender() -> dict:
    if NODE_STATE["target"] == "Not Set" or not str(NODE_STATE["target"]).strip():
        return {"ok": False, "error": "Set Target first!"}
    if NODE_STATE["running"] and RUNTIME.get("worker_task") and not RUNTIME["worker_task"].done():
        return {"ok": True, "message": "Sender already running"}

    NODE_STATE["running"] = True
    NODE_STATE["last_error"] = None
    NODE_STATE["sent_count"] = 0
    NODE_STATE["missed_count"] = 0
    NODE_STATE["reload_count"] = 0
    NODE_STATE["error_count"] = 0
    NODE_STATE["shield_dropped"] = 0
    NODE_STATE["step_counter"] = 0
    NODE_STATE["start_ts"] = time.monotonic()
    RUNTIME["recent_send_ts"].clear()
    RUNTIME["vnc_manual_wake_until"] = 0.0
    save_state_to_disk()

    RUNTIME["worker_task"] = asyncio.create_task(cdp_web_sender_worker())
    return {"ok": True, "message": "Sender started"}


async def action_stop_sender() -> dict:
    NODE_STATE["running"] = False
    RUNTIME["recent_send_ts"].clear()
    save_state_to_disk()
    task = RUNTIME.get("worker_task")
    RUNTIME["worker_task"] = None
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    await _restore_browser_ui_on_stop()
    _trim_memory()
    return {"ok": True, "message": "Sender stopped"}


# ==================== v19.8 VERIFIED-DELIVERY + ANTI-JAM WORKER ====================
async def cdp_web_sender_worker() -> None:
    last_emoji = None
    burst_count = 0
    msgs_since_reload = 0
    nav_attempted_for = None
    need_recovery_reload = False
    consecutive_timeouts = 0
    cdp_missing_streak = 0
    shield_total_offset = 0

    try:
        while NODE_STATE["running"]:
            if not BROWSER_STATE["active"]:
                NODE_STATE["last_error"] = "Starting Ultra-Light Chrome..."
                await action_start_rdp(notify_tg=False, with_vnc=not AUTO_SLEEP_VNC_ON_SEND)
                await wait_for_cdp_ready(20.0)

            try:
                async with aiohttp.ClientSession() as session:
                    target = await find_instagram_cdp_target(session)
                    if not target:
                        cdp_missing_streak += 1
                        NODE_STATE["last_error"] = f"Waiting for Chromium CDP ({cdp_missing_streak}/5)..."
                        if cdp_missing_streak >= 5:
                            cdp_missing_streak = 0
                            keep_vnc = bool(BROWSER_STATE["vnc_active"]) and not AUTO_SLEEP_VNC_ON_SEND
                            NODE_STATE["last_error"] = "CDP unresponsive — auto-restarting Chrome..."
                            await action_hard_restart_chrome(keep_vnc=keep_vnc)
                            await wait_for_cdp_ready(20.0)
                        else:
                            await asyncio.sleep(1.2)
                        continue

                    cdp_missing_streak = 0
                    ws_url = target["webSocketDebuggerUrl"]
                    async with session.ws_connect(ws_url, heartbeat=25, max_msg_size=0) as ws:
                        cdp = CDPPageController(ws)
                        await cdp.send("Page.enable")
                        await cdp.send("Runtime.enable")
                        try:
                            await cdp.send("HeapProfiler.enable")
                        except Exception:
                            pass

                        # Always keep WS Shield OFF unless explicitly toggled ON
                        await cdp.set_ws_shield_active(False)
                        if NODE_STATE.get("spam_shield", False):
                            await cdp.install_ws_shield_on_new_doc()

                        # Start with network unblocked so page hydrates cleanly
                        await cdp.set_lite_network(False)
                        lite_enabled = False
                        shield_armed = False
                        baseline_dom = 0
                        no_textbox_streak = 0
                        stuck_send_streak = 0
                        current_reload_limit = compute_staggered_reload_limit(int(NODE_STATE.get("reload_every", 70)))
                        last_cfg_reload = int(NODE_STATE.get("reload_every", 70))

                        if need_recovery_reload:
                            need_recovery_reload = False
                            NODE_STATE["reload_count"] += 1
                            wanted_tid = extract_thread_id(NODE_STATE.get("gc_link", ""))
                            rec_url = (
                                f"https://www.instagram.com/direct/t/{wanted_tid}/"
                                if wanted_tid
                                else (NODE_STATE.get("last_gc_url") or "")
                            )
                            logger.info("[CDP] Auto-recovering tab cleanly...")
                            if rec_url:
                                await cdp.navigate(rec_url)
                            else:
                                await cdp.reload(ignore_cache=False)
                            await wait_for_textbox_ready(
                                cdp,
                                textbox_only=bool(NODE_STATE.get("textbox_only_mode", True)),
                                timeout_sec=16.0,
                            )

                        cached_box = None
                        inspect_countdown = 0

                        while NODE_STATE["running"]:
                            prof = SPEED_PROFILES.get(
                                NODE_STATE.get("speed_profile", "Fast Safe"),
                                SPEED_PROFILES["Fast Safe"],
                            )
                            want_tb_only = bool(NODE_STATE.get("textbox_only_mode", True))
                            want_shield = bool(NODE_STATE.get("spam_shield", False))

                            cfg_reload = int(NODE_STATE.get("reload_every", 70))
                            if cfg_reload != last_cfg_reload:
                                last_cfg_reload = cfg_reload
                                current_reload_limit = compute_staggered_reload_limit(cfg_reload)

                            # 1. Staggered preventive reload
                            flush_reason = None
                            if current_reload_limit > 0 and msgs_since_reload >= current_reload_limit:
                                flush_reason = f"Staggered flush ({current_reload_limit} msgs)..."

                            # 2. Active working-set RAM Guard (~78% limit after >=30 msgs)
                            if not flush_reason and msgs_since_reload >= MIN_MSGS_BEFORE_GUARD_FLUSH:
                                high_ram, ram_msg = is_ram_pressure_high()
                                if high_ram:
                                    flush_reason = f"RAM Guard flush ({ram_msg})..."

                            # 3. Relative DOM Flood Guard
                            dom_limit = max(7500, baseline_dom + DOM_GROWTH_FLUSH_DELTA)
                            if (
                                not flush_reason
                                and msgs_since_reload >= MIN_MSGS_BEFORE_GUARD_FLUSH
                                and baseline_dom > 0
                                and NODE_STATE.get("dom_nodes", 0) >= dom_limit
                            ):
                                flush_reason = f"Anti-Flood DOM flush ({NODE_STATE['dom_nodes']} nodes)..."

                            # 4. Stuck-Send Guard (if textbox refuses to send 4x in a row)
                            if not flush_reason and stuck_send_streak >= MAX_STUCK_SEND_STREAK:
                                stuck_send_streak = 0
                                flush_reason = "Textbox stuck — reloading GC cleanly..."

                            if flush_reason:
                                shield_total_offset = NODE_STATE.get("shield_dropped", 0)
                                msgs_since_reload = 0
                                burst_count = 0
                                stuck_send_streak = 0
                                cached_box = None
                                inspect_countdown = 0
                                baseline_dom = 0
                                no_textbox_streak = 0
                                current_reload_limit = compute_staggered_reload_limit(cfg_reload)
                                NODE_STATE["reload_count"] += 1
                                NODE_STATE["last_error"] = flush_reason
                                if shield_armed:
                                    await cdp.set_ws_shield_active(False)
                                    shield_armed = False
                                if lite_enabled:
                                    await cdp.set_lite_network(False)
                                    lite_enabled = False
                                await cdp.force_v8_gc()
                                await cdp.reload(ignore_cache=False)
                                await wait_for_textbox_ready(cdp, textbox_only=want_tb_only, timeout_sec=16.0)
                                NODE_STATE["last_error"] = None
                                _trim_memory()
                                continue

                            if burst_count >= prof["burst"]:
                                burst_count = 0
                                await cdp.force_v8_gc()
                                rest_sec = prof["rest"] * random.uniform(0.85, 1.15)
                                await asyncio.sleep(rest_sec)
                                continue

                            if cached_box is None or inspect_countdown <= 0:
                                info = await cdp.evaluate(_js_inspect_page(want_tb_only))
                                if not isinstance(info, dict):
                                    await asyncio.sleep(0.7)
                                    continue

                                st_code = info.get("status")
                                cur_url = str(info.get("url", ""))
                                dom_now = int(info.get("dom_nodes", 0) or 0)
                                page_dropped = int(info.get("shield_dropped", 0) or 0)
                                NODE_STATE["dom_nodes"] = dom_now
                                NODE_STATE["shield_dropped"] = shield_total_offset + page_dropped
                                wanted_tid = extract_thread_id(NODE_STATE.get("gc_link", ""))

                                if "/direct/t/" in cur_url:
                                    NODE_STATE["last_gc_url"] = cur_url

                                if st_code == "login_required":
                                    if shield_armed:
                                        await cdp.set_ws_shield_active(False)
                                        shield_armed = False
                                    if lite_enabled:
                                        await cdp.set_lite_network(False)
                                        lite_enabled = False
                                    cached_box = None
                                    consecutive_timeouts = 0
                                    no_textbox_streak = 0
                                    NODE_STATE["last_error"] = "Instagram login required in Chromium (open VNC & login)."
                                    if not BROWSER_STATE["vnc_active"]:
                                        await action_set_vnc(True, manual=True)
                                    now_a = time.monotonic()
                                    if now_a - NODE_STATE.get("last_alert_ts", 0.0) >= 60.0:
                                        NODE_STATE["last_alert_ts"] = now_a
                                        await _notify_tg(
                                            f"<b>[{html.escape(NODE_NAME)}] Login Required!</b>\n"
                                            "Open VNC & log in to Instagram Web."
                                        )
                                    await asyncio.sleep(4.0)
                                    continue

                                if wanted_tid and f"/direct/t/{wanted_tid}" not in cur_url:
                                    if nav_attempted_for != wanted_tid or st_code == "no_textbox":
                                        nav_attempted_for = wanted_tid
                                        if shield_armed:
                                            await cdp.set_ws_shield_active(False)
                                            shield_armed = False
                                        if lite_enabled:
                                            await cdp.set_lite_network(False)
                                            lite_enabled = False
                                        target_url = f"https://www.instagram.com/direct/t/{wanted_tid}/"
                                        await cdp.navigate(target_url)
                                        await wait_for_textbox_ready(cdp, textbox_only=want_tb_only, timeout_sec=16.0)
                                        cached_box = None
                                        baseline_dom = 0
                                        no_textbox_streak = 0
                                        continue

                                if st_code == "rate_limited":
                                    detail = str(info.get("detail", "Instagram Web rate limit"))
                                    NODE_STATE["error_count"] += 1
                                    consecutive_timeouts = 0
                                    no_textbox_streak = 0
                                    NODE_STATE["last_error"] = f"Web Limit: {detail[:120]}"
                                    cooldown = prof["cooldown"]
                                    now_a = time.monotonic()
                                    if now_a - NODE_STATE.get("last_alert_ts", 0.0) >= 45.0:
                                        NODE_STATE["last_alert_ts"] = now_a
                                        await _notify_tg(
                                            f"<b>[{html.escape(NODE_NAME)}] IG Web Cooldown</b>\n"
                                            f"<code>{html.escape(detail[:120])}</code> ({int(cooldown)}s)"
                                        )
                                    burst_count = 0
                                    cached_box = None
                                    await asyncio.sleep(cooldown)
                                    continue

                                if st_code != "ready":
                                    cached_box = None
                                    no_textbox_streak += 1
                                    NODE_STATE["last_error"] = (
                                        f"Waiting for DM textbox ({no_textbox_streak}/{MAX_NO_TEXTBOX_STREAK})..."
                                    )
                                    if no_textbox_streak >= MAX_NO_TEXTBOX_STREAK:
                                        no_textbox_streak = 0
                                        NODE_STATE["reload_count"] += 1
                                        NODE_STATE["last_error"] = "Skeleton stuck — unblocking & reloading GC..."
                                        if shield_armed:
                                            await cdp.set_ws_shield_active(False)
                                            shield_armed = False
                                        if lite_enabled:
                                            await cdp.set_lite_network(False)
                                            lite_enabled = False
                                        try:
                                            await cdp.evaluate(JS_RESTORE_PAGE, timeout=3.0)
                                        except Exception:
                                            pass
                                        rec_url = (
                                            f"https://www.instagram.com/direct/t/{wanted_tid}/"
                                            if wanted_tid
                                            else (NODE_STATE.get("last_gc_url") or "")
                                        )
                                        if rec_url:
                                            await cdp.navigate(rec_url)
                                        else:
                                            await cdp.reload(ignore_cache=False)
                                        await wait_for_textbox_ready(cdp, textbox_only=want_tb_only, timeout_sec=16.0)
                                    else:
                                        await asyncio.sleep(1.5)
                                    continue

                                # Textbox is live & ready!
                                no_textbox_streak = 0
                                if baseline_dom == 0 and dom_now > 0:
                                    baseline_dom = dom_now

                                want_lite = bool(NODE_STATE.get("lite_media_block", True))
                                if want_lite != lite_enabled:
                                    await cdp.set_lite_network(want_lite)
                                    lite_enabled = want_lite

                                if want_shield != shield_armed:
                                    await cdp.set_ws_shield_active(want_shield)
                                    shield_armed = want_shield

                                if (
                                    AUTO_SLEEP_VNC_ON_SEND
                                    and BROWSER_STATE["vnc_active"]
                                    and time.monotonic() >= RUNTIME.get("vnc_manual_wake_until", 0.0)
                                ):
                                    await action_set_vnc(False, manual=False)

                                cached_box = (float(info["x"]), float(info["y"]))
                                await cdp.click_point(cached_box[0], cached_box[1])
                                inspect_countdown = 20

                            # Anti-Stacking Guard: if textbox still has leftover text from a prior miss, clear it first!
                            pre_len = await cdp.evaluate(JS_CALL_BOX_LEN, timeout=4.5)
                            if pre_len is None or pre_len == -1:
                                cached_box = None
                                inspect_countdown = 0
                                continue
                            if pre_len > 0:
                                await cdp.click_point(cached_box[0], cached_box[1])
                                await cdp.clear_focused_textbox()
                                await asyncio.sleep(0.025)

                            step = NODE_STATE["step_counter"]
                            NODE_STATE["step_counter"] += 1
                            payload_text, last_emoji = build_next_spam_message(
                                target_text=NODE_STATE["target"],
                                pack_name=NODE_STATE.get("message_pack", "Attack"),
                                mode=NODE_STATE.get("spam_mode", "custom_list"),
                                step=step,
                                last_emoji=last_emoji,
                            )

                            # 1. Paste text into Lexical textbox & verify it actually entered
                            pasted_len = await cdp.evaluate(_js_call_paste(payload_text), timeout=5.5)
                            if pasted_len is None or pasted_len == -1:
                                cached_box = None
                                inspect_countdown = 0
                                continue

                            if pasted_len == 0:
                                # Fallback: focus click + native CDP Input.insertText
                                await cdp.click_point(cached_box[0], cached_box[1])
                                await cdp.insert_text(payload_text)

                            # 2. Clean 32ms sync gap so IG Lexical commits state before Enter
                            await asyncio.sleep(LEXICAL_PASTE_WAIT_SEC)

                            # 3. Press Enter (single pipelined burst)
                            await cdp.press_enter()
                            await asyncio.sleep(SEND_CONFIRM_WAIT_SEC)

                            # 4. Verify textbox ACTUALLY cleared (real delivery check!)
                            chk = await cdp.evaluate(JS_CALL_CHECK_SEND, timeout=5.5)
                            delivered = (chk == 0)

                            if not delivered:
                                if isinstance(chk, list) and len(chk) == 2:
                                    # Click the visible Instagram "Send" button
                                    await cdp.click_point(float(chk[0]), float(chk[1]))
                                else:
                                    # Retry Enter once
                                    await cdp.press_enter()
                                await asyncio.sleep(0.06)
                                chk2 = await cdp.evaluate(JS_CALL_CHECK_SEND, timeout=5.5)
                                delivered = (chk2 == 0)

                            if delivered:
                                NODE_STATE["sent_count"] += 1
                                _record_confirmed_send()
                                burst_count += 1
                                msgs_since_reload += 1
                                inspect_countdown -= 1
                                stuck_send_streak = 0
                                consecutive_timeouts = 0
                                NODE_STATE["last_error"] = None
                            else:
                                # Delivery failed: clear jammed text cleanly so next msg doesn't stack >1000 chars
                                NODE_STATE["missed_count"] += 1
                                stuck_send_streak += 1
                                NODE_STATE["last_error"] = (
                                    f"Send unconfirmed ({stuck_send_streak}/{MAX_STUCK_SEND_STREAK}), clearing box..."
                                )
                                await cdp.click_point(cached_box[0], cached_box[1])
                                await cdp.clear_focused_textbox()
                                cached_box = None
                                inspect_countdown = 0
                                await asyncio.sleep(0.15)
                                continue

                            if msgs_since_reload % 20 == 0:
                                await cdp.force_v8_gc()
                            if NODE_STATE["sent_count"] % 100 == 0:
                                save_state_to_disk()
                            if NODE_STATE["sent_count"] % 250 == 0:
                                _trim_memory()

                            jitter = prof["delay"] * random.uniform(0.85, 1.15)
                            await asyncio.sleep(max(0.03, jitter))

                        if shield_armed:
                            await cdp.set_ws_shield_active(False)
                        if lite_enabled:
                            await cdp.set_lite_network(False)
                        try:
                            await cdp.evaluate(JS_RESTORE_PAGE, timeout=4.0)
                        except Exception:
                            pass

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                NODE_STATE["error_count"] += 1
                consecutive_timeouts += 1
                err_repr = repr(exc)
                logger.warning(
                    "[CDP] Error (%s/%s): %s",
                    consecutive_timeouts,
                    MAX_CONSECUTIVE_TIMEOUTS,
                    exc,
                )

                if consecutive_timeouts >= MAX_CONSECUTIVE_TIMEOUTS:
                    consecutive_timeouts = 0
                    need_recovery_reload = False
                    msgs_since_reload = 0
                    burst_count = 0
                    keep_vnc = bool(BROWSER_STATE["vnc_active"]) and not AUTO_SLEEP_VNC_ON_SEND
                    NODE_STATE["last_error"] = (
                        f"3x Freeze ({err_repr[:45]}) — auto-restarting Chrome..."
                    )
                    await action_hard_restart_chrome(keep_vnc=keep_vnc)
                    await wait_for_cdp_ready(20.0)
                    await asyncio.sleep(1.2)
                else:
                    NODE_STATE["last_error"] = (
                        f"Auto-recovering ({consecutive_timeouts}/{MAX_CONSECUTIVE_TIMEOUTS}): {err_repr[:85]}"
                    )
                    need_recovery_reload = True
                    msgs_since_reload = 0
                    burst_count = 0
                    await asyncio.sleep(1.2)
    except asyncio.CancelledError:
        pass


# ==================== AIOHTTP WEB API + STATUS LANDING + SELF-HEALING NOVNC PROXY ====================
def _cors_headers() -> dict:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, X-Access-Key",
        "Access-Control-Max-Age": "86400",
    }


def _check_api_auth(request: web.Request) -> bool:
    key = request.headers.get("X-Access-Key", "").strip() or request.query.get("key", "").strip()
    return key == ACCESS_KEY


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        return web.Response(status=204, headers=_cors_headers())
    try:
        resp = await handler(request)
    except web.HTTPException as exc:
        for k, v in _cors_headers().items():
            exc.headers[k] = v
        raise
    if isinstance(resp, web.StreamResponse) and not isinstance(resp, web.WebSocketResponse):
        for k, v in _cors_headers().items():
            resp.headers[k] = v
    return resp


async def build_status_dict() -> dict:
    live_tab = await get_live_browser_url()
    return {
        "ok": True,
        "version": "19.8",
        "node_name": NODE_NAME,
        "running": bool(NODE_STATE["running"]),
        "browser_active": bool(BROWSER_STATE["active"]),
        "browser_booting": bool(BROWSER_STATE["booting"]),
        "vnc_active": bool(BROWSER_STATE["vnc_active"]),
        "gc_link": NODE_STATE["gc_link"],
        "target": NODE_STATE["target"],
        "message_pack": NODE_STATE["message_pack"],
        "spam_mode": NODE_STATE["spam_mode"],
        "speed_profile": NODE_STATE["speed_profile"],
        "reload_every": int(NODE_STATE["reload_every"]),
        "lite_media_block": bool(NODE_STATE["lite_media_block"]),
        "textbox_only_mode": bool(NODE_STATE["textbox_only_mode"]),
        "spam_shield": bool(NODE_STATE["spam_shield"]),
        "shield_dropped": int(NODE_STATE.get("shield_dropped", 0)),
        "sent_count": int(NODE_STATE["sent_count"]),
        "missed_count": int(NODE_STATE.get("missed_count", 0)),
        "reload_count": int(NODE_STATE["reload_count"]),
        "chrome_restart_count": int(NODE_STATE["chrome_restart_count"]),
        "dom_nodes": int(NODE_STATE.get("dom_nodes", 0)),
        "error_count": int(NODE_STATE["error_count"]),
        "speed_mps": get_live_speed_mps(),
        "ram": get_container_ram_str(),
        "active_tab": live_tab,
        "last_error": NODE_STATE.get("last_error"),
        "vnc_url": "/vnc.html?resize=scale",
    }


async def web_home(request: web.Request) -> web.Response:
    if "application/json" in request.headers.get("Accept", ""):
        return web.json_response({"ok": True, "version": "19.8", "node_name": NODE_NAME})

    if BROWSER_STATE["booting"]:
        chrome_lbl = "BOOTING..."
        chrome_color = "#ffb703"
    elif BROWSER_STATE["active"]:
        chrome_lbl = "LIVE (VNC ON)" if BROWSER_STATE["vnc_active"] else "LIVE (VNC SLEEP)"
        chrome_color = "#16db65"
    else:
        chrome_lbl = "OFF"
        chrome_color = "#ff2a4b"

    engine_lbl = "RUNNING" if NODE_STATE["running"] else "STOPPED"
    ram = html.escape(get_container_ram_str())
    spd = f"{get_live_speed_mps():.2f} msg/s"
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(NODE_NAME)} — v19.8</title>
<style>
  body{{margin:0;background:#08080c;color:#f3f4f8;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;padding:16px}}
  .card{{max-width:420px;width:100%;background:#111118;border:1px solid #262636;border-radius:16px;padding:22px;text-align:center}}
  h1{{margin:0 0 6px;font-size:18px;letter-spacing:.5px}}
  .sub{{color:#8b8da3;font-size:12px;margin-bottom:16px}}
  .grid{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:16px}}
  .box{{background:#181822;border:1px solid #262636;border-radius:10px;padding:10px}}
  .box span{{display:block;font-size:11px;color:#8b8da3}}
  .box b{{display:block;font-size:14px;margin-top:3px}}
  a.btn{{display:block;text-decoration:none;background:#ff2a4b;color:#fff;font-weight:700;padding:12px;border-radius:11px;margin-bottom:8px}}
  a.btn.sec{{background:#181822;border:1px solid #262636;color:#f3f4f8}}
</style>
</head>
<body>
  <div class="card">
    <h1>{html.escape(NODE_NAME)}</h1>
    <div class="sub">v19.8 Verified-Delivery Engine — Online</div>
    <div class="grid">
      <div class="box"><span>Chrome</span><b style="color:{chrome_color}">{chrome_lbl}</b></div>
      <div class="box"><span>Sender</span><b>{engine_lbl}</b></div>
      <div class="box"><span>Verified Sent</span><b>{NODE_STATE['sent_count']}</b></div>
      <div class="box"><span>Live Speed</span><b style="color:#16db65">{spd}</b></div>
      <div class="box"><span>RAM (Active)</span><b>{ram}</b></div>
      <div class="box"><span>Rel / Missed</span><b>{NODE_STATE['reload_count']} / {NODE_STATE.get('missed_count', 0)}</b></div>
    </div>
    <a class="btn" href="/vnc.html?resize=scale&wake=1">Open Chrome VNC</a>
    <a class="btn sec" href="/api/health">API Health (JSON)</a>
  </div>
</body>
</html>"""
    return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-store"})


async def api_health(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "ok": True,
            "version": "19.8",
            "node_name": NODE_NAME,
            "browser_active": bool(BROWSER_STATE["active"]),
            "browser_booting": bool(BROWSER_STATE["booting"]),
            "vnc_active": bool(BROWSER_STATE["vnc_active"]),
            "textbox_only_mode": bool(NODE_STATE["textbox_only_mode"]),
            "spam_shield": bool(NODE_STATE["spam_shield"]),
            "sent_count": int(NODE_STATE["sent_count"]),
            "speed_mps": get_live_speed_mps(),
            "dom_nodes": int(NODE_STATE.get("dom_nodes", 0)),
            "chrome_restart_count": int(NODE_STATE["chrome_restart_count"]),
        }
    )


async def api_status(request: web.Request) -> web.Response:
    if not _check_api_auth(request):
        return web.json_response({"ok": False, "error": "Unauthorized (Invalid Access Key)"}, status=401)
    return web.json_response(await build_status_dict())


async def api_config(request: web.Request) -> web.Response:
    if not _check_api_auth(request):
        return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    if "target" in body and str(body["target"]).strip():
        NODE_STATE["target"] = str(body["target"]).strip()
    if "gc_link" in body:
        val = str(body["gc_link"]).strip()
        if not val or val.lower() in ("current", "current tab", "tab"):
            NODE_STATE["gc_link"] = "Current Tab"
        elif extract_thread_id(val) is not None:
            NODE_STATE["gc_link"] = val
        else:
            return web.json_response({"ok": False, "error": "Invalid GC Link / Thread ID"}, status=400)
    if "message_pack" in body and body["message_pack"] in MESSAGE_PACKS:
        NODE_STATE["message_pack"] = body["message_pack"]
        NODE_STATE["step_counter"] = 0
    if "spam_mode" in body and body["spam_mode"] in SPAM_MODES:
        NODE_STATE["spam_mode"] = body["spam_mode"]
    if "speed_profile" in body and body["speed_profile"] in SPEED_PROFILES:
        NODE_STATE["speed_profile"] = body["speed_profile"]
    if "reload_every" in body:
        try:
            rv = int(body["reload_every"])
            if rv in RELOAD_EVERY_OPTIONS:
                NODE_STATE["reload_every"] = rv
        except Exception:
            pass
    if "lite_media_block" in body:
        NODE_STATE["lite_media_block"] = bool(body["lite_media_block"])
    if "textbox_only_mode" in body:
        NODE_STATE["textbox_only_mode"] = bool(body["textbox_only_mode"])
    if "spam_shield" in body:
        NODE_STATE["spam_shield"] = bool(body["spam_shield"])

    save_state_to_disk()
    return web.json_response(await build_status_dict())


async def api_action(request: web.Request) -> web.Response:
    if not _check_api_auth(request):
        return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    act = str(body.get("action", "")).strip()
    if act == "start_rdp":
        res = await action_start_rdp(notify_tg=False)
    elif act == "stop_rdp":
        res = await action_stop_rdp()
    elif act == "restart_chrome":
        res = await action_hard_restart_chrome(keep_vnc=bool(BROWSER_STATE["vnc_active"]))
    elif act == "vnc_on":
        res = await action_set_vnc(True, manual=True)
    elif act == "vnc_off":
        res = await action_set_vnc(False, manual=False)
    elif act == "toggle_vnc":
        res = await action_set_vnc(not BROWSER_STATE["vnc_active"], manual=not BROWSER_STATE["vnc_active"])
    elif act == "toggle_textbox_only":
        NODE_STATE["textbox_only_mode"] = not bool(NODE_STATE["textbox_only_mode"])
        save_state_to_disk()
        if not NODE_STATE["textbox_only_mode"]:
            await _restore_browser_ui_on_stop()
        res = {"ok": True, "textbox_only_mode": NODE_STATE["textbox_only_mode"]}
    elif act == "toggle_spam_shield":
        NODE_STATE["spam_shield"] = not bool(NODE_STATE["spam_shield"])
        save_state_to_disk()
        res = {"ok": True, "spam_shield": NODE_STATE["spam_shield"]}
    elif act == "start_sender":
        res = await action_start_sender()
    elif act == "stop_sender":
        res = await action_stop_sender()
    elif act == "reload_tab":
        res = await action_reload_tab()
    elif act == "reset_stats":
        NODE_STATE["sent_count"] = 0
        NODE_STATE["missed_count"] = 0
        NODE_STATE["error_count"] = 0
        NODE_STATE["reload_count"] = 0
        NODE_STATE["chrome_restart_count"] = 0
        NODE_STATE["shield_dropped"] = 0
        NODE_STATE["start_ts"] = time.monotonic()
        RUNTIME["recent_send_ts"].clear()
        save_state_to_disk()
        res = {"ok": True}
    else:
        return web.json_response({"ok": False, "error": f"Unknown action: {act}"}, status=400)

    status = await build_status_dict()
    status["action_result"] = res
    if not res.get("ok", True):
        status["ok"] = False
        status["error"] = res.get("error", "Action failed")
    return web.json_response(status)


async def api_screenshot(request: web.Request) -> web.Response:
    if not _check_api_auth(request):
        return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
    try:
        png_bytes, cur_url = await capture_browser_screenshot()
        if not png_bytes:
            return web.json_response({"ok": False, "error": cur_url}, status=503)
        return web.Response(
            body=png_bytes,
            content_type="image/png",
            headers={"Cache-Control": "no-store", "X-Tab-Url": cur_url[:200]},
        )
    except Exception as exc:
        return web.json_response({"ok": False, "error": repr(exc)[:200]}, status=500)


# ==================== CLOUD VAULT STORAGE (/data/fleet_vault.json) ====================
def _load_vault_db() -> dict:
    if not VAULT_FILE.exists():
        return {}
    try:
        data = json.loads(VAULT_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.warning("Failed to read vault file: %s", exc)
        return {}


def _save_vault_db(db: dict) -> None:
    try:
        tmp = VAULT_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(db, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(VAULT_FILE)
    except Exception as exc:
        logger.warning("Failed to write vault file: %s", exc)


def _clean_uid(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "", (raw or "").strip().lower())
    return cleaned[:40] or "default"


async def api_vault_get(request: web.Request) -> web.Response:
    if not _check_api_auth(request):
        return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
    uid = _clean_uid(request.query.get("uid", "default"))
    db = _load_vault_db()
    entry = db.get(uid) or {}
    return web.json_response(
        {
            "ok": True,
            "uid": uid,
            "nodes": entry.get("nodes", []),
            "saved_links": entry.get("saved_links", []),
            "global_cfg": entry.get("global_cfg", {}),
            "updated_at": entry.get("updated_at", 0),
        }
    )


async def api_vault_post(request: web.Request) -> web.Response:
    if not _check_api_auth(request):
        return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    uid = _clean_uid(str(body.get("uid") or request.query.get("uid") or "default"))
    db = _load_vault_db()
    prev = db.get(uid) if isinstance(db.get(uid), dict) else {}

    nodes = body.get("nodes", prev.get("nodes", []))
    saved_links = body.get("saved_links", prev.get("saved_links", []))
    global_cfg = body.get("global_cfg", prev.get("global_cfg", {}))

    if not isinstance(nodes, list):
        nodes = []
    if not isinstance(saved_links, list):
        saved_links = []
    if not isinstance(global_cfg, dict):
        global_cfg = {}

    now_ts = int(time.time())
    db[uid] = {
        "nodes": nodes[:50],
        "saved_links": saved_links[:100],
        "global_cfg": global_cfg,
        "updated_at": now_ts,
    }
    _save_vault_db(db)
    return web.json_response({"ok": True, "uid": uid, "updated_at": now_ts})


def _booting_html(title: str, msg: str, auto_reload_sec: int = 3) -> web.Response:
    meta = f'<meta http-equiv="refresh" content="{auto_reload_sec}"/>' if auto_reload_sec > 0 else ""
    body = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>{meta}
<title>{html.escape(title)}</title></head>
<body style="background:#08080c;color:#f3f4f8;font-family:-apple-system,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:20px;text-align:center">
  <div style="max-width:400px;background:#111118;border:1px solid #262636;border-radius:14px;padding:24px">
    <h2 style="margin:0 0 10px">{html.escape(title)}</h2>
    <p style="color:#8b8da3;font-size:14px;line-height:1.5;margin:0 0 16px">{html.escape(msg)}</p>
    <a href="/vnc.html?resize=scale&wake=1" style="display:inline-block;background:#ff2a4b;color:#fff;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:10px">Wake &amp; Open VNC</a>
  </div>
</body></html>"""
    return web.Response(text=body, content_type="text/html", status=200, headers={"Cache-Control": "no-store"})


async def proxy_novnc(request: web.Request) -> web.StreamResponse:
    is_vnc_entry = request.path in ("/vnc.html", "/vnc_lite.html")
    want_wake = request.query.get("wake") == "1"

    if is_vnc_entry and (want_wake or not BROWSER_STATE["active"]):
        if not BROWSER_STATE["active"] and not BROWSER_STATE["booting"]:
            asyncio.create_task(action_start_rdp(notify_tg=False, with_vnc=True))
            return _booting_html("Starting Chrome & VNC...", "Chrome + noVNC start ho raha hai. 3 second mein khud open ho jayega.", 3)
        if BROWSER_STATE["booting"]:
            return _booting_html("Booting Chrome & VNC...", "Chrome ready ho raha hai... 2 second mein auto-refresh hoga.", 2)
        if BROWSER_STATE["active"] and not BROWSER_STATE["vnc_active"] and want_wake:
            await action_set_vnc(True, manual=True)

    if BROWSER_STATE["booting"]:
        return _booting_html("Booting Chrome & VNC...", "Please wait 2 seconds...", 2)

    if not BROWSER_STATE["active"] or not BROWSER_STATE["vnc_active"]:
        return _booting_html(
            "VNC is Sleeping (Low-RAM Mode)",
            "Chrome background mein full speed se chal raha hai. Neeche button dabao ya Netlify Dashboard se Wake VNC karo.",
            0,
        )

    if not _is_tcp_open("127.0.0.1", NOVNC_INTERNAL_PORT, 0.25):
        await action_set_vnc(True, manual=True)
        if not _is_tcp_open("127.0.0.1", NOVNC_INTERNAL_PORT, 0.4):
            return _booting_html("Restarting noVNC...", "Internal noVNC restart ho raha hai. 2 second mein khul jayega.", 2)

    if request.headers.get("Upgrade", "").lower() == "websocket":
        req_protos = [p.strip() for p in request.headers.get("Sec-WebSocket-Protocol", "").split(",") if p.strip()]
        ws_client = web.WebSocketResponse(protocols=req_protos or ("binary",))
        await ws_client.prepare(request)

        target_ws_url = f"ws://127.0.0.1:{NOVNC_INTERNAL_PORT}{request.rel_url}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(
                    target_ws_url,
                    protocols=req_protos or ("binary",),
                    max_msg_size=0,
                ) as ws_upstream:
                    async def c2u():
                        async for msg in ws_client:
                            if msg.type == aiohttp.WSMsgType.BINARY:
                                await ws_upstream.send_bytes(msg.data)
                            elif msg.type == aiohttp.WSMsgType.TEXT:
                                await ws_upstream.send_str(msg.data)
                            elif msg.type == aiohttp.WSMsgType.CLOSE:
                                await ws_upstream.close()
                                break

                    async def u2c():
                        async for msg in ws_upstream:
                            if msg.type == aiohttp.WSMsgType.BINARY:
                                await ws_client.send_bytes(msg.data)
                            elif msg.type == aiohttp.WSMsgType.TEXT:
                                await ws_client.send_str(msg.data)
                            elif msg.type == aiohttp.WSMsgType.CLOSE:
                                await ws_client.close()
                                break

                    done, pending = await asyncio.wait(
                        [asyncio.create_task(c2u()), asyncio.create_task(u2c())],
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for t in pending:
                        t.cancel()
        except Exception as exc:
            logger.debug("noVNC WS proxy closed: %s", exc)
        return ws_client

    target_url = f"http://127.0.0.1:{NOVNC_INTERNAL_PORT}{request.rel_url}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.request(
                request.method,
                target_url,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as upstream:
                body = await upstream.read()
                ct = upstream.headers.get("Content-Type", "application/octet-stream")
                headers = {}
                if "Location" in upstream.headers:
                    headers["Location"] = upstream.headers["Location"]
                if is_vnc_entry:
                    headers["Cache-Control"] = "no-store"
                return web.Response(
                    status=upstream.status,
                    body=body,
                    content_type=ct.split(";")[0],
                    headers=headers,
                )
    except Exception as exc:
        if is_vnc_entry:
            return _booting_html("Reconnecting noVNC...", f"Upstream starting ({exc}). Auto-refreshing...", 2)
        return web.Response(text=f"noVNC upstream not ready: {exc}", status=502)


async def start_web_server() -> web.AppRunner:
    app = web.Application(middlewares=[cors_middleware])
    app.router.add_get("/", web_home)
    app.router.add_get("/api/health", api_health)
    app.router.add_get("/api/status", api_status)
    app.router.add_post("/api/config", api_config)
    app.router.add_post("/api/action", api_action)
    app.router.add_get("/api/screenshot", api_screenshot)
    app.router.add_get("/api/vault", api_vault_get)
    app.router.add_post("/api/vault", api_vault_post)
    app.router.add_route("*", "/{tail:.*}", proxy_novnc)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT, reuse_address=True)
    await site.start()
    logger.info("[WEB] Control API + Landing + noVNC proxy listening on 0.0.0.0:%s", PORT)
    return runner


# ==================== OPTIONAL TELEGRAM PANEL (SYNCED WITH WEB API) ====================
if HAS_TELEGRAM:
    def build_panel_keyboard() -> InlineKeyboardMarkup:
        running = NODE_STATE["running"]
        pack_name = NODE_STATE.get("message_pack", "Attack")
        spam_mode = NODE_STATE.get("spam_mode", "custom_list")
        speed_profile = NODE_STATE.get("speed_profile", "Fast Safe")
        reload_every = int(NODE_STATE.get("reload_every", 70))
        reload_label = f"{reload_every} msgs" if reload_every > 0 else "OFF"
        lite_label = "ON" if NODE_STATE.get("lite_media_block", True) else "OFF"
        tb_label = "ON" if NODE_STATE.get("textbox_only_mode", True) else "OFF"

        toggle_button = (
            InlineKeyboardButton("Stop Engine", callback_data="stop_task")
            if running
            else InlineKeyboardButton("Start Web Sender", callback_data="start_task")
        )
        rdp_btn = (
            InlineKeyboardButton("Stop Chrome", callback_data="stop_rdp")
            if BROWSER_STATE["active"]
            else InlineKeyboardButton("Start Chrome RDP", callback_data="start_rdp")
        )
        vnc_btn = (
            InlineKeyboardButton("VNC: ON (Tap to Sleep)", callback_data="toggle_vnc")
            if BROWSER_STATE["vnc_active"]
            else InlineKeyboardButton("VNC: OFF (Save RAM)", callback_data="toggle_vnc")
        )

        return InlineKeyboardMarkup(
            [
                [rdp_btn, vnc_btn],
                [
                    InlineKeyboardButton("Screenshot", callback_data="take_screenshot"),
                    InlineKeyboardButton("Reload Tab Now", callback_data="reload_tab_now"),
                ],
                [
                    InlineKeyboardButton("Set GC Link", callback_data="set_gc_link"),
                    InlineKeyboardButton("Set Target", callback_data="set_target"),
                ],
                [
                    InlineKeyboardButton(f"Pack: {pack_name}", callback_data="cycle_pack"),
                    InlineKeyboardButton(f"Mode: {spam_mode}", callback_data="cycle_mode"),
                ],
                [
                    InlineKeyboardButton(f"Speed: {speed_profile}", callback_data="cycle_profile"),
                    InlineKeyboardButton(f"Auto-Reload: {reload_label}", callback_data="cycle_reload"),
                ],
                [
                    InlineKeyboardButton(f"Textbox-Only: {tb_label}", callback_data="toggle_tb_only"),
                    InlineKeyboardButton(f"Lite Media: {lite_label}", callback_data="toggle_lite"),
                ],
                [
                    InlineKeyboardButton("Refresh Panel", callback_data="refresh_panel"),
                    toggle_button,
                ],
            ]
        )

    def format_panel_text(live_tab: str = "") -> str:
        status_text = "RUNNING (Verified Fast)" if NODE_STATE["running"] else "STOPPED"
        if BROWSER_STATE["booting"]:
            browser_text = "BOOTING..."
        elif BROWSER_STATE["active"]:
            vnc_tag = "VNC ON" if BROWSER_STATE["vnc_active"] else "VNC SLEEP"
            browser_text = f"LIVE ({vnc_tag})"
        else:
            browser_text = "OFF (Idle)"

        gc_display = NODE_STATE.get("gc_link", "Current Tab")
        if len(gc_display) > 46 and gc_display != "Current Tab":
            gc_display = gc_display[:43] + "..."

        reload_every = int(NODE_STATE.get("reload_every", 70))
        reload_txt = f"~{reload_every} msgs (staggered)" if reload_every > 0 else "Crash-Only"
        speed_str = f"{get_live_speed_mps():.2f} msg/s"

        stats = (
            f"<b>Verified Sent:</b> <code>{NODE_STATE['sent_count']}</code> | "
            f"<b>Missed:</b> <code>{NODE_STATE.get('missed_count', 0)}</code>\n"
            f"<b>Live Speed:</b> <code>{speed_str}</code> | "
            f"<b>RAM:</b> <code>{html.escape(get_container_ram_str())}</code> | "
            f"<b>Rel:</b> <code>{NODE_STATE['reload_count']}</code>"
        )
        if live_tab and live_tab != "OFF":
            stats += f"\n<b>Active Tab:</b> <code>{html.escape(live_tab)}</code>"
        if NODE_STATE.get("last_error"):
            stats += f"\n<b>Note:</b> <code>{html.escape(str(NODE_STATE['last_error']))}</code>"

        return (
            f"<b>Ishaxann Node Panel (v19.8 — {html.escape(NODE_NAME)})</b>\n\n"
            f"<b>Engine:</b> <code>{status_text}</code> | <b>Browser:</b> <code>{browser_text}</code>\n"
            f"<b>Pack:</b> <code>{html.escape(NODE_STATE['message_pack'])}</code> | "
            f"<b>Mode:</b> <code>{html.escape(NODE_STATE['spam_mode'])}</code>\n"
            f"<b>Speed:</b> <code>{html.escape(NODE_STATE['speed_profile'])}</code> | "
            f"<b>Reload:</b> <code>{reload_txt}</code>\n"
            f"<b>GC:</b> <code>{html.escape(gc_display)}</code>\n"
            f"<b>Target:</b> <code>{html.escape(NODE_STATE['target'])}</code>\n"
            f"{stats}\n\n"
            "<i>Verified Real Delivery + Anti-Jam Textbox Clear + Rolling Live Speed.</i>"
        )

    async def safe_edit_panel(query) -> None:
        live_tab = await get_live_browser_url()
        try:
            await query.edit_message_text(
                format_panel_text(live_tab),
                reply_markup=build_panel_keyboard(),
                parse_mode="HTML",
            )
        except BadRequest as exc:
            if "Message is not modified" not in str(exc):
                logger.warning("Panel edit error: %s", exc)

    async def tg_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        uid = update.effective_user.id
        NODE_STATE["notify_chat_id"] = update.effective_chat.id
        if uid not in NODE_STATE["auth_tg_users"]:
            RUNTIME["tg_awaiting"][uid] = "access_key"
            await update.message.reply_text(
                "Access Verification Required.\nEnter your <b>Access Key</b>:",
                parse_mode="HTML",
            )
            return
        await update.message.reply_text(
            format_panel_text(await get_live_browser_url()),
            reply_markup=build_panel_keyboard(),
            parse_mode="HTML",
        )

    async def tg_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        uid = update.effective_user.id
        chat_id = query.message.chat_id
        NODE_STATE["notify_chat_id"] = chat_id

        if uid not in NODE_STATE["auth_tg_users"]:
            RUNTIME["tg_awaiting"][uid] = "access_key"
            await query.answer("Send /start and enter Access Key.", show_alert=True)
            return

        act = query.data
        if act == "start_rdp":
            await query.answer("Launching Verified Fast Chrome RDP...")
            asyncio.create_task(action_start_rdp(notify_tg=True))
            await asyncio.sleep(0.3)
            await safe_edit_panel(query)
        elif act == "stop_rdp":
            await query.answer("Stopping Chrome...")
            await action_stop_rdp()
            await safe_edit_panel(query)
        elif act == "toggle_vnc":
            await query.answer("Toggling VNC...")
            await action_set_vnc(not BROWSER_STATE["vnc_active"], manual=not BROWSER_STATE["vnc_active"])
            await safe_edit_panel(query)
        elif act == "reload_tab_now":
            await query.answer("Reloading tab...")
            await action_reload_tab()
            await safe_edit_panel(query)
        elif act == "take_screenshot":
            await query.answer("Capturing screenshot...")
            png_bytes, cur_url = await capture_browser_screenshot()
            if not png_bytes:
                await context.bot.send_message(chat_id=chat_id, text=cur_url)
                return
            bio = io.BytesIO(png_bytes)
            bio.name = "chromium_live.png"
            await context.bot.send_photo(
                chat_id=chat_id,
                photo=bio,
                caption=f"Tab: <code>{html.escape(cur_url[:180])}</code>\nRAM: <code>{html.escape(get_container_ram_str())}</code>",
                parse_mode="HTML",
            )
        elif act == "set_gc_link":
            await query.answer()
            RUNTIME["tg_awaiting"][uid] = "gc_link"
            await query.edit_message_text("Send GC Link, numeric Thread ID, or <code>current</code>:", parse_mode="HTML")
        elif act == "set_target":
            await query.answer()
            RUNTIME["tg_awaiting"][uid] = "target"
            await query.edit_message_text("Send your <b>Target</b> name/text:", parse_mode="HTML")
        elif act == "cycle_pack":
            cur = NODE_STATE["message_pack"]
            NODE_STATE["message_pack"] = PACK_ORDER[(PACK_ORDER.index(cur) + 1) % len(PACK_ORDER)]
            NODE_STATE["step_counter"] = 0
            save_state_to_disk()
            await query.answer(f"Pack: {NODE_STATE['message_pack']}")
            await safe_edit_panel(query)
        elif act == "cycle_mode":
            cur = NODE_STATE["spam_mode"]
            NODE_STATE["spam_mode"] = SPAM_MODES[(SPAM_MODES.index(cur) + 1) % len(SPAM_MODES)]
            save_state_to_disk()
            await query.answer(f"Mode: {NODE_STATE['spam_mode']}")
            await safe_edit_panel(query)
        elif act == "cycle_profile":
            cur = NODE_STATE["speed_profile"]
            NODE_STATE["speed_profile"] = PROFILE_ORDER[(PROFILE_ORDER.index(cur) + 1) % len(PROFILE_ORDER)]
            save_state_to_disk()
            await query.answer(f"Speed: {NODE_STATE['speed_profile']}")
            await safe_edit_panel(query)
        elif act == "cycle_reload":
            cur = int(NODE_STATE["reload_every"])
            NODE_STATE["reload_every"] = RELOAD_EVERY_OPTIONS[(RELOAD_EVERY_OPTIONS.index(cur) + 1) % len(RELOAD_EVERY_OPTIONS)]
            save_state_to_disk()
            await query.answer(f"Auto-Reload: {NODE_STATE['reload_every']}")
            await safe_edit_panel(query)
        elif act == "toggle_tb_only":
            NODE_STATE["textbox_only_mode"] = not NODE_STATE["textbox_only_mode"]
            save_state_to_disk()
            if not NODE_STATE["textbox_only_mode"]:
                await _restore_browser_ui_on_stop()
            await query.answer(f"Textbox-Only: {'ON' if NODE_STATE['textbox_only_mode'] else 'OFF'}")
            await safe_edit_panel(query)
        elif act == "toggle_lite":
            NODE_STATE["lite_media_block"] = not NODE_STATE["lite_media_block"]
            save_state_to_disk()
            await query.answer(f"Lite Media: {'ON' if NODE_STATE['lite_media_block'] else 'OFF'}")
            await safe_edit_panel(query)
        elif act == "start_task":
            res = await action_start_sender()
            if not res.get("ok"):
                await query.answer(res.get("error", "Cannot start"), show_alert=True)
                return
            await query.answer("Web Sender Started!")
            await safe_edit_panel(query)
        elif act == "stop_task":
            await query.answer("Stopping Sender...")
            await action_stop_sender()
            await safe_edit_panel(query)
        elif act == "refresh_panel":
            await query.answer("Refreshed.")
            await safe_edit_panel(query)
        else:
            await query.answer()

    async def tg_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message or not update.message.text:
            return
        uid = update.effective_user.id
        NODE_STATE["notify_chat_id"] = update.effective_chat.id
        text = update.message.text.strip()
        awaiting = RUNTIME["tg_awaiting"].get(uid)

        if uid not in NODE_STATE["auth_tg_users"]:
            if text == ACCESS_KEY:
                NODE_STATE["auth_tg_users"].append(uid)
                RUNTIME["tg_awaiting"].pop(uid, None)
                save_state_to_disk()
                await update.message.reply_text(
                    "Access Key verified!\n\n" + format_panel_text(await get_live_browser_url()),
                    reply_markup=build_panel_keyboard(),
                    parse_mode="HTML",
                )
            else:
                await update.message.reply_text("Invalid Access Key. Try again:")
            return

        if awaiting == "gc_link":
            if text.lower() in ("current", "current tab", "tab"):
                NODE_STATE["gc_link"] = "Current Tab"
            elif extract_thread_id(text) is None:
                await update.message.reply_text("Invalid GC Link. Send a valid /direct/t/... link or 'current':")
                return
            else:
                NODE_STATE["gc_link"] = text
            RUNTIME["tg_awaiting"].pop(uid, None)
            save_state_to_disk()
        elif awaiting == "target":
            NODE_STATE["target"] = text
            RUNTIME["tg_awaiting"].pop(uid, None)
            save_state_to_disk()

        await update.message.reply_text(
            format_panel_text(await get_live_browser_url()),
            reply_markup=build_panel_keyboard(),
            parse_mode="HTML",
        )


# ==================== NON-BLOCKING ASYNC LIFECYCLE ====================
async def _boot_background_services() -> None:
    await asyncio.sleep(0.5)
    should_boot_chrome = bool(NODE_STATE.get("rdp_mode") or NODE_STATE.get("running") or AUTO_START_CHROME)
    if should_boot_chrome:
        logger.info("[AUTO] Booting Ultra-Light Chrome + VNC in background...")
        await action_start_rdp(notify_tg=False, with_vnc=True)
        await wait_for_cdp_ready(20.0)
    if NODE_STATE.get("running") and NODE_STATE.get("target") != "Not Set":
        logger.info("[AUTO] Resuming v19.8 Verified-Delivery CDP Sender...")
        NODE_STATE["start_ts"] = time.monotonic()
        RUNTIME["worker_task"] = asyncio.create_task(cdp_web_sender_worker())


async def _start_optional_telegram(holder: dict) -> None:
    if not (BOT_TOKEN and HAS_TELEGRAM):
        logger.info("[TG] BOT_TOKEN empty — running in pure Web API + Netlify Dashboard mode.")
        return
    try:
        tg_app = ApplicationBuilder().token(BOT_TOKEN).build()
        tg_app.add_handler(CommandHandler("start", tg_start))
        tg_app.add_handler(CallbackQueryHandler(tg_callback))
        tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, tg_text))
        await asyncio.wait_for(tg_app.initialize(), timeout=20.0)
        await tg_app.start()
        await tg_app.updater.start_polling(drop_pending_updates=True)
        holder["tg_app"] = tg_app
        RUNTIME["tg_bot"] = tg_app.bot
        logger.info("[TG] Optional Telegram bot polling active.")
    except Exception as exc:
        logger.warning("[TG] Telegram startup skipped (%s). Web server remains LIVE!", exc)


async def run_node() -> None:
    load_state_from_disk()

    # 1. Start Web Server FIRST on hardcoded PORT 8080
    web_runner = await start_web_server()

    # 2. Clean stale browser processes safely & boot Chrome/Telegram in background
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(BG_EXECUTOR, _kill_browser_stack, [], [])

    tg_holder: dict = {"tg_app": None}
    bg_tasks = [
        asyncio.create_task(_boot_background_services()),
        asyncio.create_task(_start_optional_telegram(tg_holder)),
    ]

    stop_event = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    try:
        await stop_event.wait()
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        logger.info("[SHUTDOWN] Saving state and stopping processes cleanly...")
        save_state_to_disk()
        for t in bg_tasks:
            if not t.done():
                t.cancel()
        await action_stop_sender()
        tg_app = tg_holder.get("tg_app")
        if tg_app:
            try:
                await tg_app.updater.stop()
                await tg_app.stop()
                await tg_app.shutdown()
            except Exception:
                pass
        await loop.run_in_executor(
            BG_EXECUTOR,
            _kill_browser_stack,
            list(BROWSER_STATE.get("core_procs") or []),
            list(BROWSER_STATE.get("vnc_procs") or []),
        )
        await web_runner.cleanup()


def main() -> None:
    logger.info("Starting v19.8 Verified-Delivery Engine (%s) on PORT=%s...", NODE_NAME, PORT)
    asyncio.run(run_node())


if __name__ == "__main__":
    main()
