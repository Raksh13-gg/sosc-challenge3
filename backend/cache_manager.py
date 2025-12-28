import json
import time
import hashlib
from pathlib import Path
from typing import Dict, Any

from .config import CACHE_FILE


class CacheManager:
    def __init__(self, path: Path = CACHE_FILE):
        self.path = path
        self._ensure_file()

    def _ensure_file(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("{}", encoding="utf-8")

    def _load(self) -> Dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, data: Dict[str, Any]):
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @staticmethod
    def make_key(query: str) -> str:
        return hashlib.md5(query.strip().lower().encode("utf-8")).hexdigest()

    def get(self, query: str) -> Dict[str, Any] | None:
        data = self._load()
        key = self.make_key(query)
        return data.get(key)

    def append(self, query: str, response_payload: Dict[str, Any]) -> Dict[str, Any]:
        data = self._load()
        key = self.make_key(query)
        entry = {
            "timestamp": time.time(),
            "response": response_payload,
        }
        data[key] = entry
        self._save(data)
        return entry
