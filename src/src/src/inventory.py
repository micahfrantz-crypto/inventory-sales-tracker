"""Application state: a SKU-keyed product dictionary and a transaction list."""
from __future__ import annotations

from src.models import (Product, Sale, Restock, Transaction, normalize_sku,
                        require_int, require_text, DuplicateSKUError,
                        ProductNotFoundError, ValidationError)


class Inventory:
    def __init__(self):
        self.products: dict[str, Product] = {}
        self.transactions: list[Transaction] = []

    def add_product(self, sku, name, category, unit_price,
                    quantity=0, low_stock_threshold=5, active=True) -> Product:
        product = Product(sku, name, category, unit_price,
                          quantity, low_stock_threshold, active)
        if product.sku in self.products:
            raise DuplicateSKUError(f"SKU {product.sku} already exists.")
        self.products[product.sku] = product
        return product

    def get_product(self, sku) -> Product:
        key = normalize_sku(sku)
        if key not in self.products:
            raise ProductNotFoundError(f"No product with SKU {key}.")
        return self.products[key]

    def search_by_name(self, text) -> list[Product]:
        needle = require_text(text, "Search text").casefold()
        return [p for p in self.products.values() if needle in p.name.casefold()]

    def update_product(self, sku, **fields) -> Product:
        allowed = {"name", "category", "unit_price", "low_stock_threshold", "active"}
        rejected = sorted(set(fields) - allowed)
        if rejected:
            raise ValidationError(f"Fields that cannot be edited: {', '.join(rejected)}")
        product = self.get_product(sku)
        product.update(**fields)
        return product

    def restock(self, sku, quantity) -> Restock:
        product = self.get_product(sku)
        qty = require_int(quantity, "Restock quantity", 1)
        product.restock(qty)
        tx = Restock(self._next_tx_id(), product.sku, product.name, qty, product.unit_price)
        self.transactions.append(tx)
        return tx

    def record_sale(self, sku, quantity) -> Sale:
        product = self.get_product(sku)
        qty = require_int(quantity, "Sale quantity", 1)
        subtotal = product.sell(qty)  # raises BEFORE changing quantity if invalid
        tx = Sale(self._next_tx_id(), product.sku, product.name, qty, product.unit_price)
        self.transactions.append(tx)  # reached only if the sale fully succeeded
        return tx

    def sales(self) -> list[Sale]:
        return [tx for tx in self.transactions if isinstance(tx, Sale)]

    def _next_tx_id(self) -> str:
        highest = 0
        for tx in self.transactions:
            suffix = tx.tx_id[1:]
            if tx.tx_id.startswith("T") and suffix.isdigit():
                highest = max(highest, int(suffix))
        return f"T{highest + 1:04d}"
