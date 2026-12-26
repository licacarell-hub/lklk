import json
import os
from typing import List, Dict
import config


def load_queue() -> List[Dict]:
    if not os.path.exists(config.QUEUE_PATH):
        return []
    try:
        with open(config.QUEUE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_queue(items: List[Dict]):
    with open(config.QUEUE_PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def is_in_queue(url: str) -> bool:
    return any(item.get("source_url") == url for item in load_queue())


def enqueue_article(item: Dict) -> bool:
    queue = load_queue()
    if any(x.get("source_url") == item.get("source_url") for x in queue):
        return False
    queue.append(item)
    save_queue(queue)
    return True
