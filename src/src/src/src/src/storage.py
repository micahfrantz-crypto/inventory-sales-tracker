"""JSON persistence. Loading builds a NEW Inventory; only the caller swaps it
in, so a malformed file never damages valid in-memory data."""
from __future__ import annotations

import json
import os

from src.inventory import Inventory
from src.models import InventoryError, Product, Transaction

PRODUCTS_FILE = "products.json"
TRANSACTIONS_FILE = "transactions.json"


class StorageError(Exception):
    """A data file could not be read or understood."""


def _write_json(path, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2)
        handle.write("\n")
    os.replace(tmp, path)  # atomic: readers never see a half-written file


def save_inventory(inv, data_dir="data") -> None:
    os.makedirs(data_dir, exist_ok=True)
    products = [p.to_dict() for p in sorted(inv.products.values(), key=lambda p: p.sku)]
    transactions = [tx.to_dict() for tx in inv.transactions]
    _write_json(os.path.join(data_dir, PRODUCTS_FILE), products)
    _write_json(os.path.join(data_dir, TRANSACTIONS_FILE), transactions)


def _read_rows(path):
    if not os.path.exists(path):
        return []  # missing file -> safe empty state
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise StorageError(f"{path} is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise StorageError(f"Could not read {path}: {exc}") from exc
    if not isinstance(data, list):
        raise StorageError(f"{path} must contain a JSON list.")
    return data


def load_inventory(data_dir="data") -> Inventory:
    product_rows = _read_rows(os.path.join(data_dir, PRODUCTS_FILE))
    tx_rows = _read_rows(os.path.join(data_dir, TRANSACTIONS_FILE))
    fresh = Inventory()  # built separately; live state untouched on failure
    for row in product_rows:
        try:
            product = Product.from_dict(row)
            fresh.add_product(product.sku, product.name, product.category,
                              product.unit_price, product.quantity,
                              product.low_stock_threshold, product.active)
        except InventoryError as exc:
            raise StorageError(f"Invalid product row {row!r}: {exc}") from exc
    for row in tx_rows:
        try:
            fresh.transactions.append(Transaction.from_dict(row))
        except InventoryError as exc:
            raise StorageError(f"Invalid transaction row {row!r}: {exc}") from exc
    return fresh
