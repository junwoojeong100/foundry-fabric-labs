# 25 - Load OneLake CSVs into Delta tables (run inside a Fabric notebook).
#
# In the Fabric portal: open your Lakehouse > Open notebook > New notebook,
# attach this Lakehouse as the default, paste this cell, and Run all.
# (The Lakehouse must be the notebook's default so the relative "Files/" and
#  "Tables/" paths resolve.)
#
# This reads Files/raw/*.csv (uploaded by script 20) and writes managed Delta
# tables that the Fabric Data Agent can query with NL2SQL.

from pyspark.sql.functions import col, to_date

specs = {
    "products":  {"keys": ["ProductID"]},
    "customers": {"keys": ["CustomerID"]},
    "sales":     {"keys": ["SaleID"]},
}

for table in specs:
    df = (
        spark.read
        .option("header", "true")
        .option("inferSchema", "true")
        .csv(f"Files/raw/{table}.csv")
    )
    # Normalize the date column on the fact table for clean time-based questions.
    if table == "sales" and "OrderDate" in df.columns:
        df = df.withColumn("OrderDate", to_date(col("OrderDate")))

    df.write.mode("overwrite").format("delta").saveAsTable(table)
    print(f"Loaded table '{table}': {df.count()} rows")

# Quick sanity check
display(spark.sql("""
    SELECT p.Category, ROUND(SUM(s.TotalAmount),2) AS revenue
    FROM sales s JOIN products p ON s.ProductID = p.ProductID
    GROUP BY p.Category ORDER BY revenue DESC
"""))
