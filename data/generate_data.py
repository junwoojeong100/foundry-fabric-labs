#!/usr/bin/env python3
"""
Generate a small, deterministic retail demo dataset for the Fabric OneLake lab.

Outputs three CSV files into the same folder:
  - products.csv   (dim)  ProductID, ProductName, Category, UnitPrice
  - customers.csv  (dim)  CustomerID, CustomerName, Region, Segment
  - sales.csv      (fact) SaleID, OrderDate, CustomerID, ProductID, Quantity, UnitPrice, TotalAmount

The data is seeded (random.seed) so every run produces identical rows, which lets
customers reproduce the exact same Fabric Data Agent answers when they follow the guide.

Usage:
    python3 generate_data.py            # writes CSVs next to this script
    python3 generate_data.py --rows 500 # override number of sales rows
"""
import argparse
import csv
import os
import random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))

PRODUCTS = [
    # ProductName, Category, UnitPrice
    ("Contoso Wireless Mouse",      "Accessories", 24.99),
    ("Contoso Mechanical Keyboard", "Accessories", 89.00),
    ("Contoso USB-C Hub",           "Accessories", 39.50),
    ("Contoso 27\" Monitor",        "Displays",    229.00),
    ("Contoso 4K Monitor",          "Displays",    459.00),
    ("Contoso Laptop Stand",        "Accessories", 34.00),
    ("Contoso Noise-Cancel Headset","Audio",       149.00),
    ("Contoso Webcam HD",           "Audio",       69.00),
    ("Contoso Docking Station",     "Accessories", 179.00),
    ("Contoso Ultrabook 14",        "Computers",   1199.00),
    ("Contoso Ultrabook 16",        "Computers",   1549.00),
    ("Contoso Tablet 11",           "Computers",   649.00),
]

CUSTOMERS = [
    # CustomerName, Region, Segment
    ("Northwind Traders",   "West",      "Enterprise"),
    ("Fabrikam Inc.",       "East",      "Enterprise"),
    ("Tailwind Retail",     "Central",   "SMB"),
    ("Adventure Works",     "West",      "SMB"),
    ("Wide World Importers","East",      "Enterprise"),
    ("Proseware LLC",       "South",     "SMB"),
    ("Litware Co.",         "Central",   "Startup"),
    ("Fourth Coffee",       "South",     "Startup"),
]


def build_rows(n_sales: int):
    random.seed(42)  # deterministic output

    products = [
        {"ProductID": i + 1, "ProductName": p[0], "Category": p[1], "UnitPrice": p[2]}
        for i, p in enumerate(PRODUCTS)
    ]
    customers = [
        {"CustomerID": i + 1, "CustomerName": c[0], "Region": c[1], "Segment": c[2]}
        for i, c in enumerate(CUSTOMERS)
    ]

    # Sales spread across the last ~6 months ending 2026-06-15.
    end = date(2026, 6, 15)
    start = end - timedelta(days=180)
    span = (end - start).days

    # Weight a few popular products so "top product" questions have a clear answer.
    weights = [6, 4, 3, 5, 4, 2, 4, 2, 3, 5, 3, 2]
    pid_pool = []
    for p in products:
        pid_pool += [p["ProductID"]] * weights[p["ProductID"] - 1]

    sales = []
    for sid in range(1, n_sales + 1):
        order_date = start + timedelta(days=random.randint(0, span))
        product = products[random.choice(pid_pool) - 1]
        customer = random.choice(customers)
        qty = random.randint(1, 8)
        unit = product["UnitPrice"]
        sales.append({
            "SaleID": sid,
            "OrderDate": order_date.isoformat(),
            "CustomerID": customer["CustomerID"],
            "ProductID": product["ProductID"],
            "Quantity": qty,
            "UnitPrice": f"{unit:.2f}",
            "TotalAmount": f"{unit * qty:.2f}",
        })
    sales.sort(key=lambda r: (r["OrderDate"], r["SaleID"]))
    return products, customers, sales


def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"  wrote {len(rows):>4} rows -> {os.path.relpath(path, HERE)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=300, help="number of sales rows")
    ap.add_argument("--out", default=HERE, help="output directory")
    args = ap.parse_args()

    products, customers, sales = build_rows(args.rows)
    os.makedirs(args.out, exist_ok=True)

    print("Generating Contoso retail demo data:")
    write_csv(os.path.join(args.out, "products.csv"),
              ["ProductID", "ProductName", "Category", "UnitPrice"], products)
    write_csv(os.path.join(args.out, "customers.csv"),
              ["CustomerID", "CustomerName", "Region", "Segment"], customers)
    write_csv(os.path.join(args.out, "sales.csv"),
              ["SaleID", "OrderDate", "CustomerID", "ProductID",
               "Quantity", "UnitPrice", "TotalAmount"], sales)

    total = sum(float(r["TotalAmount"]) for r in sales)
    print(f"Done. {len(products)} products, {len(customers)} customers, "
          f"{len(sales)} sales, total revenue ${total:,.2f}")


if __name__ == "__main__":
    main()
