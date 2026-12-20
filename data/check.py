import os
import pandas as pd

folder = r"C:\Users\PC\Downloads\orims-starter\orims\data"

for file in os.listdir(folder):
    path = os.path.join(folder, file)

    if file.endswith(".csv"):
        df = pd.read_csv(path, nrows=0)
    elif file.endswith((".xlsx", ".xls")):
        df = pd.read_excel(path, nrows=0)
    else:
        continue

    print(f"\nFile title: {file}")
    print("Columns:", list(df.columns))