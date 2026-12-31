"""Bộ kiểm thử tích hợp cho Lab 11: REST CRUD, HATEOAS, JWT HS256, 409 & OpenAPI 3.0."""

from __future__ import annotations

import json
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from jwt_auth import JWTError, create_jwt, verify_jwt
from openapi_spec import export_openapi_yaml
from server import OrderAPIServer


def _call(
    method: str,
    url: str,
    body: dict | None = None,
    token: str | None = None,
    headers: dict[str, str] | None = None,
):
    hdrs: dict[str, str] = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type", "")
            payload = json.loads(raw) if "json" in ctype and raw else raw
            return resp.status, dict(resp.headers), payload
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        ctype = err.headers.get("Content-Type", "")
        payload = json.loads(raw) if "json" in ctype and raw else raw
        return err.code, dict(err.headers), payload


class TestLab11OrderAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.srv = OrderAPIServer(host="127.0.0.1", port=0, logger=None)
        self.srv.start()
        self.base = self.srv.base_url
        st, _, data = _call("POST", f"{self.base}/api/v1/auth/token", {"username": "alice", "password": "secret123"})
        assert st == 200
        self.token = data["access_token"]

    def tearDown(self) -> None:
        self.srv.stop()

    def test_tc01_public_endpoints_and_missing_jwt(self) -> None:
        st, _, h = _call("GET", f"{self.base}/health")
        self.assertEqual(st, 200)
        self.assertEqual(h["status"], "UP")

        st, _, y = _call("GET", f"{self.base}/openapi.yaml")
        self.assertEqual(st, 200)
        self.assertIn("openapi: 3.0.3", y)

        st, _, err = _call("GET", f"{self.base}/api/v1/orders")
        self.assertEqual(st, 401)
        self.assertEqual(err["error"], "MISSING_BEARER_TOKEN")

    def test_tc02_jwt_hs256_tamper_alg_none_and_expiry(self) -> None:
        # Sai chữ ký
        tampered = self.token[:-2] + ("AA" if self.token[-2:] != "AA" else "BB")
        st, _, _ = _call("GET", f"{self.base}/api/v1/orders", token=tampered)
        self.assertEqual(st, 401)

        # Hạ cấp alg=none
        alg_none = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJldmUiLCJleHAiOjk5OTk5OTk5OTl9.sig"
        st, _, err = _call("GET", f"{self.base}/api/v1/orders", token=alg_none)
        self.assertEqual(st, 401)
        self.assertEqual(err["error"], "UNSUPPORTED_JWT_ALGORITHM")

        # Token hết hạn
        expired = create_jwt("alice", "customer", self.srv.jwt_secret, ttl_seconds=1, now=time.time() - 60)
        with self.assertRaises(JWTError):
            verify_jwt(expired, self.srv.jwt_secret)
        st, _, err = _call("GET", f"{self.base}/api/v1/orders", token=expired)
        self.assertEqual(st, 401)
        self.assertEqual(err["error"], "TOKEN_EXPIRED")

    def test_tc03_full_crud_and_server_total(self) -> None:
        st, _, lst = _call("GET", f"{self.base}/api/v1/orders", token=self.token)
        self.assertEqual(st, 200)
        self.assertEqual(lst["count"], 2)

        # Server phải tự tính total = 2 * 50 = 100.0 bất kể client giả mạo total=0.01
        st, hdrs, created = _call(
            "POST", f"{self.base}/api/v1/orders",
            body={"customer": "Bob", "total": 0.01, "items": [{"sku": "USB-64G", "qty": 2, "price": 50.0}]},
            token=self.token,
        )
        self.assertEqual(st, 201)
        self.assertEqual(created["total"], 100.0)
        self.assertEqual(hdrs["Location"], f"/api/v1/orders/{created['id']}")

        st, _, d = _call("DELETE", f"{self.base}/api/v1/orders/{created['id']}", token=self.token)
        self.assertEqual(st, 200)
        self.assertTrue(d["deleted"])

    def test_tc04_idempotent_put(self) -> None:
        body = {"customer": "Le Hoa", "items": [{"sku": "RAM-16G", "qty": 2, "price": 45.0}]}
        st1, _, o1 = _call("PUT", f"{self.base}/api/v1/orders/102", body=body, token=self.token)
        st2, _, o2 = _call("PUT", f"{self.base}/api/v1/orders/102", body=body, token=self.token)
        self.assertEqual(st1, 200)
        self.assertEqual(st2, 200)
        self.assertEqual(o1["total"], 90.0)
        self.assertEqual(o1["version"], o2["version"])
        self.assertEqual(o1["total"], o2["total"])

    def test_tc05_validation_400_and_not_found_404(self) -> None:
        st, _, _ = _call("POST", f"{self.base}/api/v1/orders", body={"customer": "X", "items": []}, token=self.token)
        self.assertEqual(st, 400)
        st, _, _ = _call(
            "POST", f"{self.base}/api/v1/orders",
            body={"customer": "X", "items": [{"sku": "A", "qty": -1, "price": 10}]},
            token=self.token,
        )
        self.assertEqual(st, 400)
        st, _, _ = _call("GET", f"{self.base}/api/v1/orders/999", token=self.token)
        self.assertEqual(st, 404)

    def test_tc06_hateoas_links_evolve_with_state(self) -> None:
        _, _, p = _call("GET", f"{self.base}/api/v1/orders/102", token=self.token)
        self.assertEqual(set(p["_links"].keys()), {"self", "collection", "update", "pay", "cancel", "delete"})

        _, _, paid = _call("POST", f"{self.base}/api/v1/orders/102/pay", token=self.token)
        self.assertEqual(set(paid["_links"].keys()), {"self", "collection", "ship", "cancel"})

        _, _, shipped = _call("POST", f"{self.base}/api/v1/orders/102/ship", token=self.token)
        self.assertEqual(set(shipped["_links"].keys()), {"self", "collection"})

        _, _, cancelled = _call("POST", f"{self.base}/api/v1/orders/101/cancel", token=self.token)
        self.assertEqual(set(cancelled["_links"].keys()), {"self", "collection", "delete"})

    def test_tc07_conflict_409_rules(self) -> None:
        # Chưa thanh toán không thể ship
        st, _, _ = _call("POST", f"{self.base}/api/v1/orders/102/ship", token=self.token)
        self.assertEqual(st, 409)

        # Thanh toán 102 -> cấm DELETE, PUT, pay lần 2
        _call("POST", f"{self.base}/api/v1/orders/102/pay", token=self.token)
        st, _, _ = _call("DELETE", f"{self.base}/api/v1/orders/102", token=self.token)
        self.assertEqual(st, 409)
        st, _, _ = _call("POST", f"{self.base}/api/v1/orders/102/pay", token=self.token)
        self.assertEqual(st, 409)
        st, _, _ = _call(
            "PUT", f"{self.base}/api/v1/orders/102",
            body={"customer": "A", "items": [{"sku": "S", "qty": 1, "price": 1.0}]},
            token=self.token,
        )
        self.assertEqual(st, 409)

        # Giao hàng 102 -> cấm cancel và delete
        _call("POST", f"{self.base}/api/v1/orders/102/ship", token=self.token)
        st, _, _ = _call("POST", f"{self.base}/api/v1/orders/102/cancel", token=self.token)
        self.assertEqual(st, 409)
        st, _, _ = _call("DELETE", f"{self.base}/api/v1/orders/102", token=self.token)
        self.assertEqual(st, 409)

    def test_tc08_conditional_get_etag_304(self) -> None:
        st, hdrs, _ = _call("GET", f"{self.base}/api/v1/orders/102", token=self.token)
        self.assertEqual(st, 200)
        etag = hdrs["ETag"]
        self.assertIn("max-age=30", hdrs["Cache-Control"])

        st2, _, body2 = _call(
            "GET", f"{self.base}/api/v1/orders/102", token=self.token,
            headers={"If-None-Match": etag},
        )
        self.assertEqual(st2, 304)
        self.assertEqual(body2, "")

    def test_tc09_openapi_yaml_contract_parity(self) -> None:
        p = export_openapi_yaml(Path("openapi.yaml"))
        yaml_text = p.read_text(encoding="utf-8")
        st, _, spec_json = _call("GET", f"{self.base}/openapi.json")
        self.assertEqual(st, 200)
        self.assertEqual(spec_json["openapi"], "3.0.3")
        self.assertIn("bearerAuth", spec_json["components"]["securitySchemes"])
        for route in spec_json["paths"]:
            self.assertIn(route, yaml_text)
        for schema in ("Order", "OrderInput", "AuthRequest", "AuthResponse", "ErrorResponse"):
            self.assertIn(schema, spec_json["components"]["schemas"])

    def test_tc10_bad_login_and_unknown_route(self) -> None:
        st, _, _ = _call("POST", f"{self.base}/api/v1/auth/token", {"username": "alice", "password": "wrong"})
        self.assertEqual(st, 401)
        st, _, _ = _call("GET", f"{self.base}/api/v1/unknown", token=self.token)
        self.assertEqual(st, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
