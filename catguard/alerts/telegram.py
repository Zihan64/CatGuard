"""Telegram alerts over the Bot HTTP API (standard library only).

Setup: create a bot with @BotFather, send it any message from your phone, then read your
chat id from https://api.telegram.org/bot<TOKEN>/getUpdates. Put both in the node config.
"""
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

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
