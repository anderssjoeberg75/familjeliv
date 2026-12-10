"""Request body size limit that also holds for bodies without Content-Length (chunked)."""
import json

TOO_LARGE = "För stor förfrågan"


class _TooLarge(Exception):
    pass


async def _send_413(send):
    body = json.dumps({"detail": TOO_LARGE}, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class BodyLimit:
    """ASGI middleware: answers 413 as soon as a request body grows past max_bytes."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > self.max_bytes:
            return await _send_413(send)
        seen = 0
        started = too_large = False

        async def limited_receive():
            nonlocal seen, too_large
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_bytes:
                    too_large = True
                    raise _TooLarge()
            return message

        async def tracking_send(message):
            # The framework may turn _TooLarge into its own error response (FastAPI answers 400
            # "error parsing the body"); replace that with 413.
            nonlocal started
            if too_large:
                if not started:
                    started = True
                    await _send_413(send)
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started:
                await _send_413(send)
