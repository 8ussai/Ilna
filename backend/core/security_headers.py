from starlette.types import ASGIApp, Message, Receive, Scope, Send

# sent with every API answer. The API only answers JSON and files the site fetches with the login, so nothing
# it sends needs to run scripts, load other files or sit in a frame
_HEADERS = [
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
]
# the docs pages load Swagger and ReDoc from a CDN, so they keep no policy of their own (they're off in production)
_DOCS_PATHS = ("/docs", "/redoc")


# adds _HEADERS to every response; plain ASGI rather than BaseHTTPMiddleware, so file downloads still stream
class SecurityHeadersMiddleware:
    # wraps the app
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    # passes the request on and adds the headers to the response's start
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_docs = scope["path"].startswith(_DOCS_PATHS)

        # adds the headers the response doesn't set itself
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                for name, value in _HEADERS:
                    if name in present or (is_docs and name == b"content-security-policy"):
                        continue
                    headers.append((name, value))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)
