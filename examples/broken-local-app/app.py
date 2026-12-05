"""Sample module with classic 'works on my machine' issues for womm demo."""

import fcntl
import yaml

DATA_FILE = r"C:\Users\alex\projects\data.csv"
CACHE_PATH = "/tmp/womm-demo-cache.txt"


def load_notes(path: str) -> str:
    """Read a text file without explicit UTF-8 encoding."""
    with open(path, "r") as handle:
        return handle.read()
