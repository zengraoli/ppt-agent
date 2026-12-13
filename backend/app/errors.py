class UserFacingError(Exception):
    """An error whose message can be shown to the user as-is."""

    def __init__(self, message: str, code: str = "error", retryable: bool = True):
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


def describe_exception(e: Exception) -> UserFacingError:
    """Map SDK / network exceptions to readable Chinese messages (402 / 429 get their own wording)."""
    if isinstance(e, UserFacingError):
        return e
    import httpx
    import openai
    status = getattr(e, "status_code", None) or getattr(getattr(e, "response", None), "status_code", None)
    if status == 401:
        return UserFacingError("模型服务的密钥无效或已过期，请检查 .env 里的配置。", "auth", retryable=False)
    if status == 402:
        return UserFacingError("模型服务余额不足，请充值后重试。", "balance", retryable=False)
    if status == 429:
        return UserFacingError("请求太频繁或额度已用完（429），请稍等片刻再试。", "rate_limit")
    if isinstance(e, (openai.APITimeoutError, httpx.TimeoutException)):
        return UserFacingError("模型服务响应超时，请重试。", "timeout")
    if isinstance(e, (openai.APIConnectionError, httpx.TransportError)):
        return UserFacingError("连不上模型服务（网络或代理问题），请检查网络后重试。", "network")
    if status and status >= 500:
        return UserFacingError(f"模型服务暂时出错（{status}），请重试。", "server")
    return UserFacingError(f"出错了：{type(e).__name__}: {str(e)[:200]}", "unknown")
