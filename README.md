# inventory-sales-tracker
# Inventory and Sales Tracker
COSC 240-001 — Individual semester project — YOUR NAME

A command-line store manager: products, restocks, sales, validation, reports,
and JSON persistence. All data is synthetic.

## Setup and run
Requires Python 3.10+ (standard library only, nothing to install).

    python -m src.main                        # run the app
    python -m unittest discover -s tests -v   # run the test suite
    python prototype.py                       # week 2-3 prototype (kept for history)

## Project charter
- **Scenario:** "Campus Corner Store," a small campus shop selling stationery,
  electronics, and home goods. One clerk manages the catalog, restocks shelves,
  and rings up sales. All products and records are fictional.
- **Individual work plan:** build in weekly increments (see weekly log); every
  increment ends with a runnable program and passing tests.
- **Menu actions:** add / find / search / update product; restock; record sale;
  inventory, low-stock, transaction-history, and sales-summary reports; save;
  load; quit.
- **Definition of done:** every menu action works without an unhandled
  exception; invalid actions are rejected with a clear message and leave
  quantity and sales history unchanged; the test suite passes; data survives
  save/restart; this README documents design, tests, and progress.

## Product fields
| Field | Rule |
|---|---|
| SKU | nonempty, trimmed, uppercased, unique key |
| name | nonempty after trimming |
| category | nonempty after trimming |
| unit price | number > 0, rounded to 2 decimals |
| quantity | whole number >= 0 |
| low-stock threshold | whole number >= 0 |
| active | boolean; inactive products cannot be sold |

## State trace (Week 3)
Restock: SKU-002 Gel Pen Blue, quantity 80 -> restock 50 -> 130 (T0001).
Sale: SKU-001 Notebook A5, quantity 43 -> sell 3 @ $3.50 -> 40,
subtotal $10.50 (T0002). Seed data reflects these traces.

## Exact expected output lines (Week 3)
Inventory line for SKU-001 (qty 40, threshold 10):

    SKU-001  | Notebook A5          | Stationery   | $   3.50 | qty   40 | min  10 | ACTIVE

Sales receipt line for T0002:

    2026-09-15T14:30:00+00:00 | T0002 | SALE    | SKU-001  | Notebook A5          | qty    3 | $   3.50 | $   10.50

(New transactions get the current UTC timestamp; all other columns are fixed.)

## Menu mock-up (Week 5)

    === INVENTORY & SALES TRACKER ===
     1) Add product            7) Inventory report
     2) Find product by SKU    8) Low-stock report
     3) Search by name         9) Transaction history
     4) Update product        10) Sales summary
     5) Restock               11) Save data
     6) Record sale           12) Load data
     0) Quit

## Pseudocode (Week 5)
Add product: read fields -> validate all -> normalize SKU -> if SKU exists,
reject -> else insert into dictionary.
Restock: read SKU + qty -> look up product (reject if missing) -> validate
qty >= 1 -> increase quantity -> append Restock transaction.
Record sale: read SKU + qty -> look up product -> validate qty >= 1, active,
qty <= on hand -> compute subtotal -> decrease quantity -> append Sale.
Any failure before the mutation leaves state unchanged.
Inventory report: sort products by SKU -> format one line each -> sum
price * quantity for total value.
Implementation order: validation helpers -> Product -> Inventory workflows ->
menu -> reports -> storage -> transaction classes -> recursion.

## Design decisions and business rules
- Validate-before-mutate: every check runs before any quantity change or
  history append, so rejected actions cause no partial state changes.
- SKUs are trimmed and uppercased everywhere; name search is partial and
  case-insensitive (casefold).
- Low stock means active AND quantity <= threshold (equality counts as low).
- Transactions snapshot the product name and unit price at transaction time,
  so later product edits never rewrite receipts.
- Quantity and SKU are not editable via update; quantity changes only through
  recorded transactions, keeping history and stock consistent.
- Best-seller tie rule: highest units sold wins; ties go to the smallest SKU
  alphabetically.
- Category totals use the product's current category (documented choice).
- Money is stored as floats rounded to cents at each computation and printed
  with two decimals; Decimal would be the production-grade alternative.
- Loading builds a new Inventory and only swaps it in on success; malformed
  JSON raises StorageError and live data is kept. Saves write to a .tmp file
  then os.replace for atomicity.

## UML (Week 9 / Week 13)

    Product
      sku, name, category, unit_price, quantity, low_stock_threshold, active
      restock(qty) -> int          sell(qty) -> subtotal
      update(**fields)             is_low_stock() -> bool
      to_dict() / from_dict(row)

    Inventory
      products: dict[SKU -> Product]   transactions: list[Transaction]
      add_product / get_product / search_by_name / update_product
      restock / record_sale / sales

    Transaction (base)
      tx_id, sku, product_name, quantity, unit_price, timestamp, subtotal
      receipt_line() -> str     stock_delta() -> int     revenue() -> float
        |-- Sale:    stock_delta = -qty, revenue = subtotal
        |-- Restock: stock_delta = +qty, revenue = 0.0

## JSON schema (Week 12)
data/products.json: list of objects with the seven product fields above.
data/transactions.json: list of objects with type ("SALE" | "RESTOCK"),
tx_id, sku, product_name, quantity, unit_price, timestamp (ISO 8601, UTC).
Missing files -> empty state. Malformed JSON or invalid rows -> StorageError,
in-memory data kept.

## Test log (fill "Actual" after each real run)
Command: python -m unittest discover -s tests -v   (run date: ____)

| # | Case | Expected | Actual |
|---|------|----------|--------|
| 1 | valid sale 3 x 3.50 | subtotal 10.50, qty 7, 1 transaction | |
| 2 | oversell 11 of 10 | InsufficientStockError; qty 10; history empty; revenue 0 | |
| 3 | duplicate SKU (case-insensitive) | DuplicateSKUError; catalog unchanged | |
| 4 | blank name | ValidationError | |
| 5 | price 0 / -2 / "abc" | ValidationError for each | |
| 6 | sale quantity 0 | ValidationError; qty unchanged | |
| 7 | restock 50 | qty 70; RESTOCK transaction | |
| 8 | sell exactly all stock | qty 0; low stock true | |
| 9 | qty == threshold / +1 | low at equality; not low above | |
| 10 | inactive product sale | ValidationError; qty unchanged | |
| 11 | SKU " sku-009 " | stored/lookup as SKU-009 | |
| 12 | missing SKU lookup | ProductNotFoundError | |
| 13 | search "note" / "PEN" | partial, case-insensitive matches | |
| 14 | update name/price after sale | product changes; receipt snapshot and history kept | |
| 15 | history with sale + restock | both lines via shared receipt_line() | |
| 16 | recursive vs standard totals | equal for sales and all transactions | |
| 17 | best-seller tie (2 vs 2) | smallest SKU wins | |
| 18 | revenue + category totals | 12.00; Stationery 6 units; restock excluded | |
| 19 | save/load round trip | identical product/transaction data and totals | |
| 20 | malformed JSON load | StorageError; live data intact | |
| 21 | missing data files | empty inventory, no crash | |
| 22 | invalid data row (qty "many") | StorageError | |

## Weekly progress log
| Week | Commit(s) | What changed | Tests run |
|---|---|---|---|
| 2 | | repo, charter, prototype | |
| 3 | | fields, seed data, state trace | |
| ... | | | |
| 16 | | final integration, clean-clone check, final tag | |

## Individual development reflection
(Write after submission: what you built, hardest bug and how you debugged it,
what you would do differently, what you can now explain confidently.)
