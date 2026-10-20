"""Load a node's YAML config and expose it as a nested object."""
from pathlib import Path
import yaml


class Config(dict):
    """Dict with attribute access, nested. ``cfg.camera.fps`` reads ``cfg["camera"]["fps"]``."""

    def __getattr__(self, name):
        try:
            value = self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc
        return Config(value) if isinstance(value, dict) else value


def load(path: str | Path) -> Config:
    path = Path(path)
    if not path.exists():
        example = path.with_suffix(".example.yaml")
        raise FileNotFoundError(f"{path} not found. Copy {example.name} to {path.name} and edit it.")
    with open(path) as f:
        return Config(yaml.safe_load(f))
