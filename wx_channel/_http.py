import base64
import json
import secrets
import struct
import logging
from typing import Optional

import aiohttp

from .config import DEFAULT_APP_ID, DEFAULT_CHANNEL_VERSION, FIXED_BASE_URL
from .errors import NetworkError
from .types import BaseInfo

logger = logging.getLogger(__name__)

HEADER_AUTH_TYPE = "ilink_bot_token"
_MAX_CONNECTIONS = 8


def _random_uin() -> str:
    u32 = secrets.randbits(32) & 0xFFFFFFFF
    return base64.b64encode(str(u32).encode()).decode()


def _build_base_info() -> BaseInfo:
    return BaseInfo(channel_version=DEFAULT_CHANNEL_VERSION)


def _build_common_headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    if DEFAULT_APP_ID:
        headers["iLink-App-Id"] = DEFAULT_APP_ID
    return headers


def _build_post_headers(token: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "AuthorizationType": HEADER_AUTH_TYPE,
        "Authorization": f"Bearer {token}",
        "X-WECHAT-UIN": _random_uin(),
        **_build_common_headers(),
    }


class HttpClient:
    def __init__(self, base_url: str = FIXED_BASE_URL):
        self._base_url = base_url.rstrip("/")
        self._session: Optional[aiohttp.ClientSession] = None

    async def open(self) -> None:
        if self._session is not None:
            await self.close()
        connector = aiohttp.TCPConnector(limit=_MAX_CONNECTIONS)
        self._session = aiohttp.ClientSession(
            base_url=self._base_url,
            connector=connector,
        )

    async def close(self) -> None:
        if self._session is None:
            return
        try:
            await self._session.close()
        finally:
            self._session = None

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None:
            raise RuntimeError("HttpClient not opened")
        return self._session

    async def get(self, endpoint: str, timeout_ms: Optional[int] = None) -> str:
        headers = _build_common_headers()
        kwargs = {}
        if timeout_ms and timeout_ms > 0:
            kwargs["timeout"] = aiohttp.ClientTimeout(total=timeout_ms / 1000)
        try:
            async with self.session.get(endpoint, headers=headers, **kwargs) as resp:
                return await resp.text()
        except aiohttp.ClientError as e:
            raise NetworkError(f"GET {endpoint}: {e}") from e

    async def post(
        self,
        endpoint: str,
        body: dict,
        token: str,
        timeout_ms: Optional[int] = None,
    ) -> str:
        if not token or not token.strip():
            raise NetworkError("POST: token is empty")
        body_with_info = {
            k: v for k, v in body.items() if k != "base_info"
        }
        body_with_info["base_info"] = _build_base_info().__dict__
        json_body = json.dumps(body_with_info, ensure_ascii=False)
        headers = _build_post_headers(token.strip())
        kwargs = {}
        if timeout_ms and timeout_ms > 0:
            kwargs["timeout"] = aiohttp.ClientTimeout(total=timeout_ms / 1000)
        try:
            async with self.session.post(endpoint, data=json_body, headers=headers, **kwargs) as resp:
                text = await resp.text()
                if not resp.ok:
                    raise NetworkError(f"POST {endpoint}: HTTP {resp.status}: {text[:200]}")
                return text
        except aiohttp.ClientError as e:
            raise NetworkError(f"POST {endpoint}: {e}") from e

    async def post_json(
        self,
        endpoint: str,
        body: dict,
        token: str,
        timeout_ms: Optional[int] = None,
    ) -> dict:
        text = await self.post(endpoint, body, token, timeout_ms)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise NetworkError(f"POST {endpoint}: invalid JSON: {text[:200]}")
