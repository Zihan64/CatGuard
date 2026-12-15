"""Answer the owner's Telegram messages: ask the bot how the cat is doing.

    /status  (or 状态, 现在, 猫呢)  the same report as the scheduled one, right now
    /photo   (or 照片, 看看)        a still from each camera that is working
    /help    (or 帮助)              this list

Only messages from the configured chat id are answered; anyone else who finds the bot gets
nothing. Long polling (getUpdates) means no open port and no webhook. Messages sent while
Node A was off are skipped, so a restart never replays old requests.
"""
import logging
import threading
import time
import urllib.request

log = logging.getLogger("catguard.commands")

COMMANDS = [("status", "How is the cat right now"), ("photo", "A photo from each camera"),
            ("help", "What I can answer")]
WORDS = {"status": ("状态", "现在", "猫呢", "猫咪", "status"),
         "photo": ("照片", "拍照", "看看", "photo", "pic"),
         "help": ("帮助", "help", "start")}
HELP = ("CatGuard answers:\n"
        "/status  (or 状态) — how the cat is right now\n"
        "/photo  (or 照片) — a photo from each camera\n"
        "Alerts and the 09:00 / 21:00 reports arrive on their own.")


def parse(text: str) -> str | None:
    """'/status', '/status@zihancatbot', '状态', 'Photo please' -> command name, or None."""
    t = (text or "").strip().lower()
    if t.startswith("/"):
        name = t[1:].split()[0].split("@")[0] if len(t) > 1 else ""
        return next((k for k, words in WORDS.items() if name == k or name in words), None)
    for name, words in WORDS.items():
        if any(w in t for w in words):
            return name
    return None


def grab_jpeg(url: str, timeout: float = 5, limit: int = 3_000_000) -> bytes | None:
    """One frame from an MJPEG stream (Node B's camera)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            buf = b""
            while len(buf) < limit:
                chunk = resp.read(16384)
                if not chunk:
                    return None
                buf += chunk
                start = buf.find(b"\xff\xd8")
                end = buf.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                if end >= 0:
                    return buf[start:end + 2]
    except Exception as exc:
        log.info("No frame from %s: %s", url, exc)
    return None


class CommandListener(threading.Thread):
    def __init__(self, telegram, monitor, cameras: dict):
        """``cameras``: {"Node A": callable returning JPEG bytes or None, ...}."""
        super().__init__(daemon=True, name="telegram-commands")
        self.telegram, self.monitor, self.cameras = telegram, monitor, cameras
        self._offset = None
        self._since = time.time()

    def run(self) -> None:
        try:
            self.telegram.call("setMyCommands", {"commands": [{"command": c, "description": d} for c, d in COMMANDS]})
        except Exception as exc:
            log.warning("Could not set the bot's command menu: %s", exc)
        while True:
            try:
                params = {"timeout": 30, "allowed_updates": ["message"]}
                if self._offset is not None:
                    params["offset"] = self._offset
                for upd in self.telegram.call("getUpdates", params, timeout=40):
                    self._offset = upd["update_id"] + 1
                    self.handle(upd.get("message") or {})
            except Exception as exc:
                log.warning("Telegram polling failed: %s (retrying in 15 s)", exc)
                time.sleep(15)

    def handle(self, msg: dict) -> None:
        if str(msg.get("chat", {}).get("id")) != self.telegram.chat_id:
            return                                  # not the owner
        if msg.get("date", 0) < self._since - 5:
            return                                  # sent while Node A was off
        cmd = parse(msg.get("text", ""))
        if cmd == "status":
            self.monitor.send_report("Status")
        elif cmd == "photo":
            self.send_photos()
        else:
            self.telegram.send(HELP if cmd == "help" else "Sorry, I did not get that.\n\n" + HELP)

    def send_photos(self) -> None:
        sent = taken = 0
        for name, grab in self.cameras.items():
            try:
                jpeg = grab()
            except Exception as exc:
                log.info("%s photo failed: %s", name, exc)
                jpeg = None
            if jpeg:
                taken += 1
                sent += self.telegram.send_photo(jpeg, f"{name} · {time.strftime('%H:%M')}")
        if not taken:
            self.telegram.send("No camera picture available right now (cameras off or not detected).")
        elif sent < taken:
            self.telegram.send(f"Took {taken} photo(s) but {taken - sent} failed to upload "
                               "(network to Telegram timed out). Try /photo again.")
        self.monitor.state.add_event(self.monitor.node_id, f"Telegram: photo request ({sent} sent)")
