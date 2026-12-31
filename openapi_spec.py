"""Định nghĩa và xuất hợp đồng OpenAPI 3.0.3 (YAML & JSON) cho RESTful Order API."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_openapi_spec() -> dict[str, Any]:
    """Xây dựng đối tượng từ điển chuẩn OpenAPI 3.0.3."""
    order_ref = {"$ref": "#/components/schemas/Order"}
    err_ref = {"$ref": "#/components/schemas/ErrorResponse"}
    sec_req = [{"bearerAuth": []}]
    id_param = [
        {
            "name": "order_id",
            "in": "path",
            "required": True,
            "schema": {"type": "integer", "example": 102},
        }
    ]
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "INT1405 Order Management REST API",
            "version": "1.0.0",
            "description": "Richardson Level 2+/3 RESTful Order Management service with HATEOAS _links, HS256 JWT authentication, and state conflict handling (409).",
        },
        "servers": [{"url": "http://127.0.0.1:8080", "description": "Local development server"}],
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
            },
            "schemas": {
                "OrderItem": {
                    "type": "object",
                    "required": ["sku", "qty", "price"],
                    "properties": {
                        "sku": {"type": "string", "example": "LAB-KIT-02"},
                        "qty": {"type": "integer", "minimum": 1, "example": 2},
                        "price": {"type": "number", "minimum": 0, "example": 125.0},
                    },
                },
                "OrderInput": {
                    "type": "object",
                    "required": ["customer", "items"],
                    "properties": {
                        "customer": {"type": "string", "example": "Nguyen An"},
                        "items": {"type": "array", "minItems": 1, "items": {"$ref": "#/components/schemas/OrderItem"}},
                    },
                },
                "LinkItem": {
                    "type": "object",
                    "properties": {
                        "href": {"type": "string", "example": "/api/v1/orders/102/pay"},
                        "method": {"type": "string", "example": "POST"},
                    },
                },
                "Order": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer", "example": 102},
                        "customer": {"type": "string", "example": "Le Hoa"},
                        "items": {"type": "array", "items": {"$ref": "#/components/schemas/OrderItem"}},
                        "total": {"type": "number", "example": 250.0},
                        "status": {"type": "string", "enum": ["PENDING", "PAID", "SHIPPED", "CANCELLED"]},
                        "version": {"type": "integer", "example": 1},
                        "created_by": {"type": "string", "example": "alice"},
                        "created_at": {"type": "string", "format": "date-time"},
                        "updated_at": {"type": "string", "format": "date-time"},
                        "_links": {"type": "object", "additionalProperties": {"$ref": "#/components/schemas/LinkItem"}},
                    },
                },
                "AuthRequest": {
                    "type": "object",
                    "required": ["username", "password"],
                    "properties": {
                        "username": {"type": "string", "example": "alice"},
                        "password": {"type": "string", "example": "secret123"},
                    },
                },
                "AuthResponse": {
                    "type": "object",
                    "properties": {
                        "access_token": {"type": "string"},
                        "token_type": {"type": "string", "example": "Bearer"},
                        "expires_in": {"type": "integer", "example": 3600},
                    },
                },
                "ErrorResponse": {
                    "type": "object",
                    "properties": {
                        "error": {"type": "string"},
                        "message": {"type": "string"},
                    },
                },
            },
        },
        "paths": {
            "/health": {
                "get": {
                    "summary": "Health check",
                    "responses": {"200": {"description": "Service is healthy"}},
                }
            },
            "/openapi.yaml": {
                "get": {
                    "summary": "Export OpenAPI 3.0.3 YAML contract",
                    "responses": {"200": {"description": "OpenAPI YAML specification"}},
                }
            },
            "/api/v1/auth/token": {
                "post": {
                    "summary": "Issue HS256 JWT Bearer token",
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/AuthRequest"}}},
                    },
                    "responses": {
                        "200": {"description": "Token issued", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/AuthResponse"}}}},
                        "400": {"description": "Bad request", "content": {"application/json": {"schema": err_ref}}},
                        "401": {"description": "Invalid credentials", "content": {"application/json": {"schema": err_ref}}},
                    },
                }
            },
            "/api/v1/orders": {
                "get": {
                    "summary": "List orders (optional status filter)",
                    "security": sec_req,
                    "parameters": [
                        {
                            "name": "status",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "string", "enum": ["PENDING", "PAID", "SHIPPED", "CANCELLED"]},
                        }
                    ],
                    "responses": {
                        "200": {"description": "List of orders with HATEOAS _links"},
                        "401": {"description": "Missing or invalid JWT", "content": {"application/json": {"schema": err_ref}}},
                    },
                },
                "post": {
                    "summary": "Create a new order (status PENDING)",
                    "security": sec_req,
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/OrderInput"}}},
                    },
                    "responses": {
                        "201": {"description": "Order created", "content": {"application/json": {"schema": order_ref}}},
                        "400": {"description": "Validation error", "content": {"application/json": {"schema": err_ref}}},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                    },
                },
            },
            "/api/v1/orders/{order_id}": {
                "get": {
                    "summary": "Get order by ID (supports ETag / 304 Not Modified)",
                    "security": sec_req,
                    "parameters": id_param,
                    "responses": {
                        "200": {"description": "Order found", "content": {"application/json": {"schema": order_ref}}},
                        "304": {"description": "Not Modified (ETag matched)"},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                        "404": {"description": "Order not found", "content": {"application/json": {"schema": err_ref}}},
                    },
                },
                "put": {
                    "summary": "Idempotent update of a PENDING order",
                    "security": sec_req,
                    "parameters": id_param,
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/OrderInput"}}},
                    },
                    "responses": {
                        "200": {"description": "Order updated", "content": {"application/json": {"schema": order_ref}}},
                        "400": {"description": "Validation error", "content": {"application/json": {"schema": err_ref}}},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                        "404": {"description": "Order not found", "content": {"application/json": {"schema": err_ref}}},
                        "409": {"description": "Order not editable in current state", "content": {"application/json": {"schema": err_ref}}},
                    },
                },
                "delete": {
                    "summary": "Delete PENDING or CANCELLED order",
                    "security": sec_req,
                    "parameters": id_param,
                    "responses": {
                        "200": {"description": "Order deleted"},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                        "404": {"description": "Order not found", "content": {"application/json": {"schema": err_ref}}},
                        "409": {"description": "Cannot delete paid or shipped order", "content": {"application/json": {"schema": err_ref}}},
                    },
                },
            },
            "/api/v1/orders/{order_id}/pay": {
                "post": {
                    "summary": "Pay a PENDING order (PENDING -> PAID)",
                    "security": sec_req,
                    "parameters": id_param,
                    "responses": {
                        "200": {"description": "Order paid", "content": {"application/json": {"schema": order_ref}}},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                        "404": {"description": "Order not found", "content": {"application/json": {"schema": err_ref}}},
                        "409": {"description": "Invalid state transition", "content": {"application/json": {"schema": err_ref}}},
                    },
                }
            },
            "/api/v1/orders/{order_id}/cancel": {
                "post": {
                    "summary": "Cancel a PENDING or PAID order",
                    "security": sec_req,
                    "parameters": id_param,
                    "responses": {
                        "200": {"description": "Order cancelled", "content": {"application/json": {"schema": order_ref}}},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                        "404": {"description": "Order not found", "content": {"application/json": {"schema": err_ref}}},
                        "409": {"description": "Invalid state transition", "content": {"application/json": {"schema": err_ref}}},
                    },
                }
            },
            "/api/v1/orders/{order_id}/ship": {
                "post": {
                    "summary": "Ship a PAID order (PAID -> SHIPPED)",
                    "security": sec_req,
                    "parameters": id_param,
                    "responses": {
                        "200": {"description": "Order shipped", "content": {"application/json": {"schema": order_ref}}},
                        "401": {"description": "Unauthorized", "content": {"application/json": {"schema": err_ref}}},
                        "404": {"description": "Order not found", "content": {"application/json": {"schema": err_ref}}},
                        "409": {"description": "Invalid state transition", "content": {"application/json": {"schema": err_ref}}},
                    },
                }
            },
        },
    }


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if (
        text == ""
        or any(ch in text for ch in ":#{}[],&*!|>'\"%@`")
        or text.startswith(("/", "-", " "))
        or text.endswith(" ")
        or text in ("true", "false", "null", "yes", "no")
    ):
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


def to_yaml(obj: Any, indent: int = 0) -> str:
    """Bộ xuất YAML chuẩn gọn nhẹ cho OpenAPI 3.0.3 (không cần PyYAML)."""
    pad = "  " * indent
    if isinstance(obj, dict):
        lines: list[str] = []
        for k, v in obj.items():
            key_str = _yaml_scalar(k)
            if isinstance(v, (dict, list)) and len(v) > 0:
                lines.append(f"{pad}{key_str}:")
                lines.append(to_yaml(v, indent + 1))
            elif isinstance(v, dict):
                lines.append(f"{pad}{key_str}: {{}}")
            elif isinstance(v, list):
                lines.append(f"{pad}{key_str}: []")
            else:
                lines.append(f"{pad}{key_str}: {_yaml_scalar(v)}")
        return "\n".join(lines)
    if isinstance(obj, list):
        lines = []
        for item in obj:
            if isinstance(item, dict):
                inner = to_yaml(item, indent + 1).splitlines()
                if inner:
                    first = inner[0].lstrip()
                    lines.append(f"{pad}- {first}")
                    lines.extend(inner[1:])
                else:
                    lines.append(f"{pad}- {{}}")
            else:
                lines.append(f"{pad}- {_yaml_scalar(item)}")
        return "\n".join(lines)
    return f"{pad}{_yaml_scalar(obj)}"


def export_openapi_yaml(path: str | Path = "openapi.yaml") -> Path:
    out = Path(path)
    out.write_text(to_yaml(build_openapi_spec()) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    p = export_openapi_yaml()
    print(f"Exported {p}")
