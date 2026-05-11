# wx-channel

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](./LICENSE)
[![PyPI](https://img.shields.io/pypi/v/wx-channel)](https://pypi.org/project/wx-channel/)

**wx-channel** is an async Python SDK for the WeChat iLink bot channel.  
It lets you log in via QR code, send/receive messages (text, image, file, video, voice), and build WeChat bots with just a few lines of code.

**wx-channel** 是一个 Python 异步微信 iLink 消息通道 SDK。  
通过二维码登录，收发文字/图片/文件/视频/语音消息，几行代码即可构建微信机器人。

---

## Features | 功能

- QR code login with account persistence
- Receive real-time messages via long-polling (text, image, file, video, voice)
- Send text, image, file messages
- CDN upload/download with AES-ECB encryption
- Multi-handler subscription and async message iterator
- Session management (connect/disconnect with auto-reconnect)

- 二维码扫码登录，账号信息本地持久化
- 长轮询实时接收消息（文字 / 图片 / 文件 / 视频 / 语音）
- 发送文字、图片、文件消息
- CDN 上传下载 + AES-ECB 加解密
- 多 handler 订阅 + 异步消息迭代器
- 会话管理（连接/断开/自动重连）

## Installation | 安装

```bash
pip install wx-channel
```

Or from source:

```bash
pip install git+https://github.com/manymore13/wx_channel.git
```

## Quick Start | 快速开始

### Login | 登录

```python
import asyncio
from wx_channel import WxChannel

async def login():
    # Generates a QR code in terminal. Scan with WeChat.
    channel = await WxChannel.from_login(timeout_sec=300)
    print(f"Logged in as: {channel.user_id}")

asyncio.run(login())
```

### Receive messages | 接收消息

```python
import asyncio
from wx_channel import WxChannel, WeixinMessage

async def listen():
    channel = await WxChannel.from_saved("your_bot_id")
    await channel.connect()

    async for msg in channel.messages():
        if msg.is_user and msg.is_finished:
            print(f"[{msg.from_user_id}] {msg.text}")

asyncio.run(listen())
```

### Send messages | 发送消息

```python
await channel.send_text(to_user_id="wx_user_id", text="Hello from bot!")
await channel.send_image(to_user_id="wx_user_id", file_path="./cat.jpg")
await channel.send_file(to_user_id="wx_user_id", file_path="./doc.pdf")
```

### Handler mode | 回调模式

```python
def on_msg(msg: WeixinMessage):
    if msg.is_user and msg.is_finished:
        print(f"[{msg.from_user_id}] {msg.text}")

channel.on_message(on_msg)
await channel.connect()
# Messages arrive in real-time via the callback
```

## API Overview

### WxChannel

| Method | Description |
|--------|-------------|
| `WxChannel.from_login()` | QR code login, returns a new channel |
| `WxChannel.from_saved(user_id)` | Load saved account by user_id |
| `WxChannel.list_accounts()` | List all saved accounts |
| `channel.connect()` | Start long-polling message loop |
| `channel.disconnect()` | Stop loop and close connection |
| `channel.send_text(to, text)` | Send a text message |
| `channel.send_image(to, path)` | Upload and send an image |
| `channel.send_file(to, path)` | Upload and send a file |
| `channel.save_media(item)` | Download and decrypt media from a message |
| `channel.on_message(handler)` | Subscribe to incoming messages |
| `channel.messages()` | Async iterator over incoming messages |

### Message Types

- `TextItem` — text content
- `ImageItem` — image with CDN media
- `FileItem` — file with CDN media
- `VoiceItem` — voice recording
- `VideoItem` — video with CDN media

### Error Types

- `LoginFailed` — QR login failed
- `LoginTimeout` — QR login timed out
- `SessionTimeout` — session expired, re-login needed
- `NetworkError` — HTTP or CDN error
- `ApiError` — iLink API returned an error

## Requirements | 依赖

- Python >= 3.10
- aiohttp >= 3.9.0
- qrcode >= 7.4.0
- Pillow >= 10.0.0
- cryptography >= 41.0.0

## License

MIT © WxChannel Contributors
