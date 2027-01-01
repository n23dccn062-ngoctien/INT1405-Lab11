"""Kịch bản trình diễn Lab 11: RESTful Order API, JWT, HATEOAS, 409 Conflict & OpenAPI 3.0."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from openapi_spec import export_openapi_yaml
from server import OrderAPIServer


def _req(
    method: str,
    url: str,
    body: dict[str, Any] | None = None,
    token: str | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], Any]:
    headers: dict[str, str] = {}
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type", "")
            parsed = json.loads(raw) if "json" in ctype and raw else raw
            return resp.status, dict(resp.headers), parsed
    except urllib.error.HTTPError as err:
        with err:
            raw = err.read().decode("utf-8")
            ctype = err.headers.get("Content-Type", "")
            parsed = json.loads(raw) if "json" in ctype and raw else raw
            return err.code, dict(err.headers), parsed


def pay_together(base, pay_link, token):
    """Hai client đợi nhau trước khi gửi POST tới cùng liên kết thanh toán."""
    ready = Barrier(2)

    def pay():
        ready.wait(timeout=5)
        return _req(pay_link["method"], base + pay_link["href"], token=token)

    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(pay) for _ in range(2)]
        return [call.result() for call in calls]


def main() -> None:
    results_dir = Path("results")
    results_dir.mkdir(exist_ok=True)
    transcript: list[str] = []

    def log(msg: str) -> None:
        transcript.append(msg)
        print(msg, flush=True)

    # Xuất hợp đồng OpenAPI 3.0.3 YAML
    yaml_path = export_openapi_yaml("openapi.yaml")

    srv = OrderAPIServer(host="127.0.0.1", port=0, logger=log)
    srv.start()
    base = srv.base_url
    try:
        log("=" * 76)
        log("LAB 11: RESTFUL ORDER MANAGEMENT, HATEOAS, JWT & OPENAPI 3.0 SIMULATOR")
        log(f"Server listening on {base} | Contract: {yaml_path}")
        log("=" * 76)

        # ---- Kịch bản 1: Xác thực JWT Bearer Token ----
        log("\n--- SCENARIO 1: JWT Authentication Filter (401 & Token Issue) ---")
        st, _, data = _req("GET", f"{base}/api/v1/orders/102")
        log(f"[CLIENT] GET without token -> {st} {data}")

        st, _, data = _req("GET", f"{base}/api/v1/orders/102", token="eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJldmUiLCJleHAiOjk5OTk5OTk5OTl9.sig")
        log(f"[CLIENT] GET with alg=none token -> {st} {data}")

        st, _, auth = _req("POST", f"{base}/api/v1/auth/token", body={"username": "alice", "password": "secret123"})
        token = auth["access_token"]
        log(f"[CLIENT] Issued Bearer JWT (expires_in={auth['expires_in']}s)")

        # ---- Kịch bản 2: REST CRUD & Idempotent PUT ----
        log("\n--- SCENARIO 2: REST CRUD Semantics (200/201/400/404) & Idempotent PUT ---")
        st, _, lst = _req("GET", f"{base}/api/v1/orders", token=token)
        log(f"[CLIENT] List orders -> {st}, count={lst['count']}")

        new_payload = {"customer": "Nguyen An", "items": [{"sku": "SSD-1TB", "qty": 1, "price": 80.0}]}
        st, hdrs, created = _req("POST", f"{base}/api/v1/orders", body=new_payload, token=token)
        oid = created["id"]
        log(f"[CLIENT] Create order -> {st} Location={hdrs.get('Location')} total={created['total']} _links={list(created['_links'].keys())}")

        st, _, bad = _req("POST", f"{base}/api/v1/orders", body={"customer": "Test", "items": []}, token=token)
        log(f"[CLIENT] Empty items -> {st} {bad}")

        st, _, nf = _req("GET", f"{base}/api/v1/orders/999", token=token)
        log(f"[CLIENT] Missing order -> {st} {nf}")

        upd_body = {"customer": "Nguyen An", "items": [{"sku": "SSD-1TB", "qty": 2, "price": 80.0}]}
        st1, _, u1 = _req("PUT", f"{base}/api/v1/orders/{oid}", body=upd_body, token=token)
        st2, _, u2 = _req("PUT", f"{base}/api/v1/orders/{oid}", body=upd_body, token=token)
        log(f"[CLIENT] Idempotent PUT #1 -> {st1} v={u1['version']} total={u1['total']} | PUT #2 -> {st2} v={u2['version']} total={u2['total']}")

        # ---- Kịch bản 3: HATEOAS _links & 409 Conflict (luồng Slide 39) ----
        log("\n--- SCENARIO 3: HATEOAS State Transitions & 409 Conflict ---")
        st, hdrs, o102 = _req("GET", f"{base}/api/v1/orders/102", token=token)
        etag = hdrs.get("ETag", "")
        log(f"[CLIENT] Order 102 ({o102['status']}) _links={list(o102['_links'].keys())} ETag={etag}")

        st_304, _, _ = _req("GET", f"{base}/api/v1/orders/102", token=token, extra_headers={"If-None-Match": etag})
        log(f"[CLIENT] Conditional GET (If-None-Match) -> {st_304} Not Modified")

        st, _, paid = _req("POST", f"{base}/api/v1/orders/102/pay", token=token)
        log(f"[CLIENT] Pay 102 -> {st} status={paid['status']} _links={list(paid['_links'].keys())}")

        st, _, c_del = _req("DELETE", f"{base}/api/v1/orders/102", token=token)
        log(f"[CLIENT] Delete PAID 102 -> {st} {c_del}")

        st, _, c_pay = _req("POST", f"{base}/api/v1/orders/102/pay", token=token)
        log(f"[CLIENT] Double Pay 102 -> {st} {c_pay}")

        st, _, shipped = _req("POST", f"{base}/api/v1/orders/102/ship", token=token)
        log(f"[CLIENT] Ship 102 -> {st} status={shipped['status']} _links={list(shipped['_links'].keys())}")

        st, _, c_can = _req("POST", f"{base}/api/v1/orders/102/cancel", token=token)
        log(f"[CLIENT] Cancel SHIPPED 102 -> {st} {c_can}")

        # ---- Kịch bản 4: Hủy, xóa & OpenAPI 3.0 YAML ----
        log("\n--- SCENARIO 4: Cancel/Delete Lifecycle & OpenAPI 3.0 YAML ---")
        st, _, can = _req("POST", f"{base}/api/v1/orders/{oid}/cancel", token=token)
        log(f"[CLIENT] Cancel {oid} -> {st} status={can['status']} _links={list(can['_links'].keys())}")
        st, _, d_ok = _req("DELETE", f"{base}/api/v1/orders/{oid}", token=token)
        log(f"[CLIENT] Delete CANCELLED {oid} -> {st} {d_ok}")
        st, _, yaml_txt = _req("GET", f"{base}/openapi.yaml")
        log(f"[CLIENT] GET /openapi.yaml -> {st}, bytes={len(yaml_txt.encode('utf-8'))}, header={yaml_txt.splitlines()[0]}")

        # ---- Kịch bản 5: Đối chiếu số liệu bài tập Lecture 11 ----
        log("\n--- SCENARIO 5: Lecture 11 Payload & Caching Analysis ---")
        soap_b, rest_b, grpc_b = 200 + 1200, 200 + 150, 200 + 30
        grpc_red = (soap_b - grpc_b) / soap_b * 100.0
        origin_no_cache_gb = (1_000_000 * 10) / 1_000_000
        origin_cached_gb = origin_no_cache_gb * 0.15
        saved_gb = origin_no_cache_gb - origin_cached_gb
        metrics = {
            "payload_bytes": {"soap_xml": soap_b, "rest_json": rest_b, "grpc_protobuf": grpc_b, "grpc_vs_soap_reduction_pct": round(grpc_red, 2)},
            "caching_gb_per_day": {"no_cache": origin_no_cache_gb, "hit_ratio_85_origin": origin_cached_gb, "saved": saved_gb},
        }
        (results_dir / "analysis_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        log(f"[MATH] Payload: SOAP={soap_b}B | REST={rest_b}B | gRPC={grpc_b}B (gRPC -{grpc_red:.2f}% vs SOAP)")
        log(f"[MATH] Cache 85%: {origin_no_cache_gb:.1f} GB/day -> {origin_cached_gb:.1f} GB/day (saved {saved_gb:.1f} GB/day)")
        log("\n--- SCENARIO 6: Follow links from creation to cancellation ---")
        st, headers, current = _req("POST", base + "/api/v1/orders", new_payload, token)
        assert st == 201 and headers["Location"] == current["_links"]["self"]["href"]
        for relation, expected in (("pay", "PAID"), ("cancel", "CANCELLED")):
            link = current["_links"][relation]
            st, _, current = _req(link["method"], base + link["href"], token=token)
            assert st == 200 and current["status"] == expected
            log(f"[FOLLOW] {relation}: {link['method']} {link['href']} -> {st} {expected}")
        link = current["_links"]["delete"]
        st, _, deleted = _req(link["method"], base + link["href"], token=token)
        missing, _, _ = _req("GET", base + headers["Location"], token=token)
        assert st == 200 and deleted["deleted"] and missing == 404
        log(f"[FOLLOW] delete -> {st}; read original Location -> {missing}")

        log("\n--- SCENARIO 7: Two clients pay the same order ---")
        st, headers, pending = _req("POST", base + "/api/v1/orders", new_payload, token)
        assert st == 201
        attempts = pay_together(base, pending["_links"]["pay"], token)
        codes = sorted(code for code, _, _ in attempts)
        st, _, final = _req("GET", base + headers["Location"], token=token)
        assert codes == [200, 409] and st == 200
        assert final["status"] == "PAID" and final["version"] == pending["version"] + 1
        log(f"[CHECK] HTTP responses={codes} | status={final['status']} | version={pending['version']} -> {final['version']}")
    finally:
        srv.stop()

    trace_path = results_dir / "demo_trace.txt"
    trace_path.write_text("\n".join(transcript) + "\n", encoding="utf-8")
    print(f"[SAVED] Console trace written to {trace_path}", flush=True)


if __name__ == "__main__":
    main()
