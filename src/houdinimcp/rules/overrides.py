"""The log of the reasons that agents gave to get past a rule. The user reads it."""
import json
import os
import time

from .. import protocol


def log_file():
    return os.path.join(protocol.data_dir(), "rule_overrides.jsonl")


def write(**record):
    os.makedirs(protocol.data_dir(), exist_ok=True)
    with open(log_file(), "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **record},
                                ensure_ascii=False) + "\n")
