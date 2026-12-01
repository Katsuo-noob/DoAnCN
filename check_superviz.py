import pandas as pd

df = pd.read_csv("dataset/raw/dataset.csv", nrows=5)
print("=== COLUMNS ===")
print(df.columns.tolist())
print()
print("=== 5 DÒNG ĐẦU ===")
print(df.head())
print()
print("=== DTYPES ===")
print(df.dtypes)