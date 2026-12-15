"""Telegram alerts over the Bot HTTP API (standard library only).

Setup: create a bot with @BotFather, send it any message from your phone, then read your
chat id from https://api.telegram.org/bot<TOKEN>/getUpdates. Put both in the node config.
"""
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import uuid

log = logging.getLogger("catguard.telegram")


class Telegram:
    def __init__(self, bot_token: str = "", chat_id: str = ""):
        self.bot_token, self.chat_id = bot_token or "", str(chat_id or "")

    @property
    def enabled(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send(self, text: str, timeout: float = 10) -> bool:
        if not self.enabled:
            log.warning("Telegram not configured; message not sent: %s", text)
            return False
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": self.chat_id, "text": text}).encode()
        try:
            with urllib.request.urlopen(url, data=data, timeout=timeout) as resp:
                ok = json.load(resp).get("ok", False)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            log.warning("Telegram send failed: %s", exc)
            return False
        log.info("Telegram sent: %s", ok)
        return ok

    def send_photo(self, jpeg: bytes, caption: str = "", timeout: float = 30, attempts: int = 2) -> bool:
        """Upload one JPEG; retried because uploads sometimes time out on flaky (campus) networks."""
        if not self.enabled:
            return False
        for attempt in range(1, attempts + 1):
            if self._send_photo_once(jpeg, caption, timeout):
                return True
            if attempt < attempts:
                log.info("Retrying Telegram photo (attempt %d of %d)", attempt + 1, attempts)
        return False

    def _send_photo_once(self, jpeg: bytes, caption: str, timeout: float) -> bool:
        boundary = uuid.uuid4().hex
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                 for k, v in (("chat_id", self.chat_id), ("caption", caption))]
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="cam.jpg"\r\n'
                     "Content-Type: image/jpeg\r\n\r\n".encode() + jpeg + f"\r\n--{boundary}--\r\n".encode())
        req = urllib.request.Request(f"https://api.telegram.org/bot{self.bot_token}/sendPhoto", data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp).get("ok", False)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            log.warning("Telegram photo failed: %s", exc)
            return False

    def call(self, method: str, params: dict, timeout: float = 10):
        """Any Bot API method; returns its ``result``. Raises on network or API errors."""
        url = f"https://api.telegram.org/bot{self.bot_token}/{method}"
        data = urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (list, dict)) else v
                                       for k, v in params.items()}).encode()
        with urllib.request.urlopen(url, data=data, timeout=timeout) as resp:
            body = json.load(resp)
        if not body.get("ok"):
            raise RuntimeError(body.get("description", "Telegram error"))
        return body["result"]

    @staticmethod
    def format_alert(cat: str, anomaly: dict) -> str:
        feats = ", ".join(anomaly.get("features", []))
        return (f"CatGuard: {cat}'s sleep has changed since {anomaly.get('since')} ({feats}). "
                "No household cause found. Worth a closer look or a call to the vet.")

    @staticmethod
    def format_test(cat: str, snapshot: dict) -> str:
        lines = [f"CatGuard test alert for {cat or 'your cat'}"]
        for node_id, node in sorted(snapshot.get("nodes", {}).items()):
            v = node.get("vision", {})
            e = node.get("environment", {})
            where = "online" if node.get("online") else "offline"
            cat_line = (f"cat {v.get('activity', '?')}" if v.get("cat_present") else "no cat in view")
            temp = f", {e['temp_c']} °C" if "temp_c" in e else ""
            lines.append(f"• {node_id}: {where}, {cat_line}{temp}")
        return "\n".join(lines)
