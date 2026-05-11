import json
import logging
from typing import Optional

from ._http import HttpClient
from .errors import ApiError, NetworkError, SessionTimeout
from .types import (
    AccountInfo,
    GetConfigResponse,
    GetUpdatesRequest,
    GetUpdatesResponse,
    GetUploadUrlRequest,
    GetUploadUrlResponse,
    WeixinMessage,
)

logger = logging.getLogger(__name__)

_TIMEOUT_LONGPOLL = 35_000
_TIMEOUT_API = 15_000
_TIMEOUT_CONFIG = 10_000


class iLinkClient:
    def __init__(self, account: AccountInfo):
        self._account = account
        self._http = HttpClient(account.base_url)

    async def open(self) -> None:
        await self._http.open()

    async def close(self) -> None:
        await self._http.close()

    @property
    def token(self) -> str:
        return self._account.token

    async def get_updates(self, cursor: str = "") -> GetUpdatesResponse:
        req = GetUpdatesRequest(get_updates_buf=cursor)
        try:
            data = await self._http.post_json(
                "ilink/bot/getupdates",
                req.__dict__,
                self.token,
                _TIMEOUT_LONGPOLL,
            )
        except NetworkError:
            return GetUpdatesResponse(ret=0, msgs=[], get_updates_buf=cursor)
        return _parse_updates_response(data)

    async def send_message(self, msg: WeixinMessage) -> dict:
        body = {"msg": _msg_to_dict(msg)}
        return await self._http.post_json(
            "ilink/bot/sendmessage",
            body,
            self.token,
            _TIMEOUT_API,
        )

    async def get_config(
        self, ilink_user_id: str, context_token: str = ""
    ) -> GetConfigResponse:
        body: dict = {"ilink_user_id": ilink_user_id}
        if context_token:
            body["context_token"] = context_token
        data = await self._http.post_json(
            "ilink/bot/getconfig",
            body,
            self.token,
            _TIMEOUT_CONFIG,
        )
        return GetConfigResponse(
            ret=data.get("ret", -1),
            errmsg=data.get("errmsg"),
            typing_ticket=data.get("typing_ticket"),
        )

    async def send_typing(
        self, ilink_user_id: str, typing_ticket: str, status: int = 1
    ) -> dict:
        body = {
            "ilink_user_id": ilink_user_id,
            "typing_ticket": typing_ticket,
            "status": status,
        }
        return await self._http.post_json(
            "ilink/bot/sendtyping",
            body,
            self.token,
            _TIMEOUT_CONFIG,
        )

    async def get_upload_url(self, req: GetUploadUrlRequest) -> GetUploadUrlResponse:
        body = {k: v for k, v in req.__dict__.items() if v is not None and k != "base_info"}
        data = await self._http.post_json(
            "ilink/bot/getuploadurl",
            body,
            self.token,
            _TIMEOUT_API,
        )
        return GetUploadUrlResponse(
            upload_param=data.get("upload_param", ""),
            thumb_upload_param=data.get("thumb_upload_param"),
            upload_full_url=data.get("upload_full_url"),
        )


def _msg_to_dict(msg: WeixinMessage) -> dict:
    d: dict = {"from_user_id": msg.from_user_id or ""}
    if msg.to_user_id:
        d["to_user_id"] = msg.to_user_id
    if msg.client_id:
        d["client_id"] = msg.client_id
    if msg.context_token:
        d["context_token"] = msg.context_token
    if msg.message_type is not None:
        d["message_type"] = msg.message_type
    if msg.message_state is not None:
        d["message_state"] = msg.message_state
    if msg.item_list is not None:
        d["item_list"] = [_item_to_dict(it) for it in msg.item_list]
    return d


def _item_to_dict(item) -> dict:
    d = {}
    if item.type:
        d["type"] = item.type
    if item.text_item:
        d["text_item"] = {"text": item.text_item.text}
    if item.image_item and item.image_item.media:
        d["image_item"] = {
            "media": _cdn_to_dict(item.image_item.media),
        }
        if item.image_item.thumb_media:
            d["image_item"]["thumb_media"] = _cdn_to_dict(item.image_item.thumb_media)
        if item.image_item.mid_size is not None:
            d["image_item"]["mid_size"] = item.image_item.mid_size
        if item.image_item.hd_size is not None:
            d["image_item"]["hd_size"] = item.image_item.hd_size
        if item.image_item.aeskey:
            d["image_item"]["aeskey"] = item.image_item.aeskey
    if item.voice_item and item.voice_item.media:
        d["voice_item"] = {
            "media": _cdn_to_dict(item.voice_item.media),
        }
    if item.file_item and item.file_item.media:
        d["file_item"] = {
            "media": _cdn_to_dict(item.file_item.media),
        }
        if item.file_item.file_name:
            d["file_item"]["file_name"] = item.file_item.file_name
        if item.file_item.len:
            d["file_item"]["len"] = item.file_item.len
    if item.video_item and item.video_item.media:
        d["video_item"] = {
            "media": _cdn_to_dict(item.video_item.media),
        }
        if item.video_item.video_size is not None:
            d["video_item"]["video_size"] = item.video_item.video_size
    return d


def _cdn_to_dict(cdn) -> dict:
    d = {}
    if cdn.encrypt_query_param:
        d["encrypt_query_param"] = cdn.encrypt_query_param
    if cdn.aes_key:
        d["aes_key"] = cdn.aes_key
    if cdn.encrypt_type is not None:
        d["encrypt_type"] = cdn.encrypt_type
    return d


def _parse_updates_response(data: dict) -> GetUpdatesResponse:
    ret = data.get("ret", 0)
    errcode = data.get("errcode")
    if errcode == -14 or ret == -14:
        raise SessionTimeout("Session expired, re-login required")
    if ret != 0 and errcode is None:
        logger.warning("getupdates ret=%s (non-fatal), will retry", ret)
        return GetUpdatesResponse(
            ret=ret,
            msgs=[],
            get_updates_buf=data.get("get_updates_buf", ""),
        )
    if ret != 0:
        raise ApiError(errcode or ret, data.get("errmsg", ""))
    msgs = [_parse_message(m) for m in data.get("msgs", [])]
    return GetUpdatesResponse(
        ret=ret,
        msgs=msgs,
        get_updates_buf=data.get("get_updates_buf", ""),
        longpolling_timeout_ms=data.get("longpolling_timeout_ms"),
    )


def _parse_message(raw: dict) -> WeixinMessage:
    return WeixinMessage(
        seq=raw.get("seq"),
        message_id=raw.get("message_id"),
        from_user_id=raw.get("from_user_id"),
        to_user_id=raw.get("to_user_id"),
        client_id=raw.get("client_id"),
        create_time_ms=raw.get("create_time_ms"),
        update_time_ms=raw.get("update_time_ms"),
        delete_time_ms=raw.get("delete_time_ms"),
        session_id=raw.get("session_id"),
        group_id=raw.get("group_id"),
        message_type=raw.get("message_type"),
        message_state=raw.get("message_state"),
        item_list=_parse_item_list(raw.get("item_list")),
        context_token=raw.get("context_token"),
    )


def _parse_item_list(raw_list, depth: int = 0) -> list:
    if not raw_list:
        return []
    return [_parse_item(it, depth) for it in raw_list]


_MAX_REF_DEPTH = 10


def _parse_item(raw: dict, depth: int = 0):
    from .types import (
        CDNMedia,
        FileItem,
        ImageItem,
        MessageItem,
        RefMessage,
        TextItem,
        VideoItem,
        VoiceItem,
    )

    item = MessageItem(
        type=raw.get("type", 0),
        create_time_ms=raw.get("create_time_ms"),
        update_time_ms=raw.get("update_time_ms"),
        is_completed=raw.get("is_completed", False),
        msg_id=raw.get("msg_id"),
    )

    if raw.get("text_item"):
        item.text_item = TextItem(text=(raw["text_item"].get("text", "")))
    if raw.get("image_item"):
        img = raw["image_item"]
        item.image_item = ImageItem(
            media=_parse_cdn(img.get("media")),
            thumb_media=_parse_cdn(img.get("thumb_media")),
            aeskey=img.get("aeskey"),
            url=img.get("url"),
            mid_size=img.get("mid_size"),
            thumb_size=img.get("thumb_size"),
            thumb_height=img.get("thumb_height"),
            thumb_width=img.get("thumb_width"),
            hd_size=img.get("hd_size"),
        )
    if raw.get("voice_item"):
        vc = raw["voice_item"]
        item.voice_item = VoiceItem(
            media=_parse_cdn(vc.get("media")),
            encode_type=vc.get("encode_type"),
            bits_per_sample=vc.get("bits_per_sample"),
            sample_rate=vc.get("sample_rate"),
            playtime=vc.get("playtime"),
            text=vc.get("text"),
        )
    if raw.get("file_item"):
        f = raw["file_item"]
        item.file_item = FileItem(
            media=_parse_cdn(f.get("media")),
            file_name=f.get("file_name"),
            md5=f.get("md5"),
            len=f.get("len"),
        )
    if raw.get("video_item"):
        vid = raw["video_item"]
        item.video_item = VideoItem(
            media=_parse_cdn(vid.get("media")),
            video_size=vid.get("video_size"),
            play_length=vid.get("play_length"),
            video_md5=vid.get("video_md5"),
            thumb_media=_parse_cdn(vid.get("thumb_media")),
            thumb_size=vid.get("thumb_size"),
            thumb_height=vid.get("thumb_height"),
            thumb_width=vid.get("thumb_width"),
        )
    if raw.get("ref_msg") and depth < _MAX_REF_DEPTH:
        ref = raw["ref_msg"]
        item.ref_msg = RefMessage(
            message_item=_parse_item(ref["message_item"], depth + 1) if ref.get("message_item") else None,
            title=ref.get("title"),
        )

    return item


def _parse_cdn(raw):
    if not raw:
        return None
    from .types import CDNMedia
    return CDNMedia(
        encrypt_query_param=raw.get("encrypt_query_param"),
        aes_key=raw.get("aes_key"),
        encrypt_type=raw.get("encrypt_type"),
        full_url=raw.get("full_url"),
    )
