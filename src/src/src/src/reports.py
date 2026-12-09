"""Reporting helpers. Functions return strings or values and never mutate state."""
from __future__ import annotations


def inventory_line(product) -> str:
    status = "ACTIVE" if product.active else "INACTIVE"
    if product.is_low_stock():
        status += " / LOW"
    return (f"{product.sku:<8} | {product.name:<20} | {product.category:<12} | "
            f"${product.unit_price:>7.2f} | qty {product.quantity:>4} | "
            f"min {product.low_stock_threshold:>3} | {status}")


def inventory_report(inv) -> str:
    lines = ["=== INVENTORY ==="]
    if not inv.products:
        lines.append("(no products)")
    total = 0.0
    for product in sorted(inv.products.values(), key=lambda p: p.sku):
        lines.append(inventory_line(product))
        total += product.unit_price * product.quantity
    lines.append(f"Total inventory value: ${round(total, 2):.2f}")
    return "\n".join(lines)


def low_stock_report(inv) -> str:
    low = [p for p in sorted(inv.products.values(), key=lambda p: p.sku)
           if p.is_low_stock()]
    lines = ["=== LOW STOCK (active products with quantity <= threshold) ==="]
    lines.extend(inventory_line(p) for p in low)
    if not low:
        lines.append("No products are low on stock.")
    return "\n".join(lines)


def transaction_history(inv) -> str:
    lines = ["=== TRANSACTION HISTORY (chronological) ==="]
    ordered = sorted(inv.transactions, key=lambda tx: (tx.timestamp, tx.tx_id))
    # Polymorphism: each transaction formats itself; no type checks here.
    lines.extend(tx.receipt_line() for tx in ordered)
    if not ordered:
        lines.append("(no transactions)")
    return "\n".join(lines)


def total_revenue(inv) -> float:
    return round(sum(tx.revenue() for tx in inv.transactions), 2)  # Restock contributes 0


def units_sold(inv) -> int:
    return sum(tx.quantity for tx in inv.sales())


def recursive_units_total(records) -> int:
    """Recursively total the quantity field of transaction records.

    Base case: an empty list contributes 0.
    Recursive case: first record's quantity + recursive total of the rest.
    (Teaching helper; the standard report uses sum() and the two must agree.)
    """
    if not records:
        return 0
    return records[0].quantity + recursive_units_total(records[1:])


def sales_by_product(inv) -> dict:
    totals = {}
    for tx in inv.sales():
        entry = totals.setdefault(tx.sku, {"name": tx.product_name, "units": 0, "revenue": 0.0})
        entry["units"] += tx.quantity
        entry["revenue"] = round(entry["revenue"] + tx.subtotal, 2)
    return totals


def sales_by_category(inv) -> dict:
    totals = {}
    for tx in inv.sales():
        product = inv.products.get(tx.sku)
        category = product.category if product else "Unknown"
        entry = totals.setdefault(category, {"units": 0, "revenue": 0.0})
        entry["units"] += tx.quantity
        entry["revenue"] = round(entry["revenue"] + tx.subtotal, 2)
    return totals


def best_seller(inv):
    """Return (sku, units) for the top seller, or None if there are no sales.
    Tie rule: if several SKUs tie on units, the smallest SKU (alphabetical) wins."""
    totals = sales_by_product(inv)
    if not totals:
        return None
    top = max(entry["units"] for entry in totals.values())
    winners = sorted(sku for sku, entry in totals.items() if entry["units"] == top)
    return winners[0], top


def sales_summary(inv) -> str:
    lines = ["=== SALES SUMMARY ===",
             f"Total revenue: ${total_revenue(inv):.2f}",
             f"Units sold: {units_sold(inv)}",
             f"Units sold (recursive cross-check): {recursive_units_total(inv.sales())}",
             "By product:"]
    for sku, entry in sorted(sales_by_product(inv).items()):
        lines.append(f"  {sku} {entry['name']}: {entry['units']} units, ${entry['revenue']:.2f}")
    lines.append("By category (current catalog categories):")
    for category, entry in sorted(sales_by_category(inv).items()):
        lines.append(f"  {category}: {entry['units']} units, ${entry['revenue']:.2f}")
    winner = best_seller(inv)
    if winner is None:
        lines.append("Best seller: (no sales yet)")
    else:
        sku, units = winner
        lines.append(f"Best seller: {sku} ({units} units) - ties broken by smallest SKU")
    return "\n".join(lines)
