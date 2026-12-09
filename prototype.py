from decimal import Decimal, InvalidOperation

def to_decimal(value):
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Price and quantity must be valid numbers.")

def calculate_subtotal(unit_price, quantity):
    if unit_price < 0:
        raise ValueError("Unit price must be nonnegative.")
    if quantity < 0:
        raise ValueError("Quantity must be nonnegative.")

    subtotal = unit_price * quantity
    return subtotal.quantize(Decimal("0.01"))

def main():
    product_name = "Mechanical Pencil"
    sku = "PEN-001"
    unit_price = to_decimal("2.75")
    quantity = 6

    subtotal = calculate_subtotal(unit_price, quantity)

    print("Product inventory line")
    print("-" * 40)
    print(f"SKU: {sku}")
    print(f"Name: {product_name}")
    print(f"Unit price: ${unit_price:.2f}")
    print(f"Quantity: {quantity}")

    print()
    print("Sales receipt line")
    print("-" * 40)
    print(f"Item: {product_name}")
    print(f"Quantity sold: {quantity}")
    print(f"Unit price: ${unit_price:.2f}")
    print(f"Subtotal: ${subtotal:.2f}")

if __name__ == "__main__":
    main()
