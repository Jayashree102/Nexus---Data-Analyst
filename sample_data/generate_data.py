"""
Generate a realistic synthetic e-commerce dataset.
Run this script directly to regenerate the CSV, or import
generate_sample_data() to get the DataFrame programmatically.

Columns produced:
  order_id, order_date, customer_id, customer_name, region,
  category, product_name, quantity, unit_price, total_sales,
  revenue_gross, revenue_net, profit, discount, shipping_cost,
  payment_method

Note: revenue_gross and revenue_net are intentionally similar names
to support testing the ambiguity-resolution feature.
"""

import pandas as pd
import random
import os
from datetime import datetime, timedelta

def generate_sample_data():
    """
    Generate ~500 rows of synthetic e-commerce order data.
    Returns a pandas DataFrame.
    """
    random.seed(42)

    # Reference lists for generating realistic data
    regions = ['North', 'South', 'East', 'West']
    categories = ['Electronics', 'Clothing', 'Home & Kitchen', 'Books', 'Sports']

    products = {
        'Electronics': ['Wireless Mouse', 'USB-C Hub', 'Bluetooth Speaker',
                        'Webcam HD', 'Portable Charger', 'LED Monitor'],
        'Clothing': ['Cotton T-Shirt', 'Denim Jacket', 'Running Shoes',
                     'Winter Scarf', 'Casual Shorts', 'Wool Sweater'],
        'Home & Kitchen': ['Coffee Maker', 'Blender Pro', 'Air Purifier',
                           'Cast Iron Pan', 'Knife Set', 'Toaster Oven'],
        'Books': ['Python Crash Course', 'Data Science Handbook', 'Design Patterns',
                  'AI Fundamentals', 'Statistics 101', 'Machine Learning Guide'],
        'Sports': ['Yoga Mat', 'Resistance Bands', 'Dumbell Set',
                   'Jump Rope', 'Foam Roller', 'Water Bottle']
    }

    payment_methods = ['Credit Card', 'Debit Card', 'UPI', 'Net Banking', 'Cash on Delivery']

    first_names = ['Aarav', 'Vivaan', 'Aditya', 'Sai', 'Arjun',
                   'Diya', 'Ananya', 'Priya', 'Meera', 'Kavya',
                   'Rohan', 'Ishaan', 'Neha', 'Ravi', 'Pooja',
                   'Vikram', 'Sneha', 'Raj', 'Simran', 'Karthik']
    last_names = ['Sharma', 'Patel', 'Kumar', 'Singh', 'Reddy',
                  'Gupta', 'Nair', 'Iyer', 'Das', 'Joshi',
                  'Mehta', 'Verma', 'Chopra', 'Rao', 'Pillai']

    # Generate date range: 18 months of orders
    start_date = datetime(2024, 1, 1)
    end_date = datetime(2025, 6, 30)
    date_range_days = (end_date - start_date).days

    rows = []
    num_rows = 500

    for i in range(num_rows):
        order_id = f'ORD-{10001 + i}'

        # Random date with slight seasonal weighting (more orders in Q4)
        day_offset = random.randint(0, date_range_days)
        order_date = start_date + timedelta(days=day_offset)
        # Boost Q4 probability
        if order_date.month in [10, 11, 12]:
            if random.random() < 0.3:
                order_date = start_date + timedelta(days=random.randint(0, date_range_days))

        customer_id = f'CUST-{random.randint(1001, 1100)}'
        customer_name = f'{random.choice(first_names)} {random.choice(last_names)}'

        # Region with slight imbalance (North is larger market)
        region_weights = [0.35, 0.25, 0.22, 0.18]
        region = random.choices(regions, weights=region_weights, k=1)[0]

        category = random.choice(categories)
        product_name = random.choice(products[category])

        quantity = random.randint(1, 8)

        # Price depends on category
        price_ranges = {
            'Electronics': (15, 250),
            'Clothing': (10, 80),
            'Home & Kitchen': (20, 180),
            'Books': (8, 45),
            'Sports': (10, 90)
        }
        low, high = price_ranges[category]
        unit_price = round(random.uniform(low, high), 2)

        total_sales = round(unit_price * quantity, 2)

        # Discount: 0-30%, more likely for some categories
        discount_pct = random.choices(
            [0, 5, 10, 15, 20, 25, 30],
            weights=[30, 20, 20, 12, 10, 5, 3],
            k=1
        )[0]
        discount = round(total_sales * discount_pct / 100, 2)

        # Revenue gross is total_sales, revenue net is after discount
        # These two similar column names support ambiguity testing
        revenue_gross = total_sales
        revenue_net = round(total_sales - discount, 2)

        shipping_cost = round(random.uniform(3, 25), 2)
        profit = round(revenue_net - (unit_price * quantity * random.uniform(0.4, 0.7)) - shipping_cost, 2)

        payment_method = random.choice(payment_methods)

        rows.append({
            'order_id': order_id,
            'order_date': order_date.strftime('%Y-%m-%d'),
            'customer_id': customer_id,
            'customer_name': customer_name,
            'region': region,
            'category': category,
            'product_name': product_name,
            'quantity': quantity,
            'unit_price': unit_price,
            'total_sales': total_sales,
            'revenue_gross': revenue_gross,
            'revenue_net': revenue_net,
            'profit': profit,
            'discount': discount,
            'shipping_cost': shipping_cost,
            'payment_method': payment_method
        })

    df = pd.DataFrame(rows)
    return df


if __name__ == '__main__':
    df = generate_sample_data()
    out_dir = os.path.join(os.path.dirname(__file__))
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'ecommerce_sample.csv')
    df.to_csv(out_path, index=False)
    print(f'Generated {len(df)} rows -> {out_path}')
    print(f'Columns: {list(df.columns)}')
    print(df.head())
