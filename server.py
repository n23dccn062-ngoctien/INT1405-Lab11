"""RESTful Order Management HTTP Server (Richardson Level 3, JWT HS256, HATEOAS, OpenAPI 3.0).

Chạy độc lập:
    python server.py --host 127.0.0.1 --port 8080
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from jwt_auth import JWTError, create_jwt, verify_jwt
from openapi_spec import build_openapi_spec, to_yaml
from order_service import OrderError, OrderRepository

_ORDER_ITEM_RE = re.compile(r"^/api/v1/orders/(\d+)$")
_ORDER_ACTION_RE = re.compile(r"^/api/v1/orders/(\d+)/(pay|cancel|ship)$")

DEMO_USERS = {
    "alice": {"password_sha256": hashlib.sha256(b"secret123").hexdigest(), "role": "customer"},
    "admin": {"password_sha256": hashlib.sha256(b"admin123").hexdigest(), "role": "admin"},
}


class OrderAPIServer:
    """Bọc ThreadingHTTPServer giữ trạng thái kho đơn hàng, khóa JWT và OpenAPI."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        jwt_secret: bytes | None = None,
        token_ttl: int = 3600,
        seed: bool = True,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.jwt_secret = secrets.token_bytes(32) if jwt_secret is None else jwt_secret
        self.token_ttl = token_ttl
        self.repo = OrderRepository(seed=seed)
        self.openapi_dict = build_openapi_spec()
        self.openapi_yaml = to_yaml(self.openapi_dict) + "\n"
        self.logger = logger
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def bound_port(self) -> int:
        if self._httpd is None:
            return self.port
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.bound_port}"

    def _log(self, msg: str) -> None:
        if self.logger is not None:
            self.logger(msg)

    def _make_handler(self):
        app = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _drain_body(self) -> None:
                """Đọc bỏ body chưa đọc trên lỗi 4xx (chỉ một lần) để tránh WinError 10053."""
                if getattr(self, "_body_read", False):
                    return
                self._body_read = True
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length > 0:
                    self.rfile.read(min(length, 65536))

            def _read_json(self) -> Any:
                self._body_read = True
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0:
                    return None
                if length > 1024 * 1024:
                    self.rfile.read(min(length, 65536))
                    raise OrderError(400, "PAYLOAD_TOO_LARGE", "Request body exceeds 1 MB")
                raw = self.rfile.read(length)
                try:
                    return json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise OrderError(400, "INVALID_JSON", "Invalid JSON body") from exc

            def _send_bytes(
                self,
                status: int,
                body: bytes,
                content_type: str,
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _send_json(
                self,
                status: int,
                data: dict[str, Any],
                extra_headers: dict[str, str] | None = None,
            ) -> None:
                raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self._send_bytes(status, raw, "application/json; charset=utf-8", extra_headers)

            def _require_jwt(self) -> dict[str, Any]:
                auth_header = self.headers.get("Authorization", "")
                if not auth_header.startswith("Bearer "):
                    raise OrderError(401, "MISSING_BEARER_TOKEN", "Authorization: Bearer <JWT> required")
                token = auth_header[7:].strip()
                try:
                    return verify_jwt(token, app.jwt_secret)
                except JWTError as exc:
                    raise OrderError(401, str(exc), f"JWT validation failed: {exc}") from exc

            def _dispatch(self, method: str) -> None:
                self._body_read = False
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                try:
                    # ---- Endpoint công khai ----
                    if method == "GET" and path == "/health":
                        self._send_json(200, {"status": "UP", "service": "INT1405-Lab11-OrderAPI"})
                        return

                    if method == "GET" and path == "/openapi.yaml":
                        self._send_bytes(200, app.openapi_yaml.encode("utf-8"), "application/yaml; charset=utf-8")
                        app._log(f"[HTTP GET {path}] -> 200 OK | OpenAPI 3.0.3 YAML served.")
                        return

                    if method == "GET" and path == "/openapi.json":
                        self._send_json(200, app.openapi_dict)
                        return

                    if method == "POST" and path == "/api/v1/auth/token":
                        body = self._read_json()
                        if not isinstance(body, dict):
                            raise OrderError(400, "INVALID_BODY", "Expected JSON {username, password}")
                        user = str(body.get("username", ""))
                        pwd = str(body.get("password", ""))
                        rec = DEMO_USERS.get(user)
                        pwd_hash = hashlib.sha256(pwd.encode("utf-8")).hexdigest()
                        if rec is None or not hmac.compare_digest(rec["password_sha256"], pwd_hash):
                            raise OrderError(401, "INVALID_CREDENTIALS", "Invalid username or password")
                        tok = create_jwt(user, rec["role"], app.jwt_secret, ttl_seconds=app.token_ttl)
                        app._log(f"[HTTP POST {path}] -> 200 OK | Issued HS256 JWT for '{user}'.")
                        self._send_json(
                            200,
                            {
                                "access_token": tok,
                                "token_type": "Bearer",
                                "expires_in": app.token_ttl,
                            },
                        )
                        return

                    # ---- Các endpoint /api/v1/orders* bắt buộc JWT ----
                    if path == "/api/v1/orders" or path.startswith("/api/v1/orders/"):
                        claims = self._require_jwt()

                        if path == "/api/v1/orders" and method == "GET":
                            status_f = query.get("status", [None])[0]
                            orders = app.repo.list_orders(status_filter=status_f)
                            app._log(
                                f"[HTTP GET {path}] -> 200 OK | JWT Validated ({claims['sub']}) | "
                                f"{len(orders)} orders returned."
                            )
                            self._send_json(
                                200,
                                {
                                    "count": len(orders),
                                    "orders": orders,
                                    "_links": {
                                        "self": {"href": "/api/v1/orders", "method": "GET"},
                                        "create": {"href": "/api/v1/orders", "method": "POST"},
                                    },
                                },
                            )
                            return

                        if path == "/api/v1/orders" and method == "POST":
                            body = self._read_json()
                            order = app.repo.create_order(body, created_by=str(claims["sub"]))
                            loc = f"/api/v1/orders/{order['id']}"
                            app._log(
                                f"[HTTP POST {path}] -> 201 Created | id={order['id']} total={order['total']}."
                            )
                            self._send_json(201, order, extra_headers={"Location": loc})
                            return

                        m_item = _ORDER_ITEM_RE.match(path)
                        if m_item:
                            oid = int(m_item.group(1))
                            if method == "GET":
                                order = app.repo.get_order(oid)
                                etag = '"' + hashlib.sha256(
                                    f"{oid}:{order['version']}:{order['status']}".encode("utf-8")
                                ).hexdigest()[:16] + '"'
                                if self.headers.get("If-None-Match") == etag:
                                    app._log(f"[HTTP GET {path}] -> 304 Not Modified | ETag matched.")
                                    self._send_bytes(
                                        304,
                                        b"",
                                        "application/json",
                                        extra_headers={"ETag": etag, "Cache-Control": "max-age=30"},
                                    )
                                    return
                                app._log(
                                    f"[HTTP GET {path}] -> 200 OK | Payload + HATEOAS _links returned."
                                )
                                self._send_json(
                                    200,
                                    order,
                                    extra_headers={"ETag": etag, "Cache-Control": "max-age=30"},
                                )
                                return

                            if method == "PUT":
                                body = self._read_json()
                                order = app.repo.update_order(oid, body)
                                app._log(
                                    f"[HTTP PUT {path}] -> 200 OK | Idempotent update v{order['version']}."
                                )
                                self._send_json(200, order)
                                return

                            if method == "DELETE":
                                res = app.repo.delete_order(oid)
                                app._log(f"[HTTP DELETE {path}] -> 200 OK | Order {oid} deleted.")
                                self._send_json(200, res)
                                return

                        m_act = _ORDER_ACTION_RE.match(path)
                        if m_act and method == "POST":
                            oid = int(m_act.group(1))
                            action = m_act.group(2)
                            self._drain_body()
                            order = app.repo.transition(oid, action)
                            app._log(
                                f"[HTTP POST {path}] -> 200 OK | JWT Validated | "
                                f"State Updated to {order['status']}."
                            )
                            self._send_json(200, order)
                            return

                        self._drain_body()
                        raise OrderError(404, "ENDPOINT_NOT_FOUND", f"No handler for {method} {path}")

                    self._drain_body()
                    raise OrderError(404, "ENDPOINT_NOT_FOUND", f"No handler for {method} {path}")

                except OrderError as exc:
                    if exc.status in (401, 404, 409):
                        self._drain_body()
                    label = {
                        400: "400 Bad Request",
                        401: "401 Unauthorized",
                        404: "404 Not Found",
                        409: "409 Conflict",
                    }.get(exc.status, str(exc.status))
                    app._log(f"[HTTP {method} {path}] -> {label} | {exc.message}")
                    hdrs = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
                    self._send_json(
                        exc.status,
                        {"error": exc.code, "message": exc.message},
                        extra_headers=hdrs,
                    )

            def do_GET(self) -> None:  # noqa: N802
                self._dispatch("GET")

            def do_POST(self) -> None:  # noqa: N802
                self._dispatch("POST")

            def do_PUT(self) -> None:  # noqa: N802
                self._dispatch("PUT")

            def do_DELETE(self) -> None:  # noqa: N802
                self._dispatch("DELETE")

        return _Handler

    def start(self) -> None:
        self._httpd = ThreadingHTTPServer((self.host, self.port), self._make_handler())
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


def main() -> None:
    parser = argparse.ArgumentParser(description="INT1405 Lab 11 RESTful Order API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    srv = OrderAPIServer(host=args.host, port=args.port, logger=lambda m: print(m, flush=True))
    srv.start()
    print(f"[SERVER] Listening at {srv.base_url} (OpenAPI: {srv.base_url}/openapi.yaml)", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        srv.stop()


if __name__ == "__main__":
    main()
