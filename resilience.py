"""Supervise transient transport failures without retrying credentials or individual sends."""
import asyncio
import httpx
import bridge

def is_transient(error):
    if isinstance(error,bridge.DiscordError):
        return error.status==429 or 500<=error.status<600
    if isinstance(error,(bridge.TransientBridgeError,httpx.TransportError,ConnectionError,TimeoutError)):
        return True
    return type(error).__name__ in {"ServerError","RpcCallFailError","TimedOutError"}

async def supervise(run,stopping,notify,sleep=asyncio.sleep):
    delay=3
    while not stopping():
        try:
            await run()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not is_transient(exc):raise
        if stopping():return
        notify(delay)
        await sleep(delay)
        delay=min(delay*2,60)
