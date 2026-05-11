# wx-channel

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](./LICENSE)
[![PyPI](https://img.shields.io/pypi/v/wx-channel)](https://pypi.org/project/wx-channel/)

[English Docs](./README.md)

**wx-channel** 是一个 Python 异步微信 iLink 消息通道 SDK。
通过二维码登录，收发文字/图片/文件/视频/语音消息，几行代码即可构建微信机器人。

---

## 功能

- 二维码扫码登录，账号信息本地持久化
- 长轮询实时接收消息（文字 / 图片 / 文件 / 视频 / 语音）
- 发送文字、图片、文件消息
- CDN 上传下载 + AES-ECB 加解密
- 多 handler 订阅 + 异步消息迭代器
- 会话管理（连接/断开/自动重连）

## 安装

```bash
pip install wx-channel
```

或从源码安装：

```bash
pip install git+https://github.com/manymore13/wx_channel.git
```

## 快速开始

### 登录

```python
import asyncio
from wx_channel import WxChannel

async def login():
    # 终端生成二维码，用微信扫码登录
    channel = await WxChannel.from_login(timeout_sec=300)
    print(f"登录成功: {channel.bot_id}")
    print(f"微信用户: {channel.wx_user_id}")

asyncio.run(login())
```

### 接收消息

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

### 发送消息

```python
await channel.send_text(to_user_id="wx_user_id", text="你好！")
await channel.send_image(to_user_id="wx_user_id", file_path="./cat.jpg")
await channel.send_file(to_user_id="wx_user_id", file_path="./doc.pdf")
```

### 回调模式

```python
def on_msg(msg: WeixinMessage):
    if msg.is_user and msg.is_finished:
        print(f"[{msg.from_user_id}] {msg.text}")

channel.on_message(on_msg)
await channel.connect()
# 消息通过回调函数实时接收
```

## API 概览

### WxChannel

| 方法 | 说明 |
|--------|-------------|
| `WxChannel.from_login()` | 扫码登录，返回新 channel |
| `WxChannel.from_saved(bot_id)` | 通过 bot_id 加载已保存的账号 |
| `WxChannel.list_accounts()` | 列出所有已保存的账号 |
| `channel.connect()` | 启动长轮询消息循环 |
| `channel.disconnect()` | 停止循环并关闭连接 |
| `channel.send_text(to, text)` | 发送文字消息 |
| `channel.send_image(to, path)` | 上传并发送图片 |
| `channel.send_file(to, path)` | 上传并发送文件 |
| `channel.save_media(item)` | 从消息中下载并解密媒体文件 |
| `channel.on_message(handler)` | 注册消息回调 |
| `channel.messages()` | 异步消息迭代器 |

### 消息类型

- `TextItem` — 文字内容
- `ImageItem` — 图片（含 CDN 媒体）
- `FileItem` — 文件（含 CDN 媒体）
- `VoiceItem` — 语音
- `VideoItem` — 视频（含 CDN 媒体）

### 异常类型

- `LoginFailed` — 二维码登录失败
- `LoginTimeout` — 二维码登录超时
- `SessionTimeout` — 会话过期，需重新登录
- `NetworkError` — HTTP 或 CDN 错误
- `ApiError` — iLink API 返回错误

## 依赖

- Python >= 3.10
- aiohttp >= 3.9.0
- qrcode >= 7.4.0
- Pillow >= 10.0.0
- cryptography >= 41.0.0

## 开源协议

MIT © manymore13
