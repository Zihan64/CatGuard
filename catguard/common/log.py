"""Logging setup shared by both nodes (journald picks this up under systemd)."""
import logging
import sys


def setup(node_id: str, level: str = "INFO") -> logging.Logger:
    logging.basicConfig(
        level=level,
        stream=sys.stdout,
        format=f"%(asctime)s {node_id} %(levelname)s %(name)s: %(message)s",
    )
    return logging.getLogger("catguard")
