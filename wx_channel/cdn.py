import logging
from dataclasses import dataclass
from typing import Optional

import aiohttp

from ._http import HttpClient
from .crypto import aes_ecb_decrypt, aes_ecb_encrypt, md5_hex, random_bytes
from .config import CDN_BASE_URL
from .errors import NetworkError
from .types import AccountInfo, GetUploadUrlRequest, UploadMediaType

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3


@dataclass
class UploadedFileInfo:
    filekey: str = ""
    download_encrypted_query_param: str = ""
    aeskey: str = ""
    file_size: int = 0
    file_size_ciphertext: int = 0


async def upload_media(
    file_path: str,
    to_user_id: str,
    account: AccountInfo,
    media_type: UploadMediaType,
) -> UploadedFileInfo:
    with open(file_path, "rb") as f:
        plaintext = f.read()

    rawsize = len(plaintext)
    rawfilemd5 = md5_hex(plaintext)
    filekey = random_bytes(16).hex()
    aeskey = random_bytes(16)

    from .crypto import aes_ecb_padded_size
    filesize = aes_ecb_padded_size(rawsize)

    logger.debug("upload_media: path=%s rawsize=%s filesize=%s", file_path, rawsize, filesize)

    client = HttpClient(account.base_url)
    await client.open()
    try:
        req = GetUploadUrlRequest(
            filekey=filekey,
            media_type=int(media_type),
            to_user_id=to_user_id,
            rawsize=rawsize,
            rawfilemd5=rawfilemd5,
            filesize=filesize,
            no_need_thumb=True,
            aeskey=aeskey.hex(),
        )
        data = await client.post_json(
            "ilink/bot/getuploadurl",
            {k: v for k, v in req.__dict__.items() if v is not None and k != "base_info"},
            account.token,
            timeout_ms=15_000,
        )
    finally:
        await client.close()

    upload_full_url = (data.get("upload_full_url") or "").strip()
    upload_param = data.get("upload_param") or ""
    if not upload_full_url and not upload_param:
        raise NetworkError("getUploadUrl returned no upload URL")

    download_encrypted_query_param = await _upload_to_cdn(
        plaintext=plaintext,
        aeskey=aeskey,
        upload_full_url=upload_full_url,
        upload_param=upload_param,
        filekey=filekey,
    )

    return UploadedFileInfo(
        filekey=filekey,
        download_encrypted_query_param=download_encrypted_query_param,
        aeskey=aeskey.hex(),
        file_size=rawsize,
        file_size_ciphertext=filesize,
    )


async def download_media(
    encrypt_query_param: str,
    aes_key_b64: str,
    full_url: str = "",
) -> bytes:
    import base64
    decoded = base64.b64decode(aes_key_b64)

    if len(decoded) == 16:
        aeskey_bytes = decoded
    elif len(decoded) == 32:
        hex_str = decoded.decode("ascii")
        if not all(c in "0123456789abcdefABCDEF" for c in hex_str):
            raise NetworkError(f"aes_key decoded to 32 non-hex bytes")
        aeskey_bytes = bytes.fromhex(hex_str)
    else:
        raise NetworkError(f"aes_key must decode to 16 raw bytes or 32 hex chars, got {len(decoded)}")

    if full_url:
        cdn_url = full_url
    else:
        from urllib.parse import quote
        cdn_url = f"{CDN_BASE_URL}/download?encrypted_query_param={quote(encrypt_query_param)}"

    logger.debug("CDN download: url=%s", cdn_url[:80])

    async with aiohttp.ClientSession() as session:
        async with session.get(
            cdn_url,
            timeout=aiohttp.ClientTimeout(total=120),
        ) as resp:
            if resp.status != 200:
                text = await resp.text()
                raise NetworkError(f"CDN download HTTP {resp.status}: {text[:200]}")
            ciphertext = await resp.read()

    plaintext = aes_ecb_decrypt(ciphertext, aeskey_bytes)
    logger.debug("CDN download ok: size=%s", len(plaintext))
    return plaintext


async def _upload_to_cdn(
    plaintext: bytes,
    aeskey: bytes,
    upload_full_url: str,
    upload_param: str,
    filekey: str,
) -> str:
    ciphertext = aes_ecb_encrypt(plaintext, aeskey)

    if upload_full_url:
        cdn_url = upload_full_url
    else:
        from urllib.parse import quote
        cdn_url = f"{CDN_BASE_URL}/upload?encrypted_query_param={quote(upload_param)}&filekey={quote(filekey)}"

    logger.debug("CDN upload: url=%s size=%s", cdn_url[:80], len(ciphertext))

    last_error = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    cdn_url,
                    data=ciphertext,
                    headers={"Content-Type": "application/octet-stream"},
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as resp:
                    if 400 <= resp.status < 500:
                        text = await resp.text()
                        raise NetworkError(f"CDN client error {resp.status}: {text[:200]}")
                    if resp.status != 200:
                        text = await resp.text()
                        raise NetworkError(f"CDN server error {resp.status}: {text[:200]}")
                    download_param = resp.headers.get("x-encrypted-param") or ""
                    if not download_param:
                        raise NetworkError("CDN response missing x-encrypted-param header")
                    logger.debug("CDN upload success attempt=%s", attempt)
                    return download_param
        except NetworkError:
            raise
        except Exception as e:
            last_error = e
            logger.warning("CDN upload attempt %s/%s failed: %s", attempt, _MAX_RETRIES, e)

    raise NetworkError(f"CDN upload failed after {_MAX_RETRIES} attempts: {last_error}")
