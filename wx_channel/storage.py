import json
import os
import logging
from pathlib import Path
from typing import Optional

from .types import AccountInfo

logger = logging.getLogger(__name__)

_DIR = Path.home() / ".wx_channel"
_FILE = _DIR / "accounts.json"
_BACKUP = _DIR / "accounts.json.bak"


def _ensure_dir() -> None:
    _DIR.mkdir(parents=True, exist_ok=True)


def _chmod_600(path: Path) -> None:
    try:
        os.chmod(str(path), 0o600)
    except OSError:
        pass


def save_account(account: AccountInfo) -> None:
    _ensure_dir()
    accounts = load_all()
    for i, a in enumerate(accounts):
        if a.bot_id == account.bot_id:
            accounts[i] = account
            _write(accounts)
            return
    accounts.append(account)
    _write(accounts)


def load_all() -> list[AccountInfo]:
    if not _FILE.exists():
        return []
    try:
        data = json.loads(_FILE.read_text(encoding="utf-8"))
        # Migrate old "user_id" key to "bot_id"
        for item in data:
            if "user_id" in item and "bot_id" not in item:
                item["bot_id"] = item.pop("user_id")
        return [AccountInfo(**item) for item in data]
    except (json.JSONDecodeError, TypeError) as e:
        logger.warning("Failed to load accounts: %s", e)
        _try_restore_backup()
        return []


def load_one(bot_id: str) -> Optional[AccountInfo]:
    for a in load_all():
        if a.bot_id == bot_id:
            return a
    return None


def remove(bot_id: str) -> bool:
    try:
        accounts = load_all()
    except OSError:
        return False
    filtered = [a for a in accounts if a.bot_id != bot_id]
    if len(filtered) == len(accounts):
        return False
    try:
        _write(filtered)
    except OSError:
        return False
    return True


def _try_restore_backup() -> None:
    if not _BACKUP.exists():
        return
    try:
        data = json.loads(_BACKUP.read_text(encoding="utf-8"))
        _FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.warning("Restored accounts from backup")
    except Exception:
        pass


def _write(accounts: list[AccountInfo]) -> None:
    _ensure_dir()
    data = [a.__dict__ for a in accounts]
    content = json.dumps(data, ensure_ascii=False, indent=2)

    if _FILE.exists():
        try:
            _FILE.rename(_BACKUP)
        except OSError:
            pass

    tmp = _FILE.with_suffix(".tmp")
    tmp.write_text(content, encoding="utf-8")
    _chmod_600(tmp)
    try:
        tmp.replace(_FILE)
    except OSError:
        _FILE.unlink(missing_ok=True)
        tmp.rename(_FILE)
    _chmod_600(_FILE)
