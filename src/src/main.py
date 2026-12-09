"""Command-line menu. Run from the repo root:  python -m src.main"""
from __future__ import annotations

import os

from src.inventory import Inventory
from src.models import InventoryError, ValidationError
from src import reports
from src.storage import StorageError, load_inventory, save_inventory

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "data")

MENU = """
=== INVENTORY & SALES TRACKER ===
 1) Add product            7) Inventory report
 2) Find product by SKU    8) Low-stock report
 3) Search by name         9) Transaction history
 4) Update product        10) Sales summary
 5) Restock               11) Save data
 6) Record sale           12) Load data
 0) Quit
"""


def read_int(prompt):
    raw = input(prompt)
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(f"'{raw}' is not a whole number.") from None


def read_int_default(prompt, default):
    raw = input(prompt).strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ValidationError(f"'{raw}' is not a whole number.") from None


def read_price(prompt):
    raw = input(prompt)
    try:
        return float(raw)
    except ValueError:
        raise ValidationError(f"'{raw}' is not a valid number.") from None


def parse_yes_no(raw):
    value = raw.strip().casefold()
    if value in ("y", "yes"):
        return True
    if value in ("n", "no"):
        return False
    raise ValidationError("Please answer y or n.")


def add_product_action(state):
    sku = input("SKU: ")
    name = input("Name: ")
    category = input("Category: ")
    price = read_price("Unit price: ")
    quantity = read_int_default("Starting quantity [0]: ", 0)
    threshold = read_int_default("Low-stock threshold [5]: ", 5)
    product = state.add_product(sku, name, category, price, quantity, threshold)
    print(f"Added {product.sku}.")


def find_action(state):
    product = state.get_product(input("SKU: "))
    print(reports.inventory_line(product))


def search_action(state):
    matches = state.search_by_name(input("Name contains: "))
    if not matches:
        print("No matching products.")
    for product in matches:
        print(reports.inventory_line(product))


def update_action(state):
    product = state.get_product(input("SKU to update: "))
    print(reports.inventory_line(product))
    print("Press Enter to keep the current value. SKU and quantity are not editable.")
    fields = {}
    name = input(f"Name [{product.name}]: ").strip()
    if name:
        fields["name"] = name
    category = input(f"Category [{product.category}]: ").strip()
    if category:
        fields["category"] = category
    price = input(f"Unit price [{product.unit_price:.2f}]: ").strip()
    if price:
        try:
            fields["unit_price"] = float(price)
        except ValueError:
            raise ValidationError(f"'{price}' is not a valid number.") from None
    threshold = input(f"Low-stock threshold [{product.low_stock_threshold}]: ").strip()
    if threshold:
        try:
            fields["low_stock_threshold"] = int(threshold)
        except ValueError:
            raise ValidationError(f"'{threshold}' is not a whole number.") from None
    active = input(f"Active [{'y' if product.active else 'n'}] (y/n): ").strip()
    if active:
        fields["active"] = parse_yes_no(active)
    if not fields:
        print("Nothing to update.")
        return
    state.update_product(product.sku, **fields)
    print("Updated.")


def restock_action(state):
    sku = input("SKU: ")
    qty = read_int("Quantity to add: ")
    tx = state.restock(sku, qty)
    print(tx.receipt_line())
    print(f"{tx.sku} now has {state.get_product(tx.sku).quantity} on hand.")


def sale_action(state):
    sku = input("SKU: ")
    qty = read_int("Quantity to sell: ")
    tx = state.record_sale(sku, qty)
    print(tx.receipt_line())
    print(f"Subtotal ${tx.subtotal:.2f}; {tx.sku} now has "
          f"{state.get_product(tx.sku).quantity} left.")


def inventory_report_action(state):
    print(reports.inventory_report(state))


def low_stock_action(state):
    print(reports.low_stock_report(state))


def history_action(state):
    print(reports.transaction_history(state))


def summary_action(state):
    print(reports.sales_summary(state))


def save_action(state):
    try:
        save_inventory(state, DATA_DIR)
    except OSError as exc:
        print(f"Save failed: {exc}")
        return
    print(f"Saved {len(state.products)} products and "
          f"{len(state.transactions)} transactions.")


def load_action(state):
    try:
        fresh = load_inventory(DATA_DIR)
    except StorageError as exc:
        print(f"Load failed: {exc}")
        print("Keeping the current in-memory data.")
        return state
    print(f"Loaded {len(fresh.products)} products and "
          f"{len(fresh.transactions)} transactions.")
    return fresh


ACTIONS = {
    "1": add_product_action, "2": find_action, "3": search_action,
    "4": update_action, "5": restock_action, "6": sale_action,
    "7": inventory_report_action, "8": low_stock_action,
    "9": history_action, "10": summary_action,
    "11": save_action, "12": load_action,
}


def run_menu(state):
    while True:
        print(MENU)
        choice = input("Choose an option: ").strip()
        if choice == "0":
            print("Goodbye. (Use option 11 before quitting to keep your data.)")
            return
        action = ACTIONS.get(choice)
        if action is None:
            print("Unknown option. Enter a number from the menu.")
            continue
        try:
            result = action(state)
            if result is not None:
                state = result
        except InventoryError as exc:  # business-rule failures, incl. ValidationError
            print(f"Rejected: {exc}")
        except ValueError as exc:      # numeric parsing fallback
            print(f"Invalid input: {exc}")


def main():
    try:
        state = load_inventory(DATA_DIR)
        print(f"Startup: loaded {len(state.products)} products, "
              f"{len(state.transactions)} transactions.")
    except StorageError as exc:
        print(f"Startup warning: {exc}")
        print("Starting with an empty inventory.")
        state = Inventory()
    try:
        run_menu(state)
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed; exiting without saving.")


if __name__ == "__main__":
    main()
