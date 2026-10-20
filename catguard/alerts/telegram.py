"""Telegram alerts: what changed, since when, and whether a household cause was found."""


class Telegram:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token, self.chat_id = bot_token, chat_id

    def send(self, text: str) -> None:
        raise NotImplementedError("TODO: python-telegram-bot sendMessage; retry with backoff")

    @staticmethod
    def format_alert(cat: str, anomaly: dict) -> str:
        feats = ", ".join(anomaly.get("features", []))
        return (f"CatGuard: {cat}'s sleep has changed since {anomaly.get('since')} ({feats}). "
                "No household cause found. Worth a closer look or a call to the vet.")
