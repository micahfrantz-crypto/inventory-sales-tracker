"""Domain model: Product plus the Transaction family (Sale / Restock).

All business rules live here so the menu, reports, and storage layers
cannot accidentally bypass them.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone


class InventoryError(Exception):
    """Base class for business-rule failures (caught by the menu)."""


class ValidationError(InventoryError):
    """A field or user input failed validation."""


class DuplicateSKUError(InventoryError):
    """An add-product action used a SKU that already exists."""


class ProductNotFoundError(InventoryError):
    """A lookup used a SKU that is not in the catalog."""


class InsufficientStockError(InventoryError):
    """A sale asked for more units than are on hand."""


def normalize_sku(raw) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValidationError("SKU must be a nonempty string.")
    return raw.strip().upper()


def require_text(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a nonempty string.")
    return value.strip()


def require_price(value, field: str = "Unit price") -> float:
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a number.")
    try:
        price = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a number (got {value!r}).") from None
    if not math.isfinite(price) or price <= 0:
        raise ValidationError(f"{field} must be greater than 0.")
    return round(price, 2)


def require_int(value, field: str, minimum: int) -> int:
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a whole number.")
    if isinstance(value, float) and not value.is_integer():
        raise ValidationError(f"{field} must be a whole number.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a whole number (got {value!r}).") from None
    if number < minimum:
        raise ValidationError(f"{field} must be >= {minimum}.")
    return number


class Product:
    def __init__(self, sku, name, category, unit_price,
                 quantity=0, low_stock_threshold=5, active=True):
        self.sku = normalize_sku(sku)
        self.name = require_text(name, "Name")
        self.category = require_text(category, "Category")
        self.unit_price = require_price(unit_price)
        self.quantity = require_int(quantity, "Quantity", 0)
        self.low_stock_threshold = require_int(low_stock_threshold, "Low-stock threshold", 0)
        if not isinstance(active, bool):
            raise ValidationError("Active status must be true or false.")
        self.active = active

    def restock(self, quantity) -> int:
        qty = require_int(quantity, "Restock quantity", 1)  # validate BEFORE mutating
        self.quantity += qty
        return self.quantity

    def sell(self, quantity) -> float:
        qty = require_int(quantity, "Sale quantity", 1)
        if not self.active:
            raise ValidationError(f"{self.sku} is inactive and cannot be sold.")
        if qty > self.quantity:
            raise InsufficientStockError(
                f"Cannot sell {qty} of {self.sku}: only {self.quantity} on hand.")
        subtotal = round(qty * self.unit_price, 2)
        self.quantity -= qty  # mutation happens only after every check passes
        return subtotal

    def is_low_stock(self) -> bool:
        return self.active and self.quantity <= self.low_stock_threshold

    def update(self, *, name=None, category=None, unit_price=None,
               low_stock_threshold=None, active=None) -> None:
        pending = {}
        if name is not None:
            pending["name"] = require_text(name, "Name")
        if category is not None:
            pending["category"] = require_text(category, "Category")
        if unit_price is not None:
            pending["unit_price"] = require_price(unit_price)
        if low_stock_threshold is not None:
            pending["low_stock_threshold"] = require_int(
                low_stock_threshold, "Low-stock threshold", 0)
        if active is not None:
            if not isinstance(active, bool):
                raise ValidationError("Active status must be true or false.")
            pending["active"] = active
        for field, value in pending.items():  # apply only after all validation passed
            setattr(self, field, value)

    def to_dict(self) -> dict:
        return {"sku": self.sku, "name": self.name, "category": self.category,
                "unit_price": self.unit_price, "quantity": self.quantity,
                "low_stock_threshold": self.low_stock_threshold, "active": self.active}

    @classmethod
    def from_dict(cls, row) -> "Product":
        try:
            return cls(sku=row["sku"], name=row["name"], category=row["category"],
                       unit_price=row["unit_price"], quantity=row["quantity"],
                       low_stock_threshold=row["low_stock_threshold"], active=row["active"])
        except (KeyError, TypeError) as exc:
            raise ValidationError(f"Product row is missing fields: {exc}") from exc


class Transaction:
    """Base class: shared fields and the shared receipt-line format."""
    kind = "TXN"

    def __init__(self, tx_id, sku, product_name, quantity, unit_price, timestamp=None):
        self.tx_id = require_text(tx_id, "Transaction id")
        self.sku = normalize_sku(sku)
        self.product_name = require_text(product_name, "Product name")
        self.quantity = require_int(quantity, "Transaction quantity", 1)
        self.unit_price = require_price(unit_price)
        self.timestamp = (require_text(timestamp, "Timestamp") if timestamp is not None
                          else datetime.now(timezone.utc).isoformat(timespec="seconds"))
        self.subtotal = round(self.quantity * self.unit_price, 2)

    def stock_delta(self) -> int:
        raise NotImplementedError("Subclasses must define stock_delta().")

    def revenue(self) -> float:
        return 0.0

    def receipt_line(self) -> str:
        return (f"{self.timestamp} | {self.tx_id:<5} | {self.kind:<7} | {self.sku:<8} | "
                f"{self.product_name:<20} | qty {self.quantity:>4} | "
                f"${self.unit_price:>7.2f} | ${self.subtotal:>8.2f}")

    def to_dict(self) -> dict:
        return {"type": self.kind, "tx_id": self.tx_id, "sku": self.sku,
                "product_name": self.product_name, "quantity": self.quantity,
                "unit_price": self.unit_price, "timestamp": self.timestamp}

    @staticmethod
    def from_dict(row) -> "Transaction":
        try:
            kind = row["type"]
            cls = {"SALE": Sale, "RESTOCK": Restock}.get(kind)
            if cls is None:
                raise ValidationError(f"Unknown transaction type {kind!r}.")
            return cls(tx_id=row["tx_id"], sku=row["sku"],
                       product_name=row["product_name"], quantity=row["quantity"],
                       unit_price=row["unit_price"], timestamp=row["timestamp"])
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValidationError(f"Transaction row is invalid: {exc}") from exc


class Sale(Transaction):
    kind = "SALE"

    def stock_delta(self) -> int:
        return -self.quantity

    def revenue(self) -> float:
        return self.subtotal


class Restock(Transaction):
    kind = "RESTOCK"

    def stock_delta(self) -> int:
        return self.quantity
    # revenue() stays 0.0: restocking adds inventory value, not sales revenue
