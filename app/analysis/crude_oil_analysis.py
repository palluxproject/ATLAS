
from pathlib import Path

import pandas as pd

OIL_DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "crude_oil_annual.csv"

def get_crude_oil_data():
    df = pd.read_csv(OIL_DATA_PATH, header=6, na_values=["..."])

    df = df[["Unnamed: 0", "Crude oil, average"]]

    df.columns = ["year", "price"]

    df = df.iloc[1:].copy()

    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    df = df.dropna()

    df["year"] = df["year"].astype(int)

    df["percentage_change"] = df["price"].pct_change() * 100

    return df.reset_index(drop=True)


if __name__ == "__main__":
    data = get_crude_oil_data()

    print(data.head())
    print("\nLatest records:")
    print(data.tail())

    print("\nTotal records:", len(data))

    print("\nHistorical percentage changes:")
    print(data[["year", "price", "percentage_change"]].tail(10))

    print("\nHistorical statistics:")

    print("Average price:", data["price"].mean())
    print("Highest price:", data["price"].max())
    print("Lowest price:", data["price"].min())

    print("Average annual change:", data["percentage_change"].mean())