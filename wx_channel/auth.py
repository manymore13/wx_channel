import asyncio
import json
import logging

import qrcode

from ._http import HttpClient
from .config import DEFAULT_BOT_TYPE, FIXED_BASE_URL
from .errors import LoginFailed, LoginTimeout
from .storage import save_account, load_all, remove
from .types import AccountInfo

logger = logging.getLogger(__name__)

_POLL_TIMEOUT_MS = 35000
_LOGIN_TTL_SEC = 300
_MAX_QR_REFRESH = 3


async def qr_login(timeout_sec: float = _LOGIN_TTL_SEC) -> AccountInfo:
    http = HttpClient(FIXED_BASE_URL)
    await http.open()
    try:
        return await _do_login(http, timeout_sec)
    finally:
        await http.close()


async def _do_login(http: HttpClient, timeout_sec: float) -> AccountInfo:
    deadline = asyncio.get_event_loop().time() + timeout_sec
    current_base_url = FIXED_BASE_URL
    qr_refresh = 0
    poll_http: HttpClient = http

    qr_id, qr_url = await _fetch_qr(http)
    _print_qr(qr_url)

    while True:
        if asyncio.get_event_loop().time() >= deadline:
            raise LoginTimeout("QR login timed out")

        poll = await _poll_status(poll_http, current_base_url, qr_id)
        if poll is None:
            await asyncio.sleep(1.0)
            continue

        status = poll["status"]

        if status == "wait":
            await asyncio.sleep(1.0)
            continue

        if status == "scanned":
            print("\n[QR scanned, confirm on phone...]")
            await asyncio.sleep(1.0)
            continue

        if status == "scanned_but_redirect":
            host = poll.get("redirect_host")
            if host:
                current_base_url = f"https://{host}"
                if poll_http is http:
                    poll_http = HttpClient(current_base_url)
                    await poll_http.open()
                logger.info("QR redirect -> %s", current_base_url)
            await asyncio.sleep(1.0)
            continue

        if status == "expired":
            qr_refresh += 1
            if qr_refresh > _MAX_QR_REFRESH:
                await _close_poll_http(poll_http, http)
                raise LoginFailed("QR code expired too many times")
            logger.info("QR expired, refreshing (%s/%s)", qr_refresh, _MAX_QR_REFRESH)
            qr_id, qr_url = await _fetch_qr(http)
            _print_qr(qr_url)
            current_base_url = FIXED_BASE_URL
            await _close_poll_http(poll_http, http)
            poll_http = http
            continue

        if status == "confirmed":
            await _close_poll_http(poll_http, http)
            return _build_account(poll)

        logger.warning("Unknown QR status: %s", status)
        await asyncio.sleep(1.0)


async def _close_poll_http(poll_http: HttpClient, main_http: HttpClient) -> None:
    if poll_http is not main_http:
        await poll_http.close()


async def _fetch_qr(http: HttpClient) -> tuple[str, str]:
    endpoint = f"ilink/bot/get_bot_qrcode?bot_type={DEFAULT_BOT_TYPE}"
    text = await http.get(endpoint)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise LoginFailed(f"Invalid QR response: {text[:200]}")
    qr_id = data.get("qrcode", "")
    qr_url = data.get("qrcode_img_content", "")
    if not qr_id:
        raise LoginFailed("No qrcode in response")
    return qr_id, qr_url


async def _poll_status(
    http: HttpClient,
    base_url: str,
    qr_id: str,
) -> dict | None:
    endpoint = f"ilink/bot/get_qrcode_status?qrcode={qr_id}"
    try:
        text = await http.get(endpoint, timeout_ms=_POLL_TIMEOUT_MS)
    except Exception:
        return None

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None

    status = data.get("status", "wait")
    return {
        "status": status,
        "bot_token": data.get("bot_token"),
        "ilink_bot_id": data.get("ilink_bot_id"),
        "baseurl": data.get("baseurl"),
        "ilink_user_id": data.get("ilink_user_id"),
        "redirect_host": data.get("redirect_host"),
    }


def _build_account(poll: dict) -> AccountInfo:
    token = poll.get("bot_token", "")
    user_id = poll.get("ilink_bot_id", "")
    base_url = poll.get("baseurl") or FIXED_BASE_URL
    wx_user_id = poll.get("ilink_user_id", "")
    if not token or not user_id:
        raise LoginFailed("Login confirmed but missing token or bot_id")
    account = AccountInfo(
        user_id=user_id,
        token=token,
        base_url=base_url,
        wx_user_id=wx_user_id,
    )
    _clear_stale(account)
    save_account(account)
    return account


def _clear_stale(account: AccountInfo) -> None:
    if not account.wx_user_id:
        return
    for old in load_all():
        if old.user_id != account.user_id and old.wx_user_id == account.wx_user_id:
            logger.info("Removing stale account %s (same wx user)", old.user_id)
            remove(old.user_id)


def _print_qr(url: str) -> None:
    if not url:
        print("\n>>> Scan the QR code with WeChat to login <<<\n")
        return
    try:
        qr = qrcode.QRCode(border=2)
        qr.add_data(url)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception as e:
        logger.debug("QR print failed: %s", e)
        print(f"\n>>> Open this URL to scan: {url} <<<\n")
        return
    print("\n>>> Scan QR with WeChat to login <<<\n")
