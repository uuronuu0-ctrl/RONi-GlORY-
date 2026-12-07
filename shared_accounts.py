"""Shared JSON account-store compatibility layer."""
import json, os, tempfile, threading
from pathlib import Path

_LOCK = threading.RLock()
_FIELDS = ("uid", "pass", "name", "region", "open_id", "access_token", "jwt",
           "ingame_id", "game_url", "platform")

def _clean(value):
    if value is None:
        return ""
    return str(value).replace("\n", " ").replace("\r", " ")

def _normalise(rec):
    if not isinstance(rec, dict):
        raise ValueError("account record must be an object")
    uid = _clean(rec.get("uid"))
    if not uid:
        raise ValueError("account uid is required")
    item = {k: rec.get(k, 4 if k == "platform" else "") for k in _FIELDS}
    item["uid"] = uid
    item["ingame_id"] = int(item.get("ingame_id") or 0)
    item["platform"] = int(item.get("platform") or 4)
    return item

def _read(path):
    p = Path(path)
    if not p.exists():
        return []
    raw = p.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("account.json must contain a JSON array of account objects")
    return [_normalise(x) for x in data]

def _write_atomic(path, records):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".account-", dir=str(p.parent), text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, p)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)

def load_accounts(path="account.json", *, preserve_slots=False):
    """Load JSON account records; preserve invalid positions when requested."""
    with _LOCK:
        try:
            records = _read(path)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            if preserve_slots:
                return [None]
            raise
        rows, seen = [], set()
        for rec in records:
            uid = rec["uid"]
            if uid in seen and not preserve_slots:
                continue
            seen.add(uid)
            rows.append(rec)
        return rows

def append_account(account, path="account.json"):
    item = _normalise(account)
    with _LOCK:
        current = _read(path)
        if any(x["uid"] == item["uid"] for x in current):
            raise ValueError("duplicate account uid")
        current.append(item)
        _write_atomic(path, current)

def update_account(uid, updates, path="account.json"):
    with _LOCK:
        current = _read(path)
        matches = [i for i, rec in enumerate(current) if str(rec["uid"]) == str(uid)]
        if len(matches) != 1:
            raise ValueError("account uid missing or duplicated")
        idx = matches[0]
        current[idx].update({k: v for k, v in updates.items() if k in _FIELDS and k != "uid"})
        current[idx] = _normalise(current[idx])
        _write_atomic(path, current)
