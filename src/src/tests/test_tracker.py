import json
import os
import tempfile
import unittest

from src import reports, storage
from src.inventory import Inventory
from src.models import (DuplicateSKUError, InsufficientStockError,
                        ProductNotFoundError, ValidationError)


def make_inventory():
    inv = Inventory()
    inv.add_product("SKU-001", "Notebook A5", "Stationery", 3.50, 10, 5)
    inv.add_product("SKU-002", "Gel Pen Blue", "Stationery", 1.25, 20, 25)
    return inv


class ProductRuleTests(unittest.TestCase):
    def test_valid_sale(self):
        inv = make_inventory()
        tx = inv.record_sale("SKU-001", 3)
        self.assertEqual(tx.subtotal, 10.50)
        self.assertEqual(inv.get_product("SKU-001").quantity, 7)
        self.assertEqual(len(inv.transactions), 1)

    def test_oversell_changes_nothing(self):
        inv = make_inventory()
        with self.assertRaises(InsufficientStockError):
            inv.record_sale("SKU-001", 11)
        self.assertEqual(inv.get_product("SKU-001").quantity, 10)
        self.assertEqual(inv.transactions, [])
        self.assertEqual(reports.total_revenue(inv), 0.0)

    def test_duplicate_sku(self):
        inv = make_inventory()
        with self.assertRaises(DuplicateSKUError):
            inv.add_product("sku-001", "Copy", "Stationery", 2.00)
        self.assertEqual(len(inv.products), 2)

    def test_blank_name(self):
        inv = make_inventory()
        with self.assertRaises(ValidationError):
            inv.add_product("SKU-003", "   ", "Stationery", 2.00)

    def test_bad_price(self):
        for price in (0, -2, "abc"):
            with self.assertRaises(ValidationError):
                make_inventory().add_product("SKU-003", "Eraser", "Stationery", price)

    def test_zero_sale_quantity(self):
        inv = make_inventory()
        with self.assertRaises(ValidationError):
            inv.record_sale("SKU-001", 0)
        self.assertEqual(inv.get_product("SKU-001").quantity, 10)

    def test_restock(self):
        inv = make_inventory()
        tx = inv.restock("SKU-002", 50)
        self.assertEqual(tx.kind, "RESTOCK")
        self.assertEqual(inv.get_product("SKU-002").quantity, 70)

    def test_sell_exact_stock_boundary(self):
        inv = make_inventory()
        inv.record_sale("SKU-001", 10)
        product = inv.get_product("SKU-001")
        self.assertEqual(product.quantity, 0)
        self.assertTrue(product.is_low_stock())

    def test_low_stock_threshold_boundary(self):
        inv = make_inventory()
        product = inv.get_product("SKU-001")  # qty 10, threshold 5
        inv.record_sale("SKU-001", 5)         # qty == threshold -> low
        self.assertTrue(product.is_low_stock())
        inv.restock("SKU-001", 1)             # qty 6 > threshold -> not low
        self.assertFalse(product.is_low_stock())

    def test_inactive_sale_rejected(self):
        inv = make_inventory()
        inv.update_product("SKU-001", active=False)
        with self.assertRaises(ValidationError):
            inv.record_sale("SKU-001", 1)
        self.assertEqual(inv.get_product("SKU-001").quantity, 10)


class SearchUpdateTests(unittest.TestCase):
    def test_sku_normalization(self):
        inv = make_inventory()
        inv.add_product(" sku-009 ", "Sticky Notes", "Stationery", 2.25)
        self.assertEqual(inv.get_product("SKU-009").name, "Sticky Notes")
        self.assertEqual(inv.get_product(" sku-009 ").sku, "SKU-009")

    def test_missing_sku(self):
        with self.assertRaises(ProductNotFoundError):
            make_inventory().get_product("NOPE")

    def test_partial_case_insensitive_search(self):
        inv = make_inventory()
        self.assertEqual([p.sku for p in inv.search_by_name("note")], ["SKU-001"])
        self.assertEqual([p.sku for p in inv.search_by_name("PEN")], ["SKU-002"])

    def test_update_keeps_history_snapshot(self):
        inv = make_inventory()
        tx = inv.record_sale("SKU-001", 1)
        inv.update_product("SKU-001", name="Notebook A6", unit_price=3.75)
        self.assertEqual(inv.get_product("SKU-001").name, "Notebook A6")
        self.assertEqual(tx.product_name, "Notebook A5")  # receipt snapshot preserved
        self.assertEqual(tx.subtotal, 3.50)
        self.assertEqual(len(inv.transactions), 1)


class ReportTests(unittest.TestCase):
    def test_history_polymorphism(self):
        inv = make_inventory()
        inv.restock("SKU-002", 5)
        inv.record_sale("SKU-001", 2)
        text = reports.transaction_history(inv)
        self.assertIn("RESTOCK", text)
        self.assertIn("SALE", text)

    def test_recursive_matches_standard(self):
        inv = make_inventory()
        inv.record_sale("SKU-001", 3)
        inv.record_sale("SKU-002", 4)
        inv.restock("SKU-002", 10)
        self.assertEqual(reports.recursive_units_total(inv.sales()),
                         reports.units_sold(inv))
        self.assertEqual(reports.recursive_units_total(inv.transactions),
                         sum(tx.quantity for tx in inv.transactions))

    def test_best_seller_tie_rule(self):
        inv = make_inventory()
        inv.record_sale("SKU-002", 2)
        inv.record_sale("SKU-001", 2)
        self.assertEqual(reports.best_seller(inv), ("SKU-001", 2))

    def test_revenue_and_category_totals(self):
        inv = make_inventory()
        inv.record_sale("SKU-001", 2)  # 7.00
        inv.record_sale("SKU-002", 4)  # 5.00
        inv.restock("SKU-001", 5)      # not revenue
        self.assertEqual(reports.total_revenue(inv), 12.00)
        self.assertEqual(reports.sales_by_category(inv)["Stationery"]["units"], 6)


class StorageTests(unittest.TestCase):
    def test_round_trip(self):
        inv = make_inventory()
        inv.record_sale("SKU-001", 3)
        with tempfile.TemporaryDirectory() as tmp:
            storage.save_inventory(inv, tmp)
            loaded = storage.load_inventory(tmp)
        self.assertEqual(
            [p.to_dict() for p in sorted(loaded.products.values(), key=lambda p: p.sku)],
            [p.to_dict() for p in sorted(inv.products.values(), key=lambda p: p.sku)])
        self.assertEqual([t.to_dict() for t in loaded.transactions],
                         [t.to_dict() for t in inv.transactions])
        self.assertEqual(reports.total_revenue(loaded), reports.total_revenue(inv))

    def test_malformed_json_keeps_memory(self):
        inv = make_inventory()
        inv.record_sale("SKU-001", 1)
        with tempfile.TemporaryDirectory() as tmp:
            storage.save_inventory(inv, tmp)
            with open(os.path.join(tmp, storage.PRODUCTS_FILE), "w",
                      encoding="utf-8") as fh:
                fh.write("{ this is not valid JSON")
            with self.assertRaises(storage.StorageError):
                storage.load_inventory(tmp)
        self.assertEqual(inv.get_product("SKU-001").quantity, 9)  # live data intact
        self.assertEqual(len(inv.transactions), 1)

    def test_missing_files_start_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            loaded = storage.load_inventory(tmp)
        self.assertEqual(loaded.products, {})
        self.assertEqual(loaded.transactions, [])

    def test_invalid_row_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = [{"sku": "SKU-001", "name": "X", "category": "Y",
                    "unit_price": 1.0, "quantity": "many",
                    "low_stock_threshold": 1, "active": True}]
            with open(os.path.join(tmp, storage.PRODUCTS_FILE), "w",
                      encoding="utf-8") as fh:
                json.dump(bad, fh)
            with self.assertRaises(storage.StorageError):
                storage.load_inventory(tmp)


if __name__ == "__main__":
    unittest.main()
