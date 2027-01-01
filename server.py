"""API đơn hàng Flask. Chạy bằng python server.py --port 8080."""

from __future__ import annotations

import argparse
import hmac
import secrets
import threading
from typing import Callable

from flask import Flask, Response, g, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.serving import WSGIRequestHandler, make_server

from jwt_auth import JWTError, create_jwt, verify_jwt
from openapi_spec import build_openapi_spec, to_yaml
from order_service import OrderError, OrderRepository


# Tài khoản mẫu của bài thực hành trên localhost.
DEMO_USERS = {"alice": ("secret123", "customer"), "admin": ("admin123", "admin")}


class _RequestHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        # Trace HTTP được ghi một lần ở after_request.
        pass


class OrderAPIServer:
    def __init__(self, host="127.0.0.1", port=0, jwt_secret=None, token_ttl=3600,
                 seed=True, logger: Callable[[str], None] | None = None):
        self.host = host
        self.port = port
        self.jwt_secret = secrets.token_bytes(32) if jwt_secret is None else jwt_secret
        self.token_ttl = token_ttl
        self.repo = OrderRepository(seed=seed)
        self.openapi_dict = build_openapi_spec()
        self.openapi_yaml = to_yaml(self.openapi_dict) + "\n"
        self.logger = logger
        self.app = self._make_app()
        self._httpd = None
        self._thread = None

    @property
    def bound_port(self):
        return self._httpd.server_port if self._httpd else self.port

    @property
    def base_url(self):
        return f"http://{self.host}:{self.bound_port}"

    def _make_app(self):
        app = Flask(__name__)
        app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
        app.json.ensure_ascii = False
        app.json.sort_keys = False

        @app.before_request
        def require_jwt():
            if request.path != "/api/v1/orders" and not request.path.startswith("/api/v1/orders/"):
                return
            scheme, _, token = request.headers.get("Authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not token.strip():
                raise OrderError(401, "MISSING_BEARER_TOKEN", "Authorization: Bearer <JWT> required")
            try:
                g.claims = verify_jwt(token.strip(), self.jwt_secret)
            except JWTError as exc:
                raise OrderError(401, str(exc), f"JWT validation failed: {exc}") from exc

        @app.errorhandler(OrderError)
        def order_error(exc):
            response = jsonify(error=exc.code, message=exc.message)
            response.status_code = exc.status
            if exc.status == 401:
                response.headers["WWW-Authenticate"] = "Bearer"
            return response

        @app.errorhandler(HTTPException)
        def http_error(exc):
            response = exc.get_response()  # Giữ Allow khi trả 405.
            response.set_data(app.json.dumps({"error": exc.name.upper().replace(" ", "_"), "message": exc.description}))
            response.content_type = "application/json"
            return response

        @app.after_request
        def log_response(response):
            if self.logger:
                self.logger(f"[HTTP {request.method} {request.path}] -> {response.status}")
            return response

        @app.get("/health")
        def health():
            return {"status": "UP", "service": "INT1405-Lab11-OrderAPI"}

        @app.get("/openapi.yaml")
        def contract_yaml():
            return Response(self.openapi_yaml, mimetype="application/yaml")

        @app.get("/openapi.json")
        def contract_json():
            return self.openapi_dict

        @app.post("/api/v1/auth/token")
        def login():
            body = request.get_json()
            if not isinstance(body, dict):
                raise OrderError(400, "INVALID_BODY", "Expected JSON object")
            user, pwd = body.get("username"), body.get("password")
            if not isinstance(user, str) or not isinstance(pwd, str):
                raise OrderError(400, "INVALID_BODY", "Expected username and password strings")
            record = DEMO_USERS.get(user)
            if not record or not hmac.compare_digest(pwd.encode(), record[0].encode()):
                raise OrderError(401, "INVALID_CREDENTIALS", "Invalid username or password")
            token = create_jwt(user, record[1], self.jwt_secret, ttl_seconds=self.token_ttl)
            return {"access_token": token, "token_type": "Bearer", "expires_in": self.token_ttl}

        @app.get("/api/v1/orders")
        def collection():
            status = request.args.get("status")
            if status is not None and status not in ("PENDING", "PAID", "SHIPPED", "CANCELLED"):
                raise OrderError(400, "INVALID_STATUS", "Unknown order status")
            rows = self.repo.list_orders(status_filter=status)
            link = request.path + (f"?status={status}" if status else "")
            return {"count": len(rows), "orders": rows, "_links": {
                "self": {"href": link, "method": "GET"}, "create": {"href": request.path, "method": "POST"}
            }}

        @app.post("/api/v1/orders")
        def create():
            order = self.repo.create_order(request.get_json(), created_by=g.claims["sub"])
            return order, 201, {"Location": order["_links"]["self"]["href"]}

        @app.get("/api/v1/orders/<int:oid>")
        def detail(oid):
            order = self.repo.get_order(oid)
            response = jsonify(order)
            response.add_etag()
            response.cache_control.private = True
            response.cache_control.max_age = 30
            return response.make_conditional(request)

        @app.put("/api/v1/orders/<int:oid>")
        def replace(oid):
            return self.repo.update_order(oid, request.get_json())

        @app.delete("/api/v1/orders/<int:oid>")
        def delete(oid):
            return self.repo.delete_order(oid)

        @app.post("/api/v1/orders/<int:oid>/<any(pay,cancel,ship):action>")
        def transition(oid, action):
            return self.repo.transition(oid, action)

        return app

    def start(self):
        self._httpd = make_server(self.host, self.port, self.app, threaded=True, request_handler=_RequestHandler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._thread.join()
            self._httpd = self._thread = None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="INT1405 Lab 11 RESTful Order API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    server = OrderAPIServer(args.host, args.port, logger=print)
    server.start()
    print(f"[SERVER] Listening at {server.base_url}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
