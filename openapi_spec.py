"""Định nghĩa và xuất hợp đồng OpenAPI 3.0.3 (YAML & JSON) cho RESTful Order API."""

from __future__ import annotations

import yaml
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
    spec = {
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
                        "sku": {"type": "string", "pattern": r"\S", "example": "LAB-KIT-02"},
                        "qty": {"type": "integer", "minimum": 1, "example": 2},
                        "price": {"type": "number", "minimum": 0, "multipleOf": 0.01, "example": 125.0},
                    },
                },
                "OrderList": {
                    "type": "object", "required": ["orders", "count", "_links"],
                    "properties": {
                        "orders": {"type": "array", "items": order_ref},
                        "count": {"type": "integer"},
                        "_links": {"type": "object", "additionalProperties": {"$ref": "#/components/schemas/LinkItem"}},
                    },
                },
                "DeleteResult": {
                    "type": "object", "required": ["id", "deleted", "previous_status"],
                    "properties": {"id": {"type": "integer"}, "deleted": {"type": "boolean"},
                                   "previous_status": {"type": "string", "enum": ["PENDING", "CANCELLED"]}},
                },
                "OrderInput": {
                    "type": "object",
                    "required": ["customer", "items"],
                    "properties": {
                        "customer": {"type": "string", "pattern": r"\S", "example": "Nguyen An"},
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
            "/openapi.json": {
                "get": {"summary": "OpenAPI JSON", "responses": {
                    "200": {"description": "OpenAPI document", "content": {"application/json": {"schema": {"type": "object"}}}}
                }}
            },
            "/openapi.yaml": {
                "get": {
                    "summary": "Export OpenAPI 3.0.3 YAML contract",
                    "responses": {"200": {"description": "OpenAPI YAML specification", "content": {"application/yaml": {"schema": {"type": "string"}}}}},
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
                        "200": {"description": "List of orders with HATEOAS _links", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/OrderList"}}}},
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
                        "201": {"description": "Order created", "headers": {"Location": {"schema": {"type": "string"}}}, "content": {"application/json": {"schema": order_ref}}},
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
                        "200": {"description": "Order deleted", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/DeleteResult"}}}},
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

    paths = spec["paths"]
    def error_response(description):
        return {"description": description, "content": {"application/json": {"schema": err_ref}}}
    paths["/api/v1/orders"]["get"]["responses"]["400"] = error_response("Invalid status filter")
    detail = paths["/api/v1/orders/{order_id}"]["get"]
    detail["parameters"] = [*id_param, {"in": "header", "name": "If-None-Match", "schema": {"type": "string"}}]
    for code in ("200", "304"):
        detail["responses"][code]["headers"] = {h: {"schema": {"type": "string"}} for h in ("ETag", "Cache-Control")}
    for path in paths.values():
        for operation in path.values():
            responses = operation["responses"]
            if "401" in responses:
                responses["401"]["headers"] = {"WWW-Authenticate": {"schema": {"type": "string"}}}
            if "requestBody" in operation:
                responses["413"] = error_response("Request body exceeds 1 MiB")
                responses["415"] = error_response("Expected application/json")
    return spec


class _ContractDumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True  # Lặp lại schema nhỏ để hợp đồng dễ đọc trực tiếp.


def to_yaml(obj: Any) -> str:
    return yaml.dump(obj, Dumper=_ContractDumper, sort_keys=False, allow_unicode=True).rstrip()


def export_openapi_yaml(path: str | Path = "openapi.yaml") -> Path:
    out = Path(path)
    out.write_text(to_yaml(build_openapi_spec()) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    p = export_openapi_yaml()
    print(f"Exported {p}")
