import asyncio
import base64
import logging
import uuid
from typing import AsyncIterator, Callable, Optional, Union

from .auth import qr_login
from .client import iLinkClient
from .errors import SessionTimeout
from .storage import load_all, load_one
from .types import (
    AccountInfo,
    ItemType,
    WeixinMessage,
)

logger = logging.getLogger(__name__)

MessageHandler = Callable[[WeixinMessage], None]
AsyncMessageHandler = Callable[[WeixinMessage], "asyncio.Future | None"]
AnyHandler = Union[MessageHandler, AsyncMessageHandler]

_RECONNECT_DELAY = 5.0
_DEFAULT_LONGPOLL_MS = 35000
_MESSAGE_QUEUE_SIZE = 256

_SENTINEL = WeixinMessage()


def _gen_client_id() -> str:
    return f"wx_channel_{uuid.uuid4().hex[:12]}"


def _to_base64(hex_str: str) -> str:
    return base64.b64encode(hex_str.encode("ascii")).decode()


def _to_base64_raw(hex_str: str) -> str:
    return base64.b64encode(bytes.fromhex(hex_str)).decode()


class WxChannel:
    def __init__(self, account: AccountInfo):
        self._account = account
        self._client: Optional[iLinkClient] = None
        self._handler_refs: dict[int, AnyHandler] = {}
        self._handler_seq = 0
        self._queue: asyncio.Queue[WeixinMessage] = asyncio.Queue(_MESSAGE_QUEUE_SIZE)
        self._task: Optional[asyncio.Task] = None
        self._cursor = ""
        self._running = False

    @classmethod
    async def from_login(cls, timeout_sec: float = 300) -> "WxChannel":
        account = await qr_login(timeout_sec=timeout_sec)
        return cls(account)

    @classmethod
    async def from_saved(cls, bot_id: str) -> Optional["WxChannel"]:
        account = load_one(bot_id)
        if account is None:
            return None
        return cls(account)

    @staticmethod
    def list_accounts() -> list[AccountInfo]:
        return load_all()

    @property
    def bot_id(self) -> str:
        return self._account.bot_id

    @property
    def wx_user_id(self) -> str:
        return self._account.wx_user_id

    @property
    def is_connected(self) -> bool:
        return self._running

    def on_message(self, handler: AnyHandler) -> Callable[[], None]:
        self._handler_seq += 1
        seq = self._handler_seq
        self._handler_refs[seq] = handler

        def unsubscribe():
            self._handler_refs.pop(seq, None)

        return unsubscribe

    async def messages(self) -> AsyncIterator[WeixinMessage]:
        while self._running:
            msg = await self._queue.get()
            if msg is _SENTINEL:
                break
            try:
                yield msg
            except GeneratorExit:
                break

    async def connect(self) -> None:
        if self._running:
            return
        self._running = True
        self._handler_refs.clear()
        self._client = iLinkClient(self._account)
        await self._client.open()
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("WxChannel connected bot=%s", self._account.bot_id)

    async def disconnect(self) -> None:
        self._running = False
        self._handler_refs.clear()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._client:
            await self._client.close()
            self._client = None
        self._unblock_queue()
        logger.info("WxChannel disconnected bot=%s", self._account.bot_id)

    async def send_text(
        self,
        to_user_id: str,
        text: str,
        context_token: str = "",
    ) -> bool:
        from .types import MessageType, MessageState
        msg = WeixinMessage(
            from_user_id="",
            to_user_id=to_user_id,
            client_id=_gen_client_id(),
            context_token=context_token or "",
            message_type=MessageType.BOT,
            message_state=MessageState.FINISH,
            item_list=[
                self._build_text_item(text)
            ],
        )
        try:
            await self._require_client().send_message(msg)
            return True
        except Exception:
            logger.exception("send_text failed")
            return False

    async def save_media(
        self,
        item: "MessageItem",
        save_dir: str = ".",
    ) -> str | None:
        """Download and decrypt media from a received message item. Returns saved path or None."""
        from .cdn import download_media

        cdn = None
        name = "media.bin"

        if item.image_item and item.image_item.media:
            cdn = item.image_item.media
            name = f"img_{_gen_client_id()}.jpg"
        elif item.file_item and item.file_item.media:
            cdn = item.file_item.media
            name = item.file_item.file_name or f"file_{_gen_client_id()}.bin"
        elif item.video_item and item.video_item.media:
            cdn = item.video_item.media
            name = f"video_{_gen_client_id()}.mp4"
        elif item.voice_item and item.voice_item.media:
            cdn = item.voice_item.media
            enc = item.voice_item.encode_type or 0
            ext = {1: "pcm", 2: "adpcm", 3: "feature", 4: "spx", 5: "amr", 6: "silk", 7: "mp3", 8: "ogg"}.get(enc, "silk")
            name = f"voice_{_gen_client_id()}.{ext}"

        if cdn is None or not cdn.encrypt_query_param or not cdn.aes_key:
            return None

        data = await download_media(
            encrypt_query_param=cdn.encrypt_query_param,
            aes_key_b64=cdn.aes_key,
            full_url=cdn.full_url or "",
        )

        import os
        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir, name)
        with open(save_path, "wb") as f:
            f.write(data)
        logger.info("save_media: saved to %s (%d bytes)", save_path, len(data))
        return save_path

    async def send_typing(
        self, ilink_user_id: str, status: int = 1
    ) -> bool:
        client = self._require_client()
        try:
            config = await client.get_config(ilink_user_id)
            if not config.typing_ticket:
                return False
            await client.send_typing(
                ilink_user_id, config.typing_ticket, status
            )
            return True
        except Exception:
            logger.exception("send_typing failed")
            return False

    async def send_image(
        self,
        to_user_id: str,
        file_path: str,
        context_token: str = "",
    ) -> bool:
        from .cdn import upload_media
        from .types import UploadMediaType

        try:
            logger.info("send_image: uploading %s -> %s", file_path, to_user_id)
            uploaded = await upload_media(
                file_path, to_user_id, self._account, UploadMediaType.IMAGE,
            )
            logger.info("send_image: CDN upload ok, sending message")
        except Exception:
            logger.exception("send_image upload failed")
            return False

        from .types import CDNMedia, ImageItem, MessageItem, MessageType, MessageState
        msg = WeixinMessage(
            from_user_id="",
            to_user_id=to_user_id,
            client_id=_gen_client_id(),
            context_token=context_token or "",
            message_type=MessageType.BOT,
            message_state=MessageState.FINISH,
            item_list=[MessageItem(
                type=ItemType.IMAGE,
                image_item=ImageItem(
                    media=CDNMedia(
                        encrypt_query_param=uploaded.download_encrypted_query_param,
                        aes_key=_to_base64(uploaded.aeskey),
                        encrypt_type=1,
                    ),
                    mid_size=uploaded.file_size_ciphertext,
                ),
            )],
        )
        try:
            await self._require_client().send_message(msg)
            logger.info("send_image: message sent OK")
            return True
        except Exception:
            logger.exception("send_image failed")
            return False

    async def send_file(
        self,
        to_user_id: str,
        file_path: str,
        file_name: str = "",
        context_token: str = "",
    ) -> bool:
        from .cdn import upload_media
        from .types import UploadMediaType

        try:
            logger.info("send_file: uploading %s -> %s", file_path, to_user_id)
            uploaded = await upload_media(
                file_path, to_user_id, self._account, UploadMediaType.FILE,
            )
            logger.info("send_file: CDN upload ok, sending message")
        except Exception:
            logger.exception("send_file upload failed")
            return False

        from .types import CDNMedia, FileItem, MessageItem, MessageType, MessageState
        name = file_name or file_path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
        msg = WeixinMessage(
            from_user_id="",
            to_user_id=to_user_id,
            client_id=_gen_client_id(),
            context_token=context_token or "",
            message_type=MessageType.BOT,
            message_state=MessageState.FINISH,
            item_list=[MessageItem(
                type=ItemType.FILE,
                file_item=FileItem(
                    media=CDNMedia(
                        encrypt_query_param=uploaded.download_encrypted_query_param,
                        aes_key=_to_base64(uploaded.aeskey),
                        encrypt_type=1,
                    ),
                    file_name=name,
                    len=str(uploaded.file_size),
                ),
            )],
        )
        try:
            await self._require_client().send_message(msg)
            logger.info("send_file: message sent OK")
            return True
        except Exception:
            logger.exception("send_file failed")
            return False

    @staticmethod
    def _build_text_item(text: str):
        from .types import MessageItem, TextItem
        return MessageItem(
            type=ItemType.TEXT,
            text_item=TextItem(text=text),
        )

    def _unblock_queue(self) -> None:
        try:
            self._queue.put_nowait(_SENTINEL)
        except asyncio.QueueFull:
            pass

    async def _poll_loop(self) -> None:
        while self._running:
            try:
                await self._poll_once()
            except asyncio.CancelledError:
                raise
            except SessionTimeout:
                logger.error("Session timeout, stopping")
                self._running = False
                self._unblock_queue()
                break
            except Exception:
                logger.exception("Poll error, reconnecting in %ss", _RECONNECT_DELAY)
                await asyncio.sleep(_RECONNECT_DELAY)

    async def _poll_once(self) -> None:
        resp = await self._require_client().get_updates(self._cursor)
        if resp.errcode is not None and resp.errcode != 0:
            logger.error("getUpdates error: code=%s msg=%s", resp.errcode, resp.errmsg)
            return

        self._cursor = resp.get_updates_buf
        for raw_msg in resp.msgs:
            msg = _parse_message(raw_msg)
            if msg is None:
                continue
            for handler in list(self._handler_refs.values()):
                try:
                    result = handler(msg)
                    if asyncio.iscoroutine(result):
                        asyncio.create_task(result)
                except Exception:
                    logger.exception("Handler error")
            try:
                self._queue.put_nowait(msg)
            except asyncio.QueueFull:
                logger.warning("Message queue full, dropping oldest")
                try:
                    self._queue.get_nowait()
                    self._queue.put_nowait(msg)
                except Exception:
                    pass

        if not resp.msgs:
            timeout_ms = resp.longpolling_timeout_ms or _DEFAULT_LONGPOLL_MS
            await asyncio.sleep(timeout_ms / 1000.0)

    def _require_client(self) -> iLinkClient:
        if self._client is None:
            raise RuntimeError("Channel not connected. Call connect() first.")
        return self._client


def _parse_message(raw) -> Optional[WeixinMessage]:
    if isinstance(raw, WeixinMessage):
        return raw
    if isinstance(raw, dict):
        from .client import _parse_message as _parse
        return _parse(raw)
    return None
