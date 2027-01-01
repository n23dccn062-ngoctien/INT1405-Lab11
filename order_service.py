"""Nghiệp vụ quản lý đơn hàng theo Richardson Level 3 (REST + HATEOAS _links)."""

from __future__ import annotations

import copy
import math
from decimal import Decimal
import threading
import time
from typing import Any


class OrderError(RuntimeError):
    """Lỗi nghiệp vụ kèm mã trạng thái HTTP tương ứng (400 / 404 / 409)."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _utc_iso(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if ts is None else ts))


def _validate_items(items: Any) -> tuple[list[dict[str, Any]], float]:
    if not isinstance(items, list) or len(items) == 0:
        raise OrderError(400, "INVALID_ITEMS", "items phải là mảng không rỗng")
    cleaned: list[dict[str, Any]] = []
    total_cents = 0
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise OrderError(400, "INVALID_ITEM", f"items[{idx}] phải là object")
        sku = item.get("sku")
        if not isinstance(sku, str) or not sku.strip():
            raise OrderError(400, "INVALID_SKU", f"items[{idx}].sku không được rỗng")
        qty, price = item.get("qty"), item.get("price")
        if type(qty) is not int or qty <= 0:
            raise OrderError(400, "INVALID_QUANTITY", f"items[{idx}].qty phải là số nguyên dương")
        if type(price) not in (int, float) or price < 0 or (isinstance(price, float) and not math.isfinite(price)):
            raise OrderError(400, "INVALID_PRICE", f"items[{idx}].price phải là số hữu hạn không âm")
        numerator, denominator = Decimal(str(price)).as_integer_ratio()
        cents, remainder = divmod(numerator * 100, denominator)
        if remainder:
            raise OrderError(400, "INVALID_PRICE", f"items[{idx}].price có quá hai chữ số thập phân")
        cleaned.append({"sku": sku.strip(), "qty": qty, "price": price})
        total_cents += qty * cents
    try:
        total = total_cents / 100
    except OverflowError as exc:
        raise OrderError(400, "INVALID_TOTAL", "Tổng tiền vượt phạm vi biểu diễn") from exc
    return cleaned, total


def build_hateoas_links(order_id: int, status: str) -> dict[str, dict[str, str]]:
    """Sinh động tập liên kết _links dựa trên trạng thái hiện tại của đơn hàng."""
    base = f"/api/v1/orders/{order_id}"
    links: dict[str, dict[str, str]] = {
        "self": {"href": base, "method": "GET"},
        "collection": {"href": "/api/v1/orders", "method": "GET"},
    }
    if status == "PENDING":
        links["update"] = {"href": base, "method": "PUT"}
        links["pay"] = {"href": f"{base}/pay", "method": "POST"}
        links["cancel"] = {"href": f"{base}/cancel", "method": "POST"}
        links["delete"] = {"href": base, "method": "DELETE"}
    elif status == "PAID":
        links["ship"] = {"href": f"{base}/ship", "method": "POST"}
        links["cancel"] = {"href": f"{base}/cancel", "method": "POST"}
    elif status == "CANCELLED":
        links["delete"] = {"href": base, "method": "DELETE"}
    # Trạng thái SHIPPED là trạng thái kết thúc, chỉ giữ self và collection
    return links


class OrderRepository:
    """Kho lưu trữ đơn hàng trong bộ nhớ có khóa luồng và kiểm tra máy trạng thái."""

    def __init__(self, seed: bool = True) -> None:
        self._lock = threading.Lock()
        self._orders: dict[int, dict[str, Any]] = {}
        self._next_id = 101
        if seed:
            self._seed_defaults()

    def _seed_defaults(self) -> None:
        self.create_order(
            {"customer": "Tran Minh", "items": [{"sku": "BOOK-DS-01", "qty": 1, "price": 120.0}]},
            created_by="seed",
        )
        self.create_order(
            {"customer": "Le Hoa", "items": [{"sku": "LAB-KIT-02", "qty": 2, "price": 125.0}]},
            created_by="seed",
        )

    def _serialize(self, order: dict[str, Any]) -> dict[str, Any]:
        out = copy.deepcopy(order)
        out["_links"] = build_hateoas_links(out["id"], out["status"])
        return out

    def list_orders(self, status_filter: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                self._serialize(o)
                for o in sorted(self._orders.values(), key=lambda x: x["id"])
                if not status_filter or o["status"] == status_filter.upper()
            ]
        return rows

    def get_order(self, order_id: int) -> dict[str, Any]:
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                raise OrderError(404, "ORDER_NOT_FOUND", f"Không tìm thấy đơn hàng {order_id}")
            return self._serialize(order)

    def create_order(self, body: Any, created_by: str) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise OrderError(400, "INVALID_BODY", "Payload phải là JSON object")
        customer = body.get("customer")
        if not isinstance(customer, str) or not customer.strip():
            raise OrderError(400, "INVALID_CUSTOMER", "customer không được rỗng")
        customer = customer.strip()
        items, total = _validate_items(body.get("items"))
        now = _utc_iso()
        with self._lock:
            oid = self._next_id
            self._next_id += 1
            order = {
                "id": oid,
                "customer": customer,
                "items": items,
                "total": total,  # Server tự tính lại total, không tin giá trị từ client
                "status": "PENDING",
                "version": 1,
                "created_by": created_by,
                "created_at": now,
                "updated_at": now,
            }
            self._orders[oid] = order
            return self._serialize(order)

    def update_order(self, order_id: int, body: Any) -> dict[str, Any]:
        """Cập nhật lũy đẳng (idempotent PUT) chỉ hợp lệ khi đơn hàng đang PENDING."""
        if not isinstance(body, dict):
            raise OrderError(400, "INVALID_BODY", "Payload phải là JSON object")
        customer = body.get("customer")
        if not isinstance(customer, str) or not customer.strip():
            raise OrderError(400, "INVALID_CUSTOMER", "customer không được rỗng")
        customer = customer.strip()
        items, total = _validate_items(body.get("items"))
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                raise OrderError(404, "ORDER_NOT_FOUND", f"Không tìm thấy đơn hàng {order_id}")
            if order["status"] != "PENDING":
                raise OrderError(
                    409,
                    "ORDER_NOT_EDITABLE",
                    f"Cannot update order in state {order['status']}",
                )
            # Chỉ tăng version khi nội dung thực sự thay đổi (idempotent PUT)
            if order["customer"] != customer or order["items"] != items:
                order["customer"] = customer
                order["items"] = items
                order["total"] = total
                order["version"] += 1
                order["updated_at"] = _utc_iso()
            return self._serialize(order)

    def delete_order(self, order_id: int) -> dict[str, Any]:
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                raise OrderError(404, "ORDER_NOT_FOUND", f"Không tìm thấy đơn hàng {order_id}")
            if order["status"] == "PAID":
                raise OrderError(409, "CONFLICT_DELETE_PAID", "Cannot delete paid order.")
            if order["status"] == "SHIPPED":
                raise OrderError(409, "CONFLICT_DELETE_SHIPPED", "Cannot delete shipped order.")
            deleted = self._orders.pop(order_id)
            return {"deleted": True, "id": deleted["id"], "previous_status": deleted["status"]}

    def transition(self, order_id: int, action: str) -> dict[str, Any]:
        """Thực thi chuyển trạng thái hợp lệ: pay, cancel, ship."""
        allowed_map = {
            "pay": ({"PENDING"}, "PAID"),
            "cancel": ({"PENDING", "PAID"}, "CANCELLED"),
            "ship": ({"PAID"}, "SHIPPED"),
        }
        if action not in allowed_map:
            raise OrderError(404, "UNKNOWN_ACTION", f"Hành động không hợp lệ: {action}")
        valid_from, target = allowed_map[action]

        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                raise OrderError(404, "ORDER_NOT_FOUND", f"Không tìm thấy đơn hàng {order_id}")
            if order["status"] not in valid_from:
                raise OrderError(
                    409,
                    "INVALID_STATE_TRANSITION",
                    f"Cannot {action} order in state {order['status']}.",
                )
            order["status"] = target
            order["version"] += 1
            order["updated_at"] = _utc_iso()
            return self._serialize(order)
