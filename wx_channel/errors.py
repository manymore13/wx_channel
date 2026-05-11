class WxChannelError(Exception):
    pass


class LoginFailed(WxChannelError):
    pass


class LoginTimeout(WxChannelError):
    pass


class SessionTimeout(WxChannelError):
    pass


class NetworkError(WxChannelError):
    pass


class ApiError(WxChannelError):
    def __init__(self, code: int, message: str = ""):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")
