from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional


class MessageType(IntEnum):
    NONE = 0
    USER = 1
    BOT = 2


class MessageState(IntEnum):
    NEW = 0
    GENERATING = 1
    FINISH = 2


class ItemType(IntEnum):
    NONE = 0
    TEXT = 1
    IMAGE = 2
    VOICE = 3
    FILE = 4
    VIDEO = 5


class UploadMediaType(IntEnum):
    IMAGE = 1
    VIDEO = 2
    FILE = 3
    VOICE = 4


class TypingStatus(IntEnum):
    TYPING = 1
    CANCEL = 2


@dataclass
class BaseInfo:
    channel_version: str = "0.0.0"


@dataclass
class TextItem:
    text: str = ""


@dataclass
class CDNMedia:
    encrypt_query_param: Optional[str] = None
    aes_key: Optional[str] = None
    encrypt_type: Optional[int] = None
    full_url: Optional[str] = None


@dataclass
class ImageItem:
    media: Optional[CDNMedia] = None
    thumb_media: Optional[CDNMedia] = None
    aeskey: Optional[str] = None
    url: Optional[str] = None
    mid_size: Optional[int] = None
    thumb_size: Optional[int] = None
    thumb_height: Optional[int] = None
    thumb_width: Optional[int] = None
    hd_size: Optional[int] = None


@dataclass
class VoiceItem:
    media: Optional[CDNMedia] = None
    encode_type: Optional[int] = None
    bits_per_sample: Optional[int] = None
    sample_rate: Optional[int] = None
    playtime: Optional[int] = None
    text: Optional[str] = None


@dataclass
class FileItem:
    media: Optional[CDNMedia] = None
    file_name: Optional[str] = None
    md5: Optional[str] = None
    len: Optional[str] = None


@dataclass
class VideoItem:
    media: Optional[CDNMedia] = None
    video_size: Optional[int] = None
    play_length: Optional[int] = None
    video_md5: Optional[str] = None
    thumb_media: Optional[CDNMedia] = None
    thumb_size: Optional[int] = None
    thumb_height: Optional[int] = None
    thumb_width: Optional[int] = None


@dataclass
class RefMessage:
    message_item: Optional["MessageItem"] = None
    title: Optional[str] = None


@dataclass
class MessageItem:
    type: int = 0
    create_time_ms: Optional[int] = None
    update_time_ms: Optional[int] = None
    is_completed: bool = False
    msg_id: Optional[str] = None
    ref_msg: Optional[RefMessage] = None
    text_item: Optional[TextItem] = None
    image_item: Optional[ImageItem] = None
    voice_item: Optional[VoiceItem] = None
    file_item: Optional[FileItem] = None
    video_item: Optional[VideoItem] = None


@dataclass
class WeixinMessage:
    seq: Optional[int] = None
    message_id: Optional[int] = None
    from_user_id: Optional[str] = None
    to_user_id: Optional[str] = None
    client_id: Optional[str] = None
    create_time_ms: Optional[int] = None
    update_time_ms: Optional[int] = None
    delete_time_ms: Optional[int] = None
    session_id: Optional[str] = None
    group_id: Optional[str] = None
    message_type: Optional[int] = None
    message_state: Optional[int] = None
    item_list: Optional[list[MessageItem]] = None
    context_token: Optional[str] = None

    @property
    def text(self) -> str:
        if self.item_list:
            for item in self.item_list:
                if item.text_item and item.text_item.text:
                    return item.text_item.text
        return ""

    @property
    def is_user(self) -> bool:
        return self.message_type == MessageType.USER

    @property
    def is_finished(self) -> bool:
        return self.message_state == MessageState.FINISH


@dataclass
class GetUpdatesRequest:
    get_updates_buf: str = ""
    base_info: Optional[BaseInfo] = None


@dataclass
class GetUpdatesResponse:
    ret: int = 0
    errcode: Optional[int] = None
    errmsg: Optional[str] = None
    msgs: list[WeixinMessage] = field(default_factory=list)
    get_updates_buf: str = ""
    longpolling_timeout_ms: Optional[int] = None


@dataclass
class SendMessageRequest:
    msg: Optional[WeixinMessage] = None
    base_info: Optional[BaseInfo] = None


@dataclass
class SendMessageResponse:
    pass


@dataclass
class GetUploadUrlRequest:
    filekey: str = ""
    media_type: int = 0
    to_user_id: str = ""
    rawsize: int = 0
    rawfilemd5: str = ""
    filesize: int = 0
    thumb_rawsize: Optional[int] = None
    thumb_rawfilemd5: Optional[str] = None
    thumb_filesize: Optional[int] = None
    no_need_thumb: bool = False
    aeskey: Optional[str] = None
    base_info: Optional[BaseInfo] = None


@dataclass
class GetUploadUrlResponse:
    upload_param: str = ""
    thumb_upload_param: Optional[str] = None
    upload_full_url: Optional[str] = None


@dataclass
class GetConfigResponse:
    ret: int = 0
    errmsg: Optional[str] = None
    typing_ticket: Optional[str] = None


@dataclass
class SendTypingRequest:
    ilink_user_id: str = ""
    typing_ticket: str = ""
    status: int = 1
    base_info: Optional[BaseInfo] = None


@dataclass
class SendTypingResponse:
    ret: Optional[int] = None
    errmsg: Optional[str] = None


@dataclass
class AccountInfo:
    user_id: str = ""
    token: str = ""
    uin: str = ""
    nickname: str = ""
    base_url: str = "https://ilinkai.weixin.qq.com"
    wx_user_id: str = ""
