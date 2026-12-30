
import pandas as pd
from app.countries import COUNTRIES
from app.services.world_bank import get_indicator_cached
from app.analysis.crude_oil_analysis import get_crude_oil_data




def compare_indicator_dataframe(indicator_name, year):
    results = []

    for code, name in COUNTRIES.items():
        data = get_indicator_cached(code, indicator_name, year)

        if data is not None:
            results.append({
                "country": name,
                "country_code": code,
                "value": data["value"]
            })

    return pd.DataFrame(results)


def compare_gdp_dataframe(year):
    return compare_indicator_dataframe("gdp", year)


def get_gdp_dataframe(year):
    df = compare_gdp_dataframe(year)
    return df.rename(columns={"value": "gdp"})


def rank_countries_by_gdp(year):
    df = get_gdp_dataframe(year)

    if df.empty:
        return df

    df = df.dropna(subset=["gdp"])
    df = df.sort_values(by="gdp", ascending=False)
    df = df.reset_index(drop=True)

    return df


def get_gdp_gap(year):
    df = rank_countries_by_gdp(year)

    if len(df) < 2:
        return None

    highest = df.iloc[0]
    lowest = df.iloc[-1]

    gap = highest["gdp"] - lowest["gdp"]

    return {
        "year": year,
        "highest_gdp_country": highest["country"],
        "highest_gdp": highest["gdp"],
        "lowest_gdp_country": lowest["country"],
        "lowest_gdp": lowest["gdp"],
        "gdp_gap": gap
    }


from app.services.world_bank import get_historical_indicator


def collect_historical_data():
    indicators = [
        "inflation",
        "gdp_growth",
        "current_account"
    ]

    results = []

    for code, name in COUNTRIES.items():
        for indicator in indicators:
            data = get_historical_indicator(
                code,
                indicator,
                2000,
                2024
            )

            for item in data:
                item["country"] = name
                results.append(item)

    df = pd.DataFrame(results)

    return df

def prepare_model_dataset():
    df = collect_historical_data()

    # Convert indicators into separate columns
    df = df.pivot(
        index=["country_code", "country", "year"],
        columns="indicator",
        values="value"
    ).reset_index()

    df.columns.name = None

    # Load crude oil prices
    oil_df = get_crude_oil_data()

    oil_df = oil_df[
        ["year", "price", "percentage_change"]
    ]

    oil_df = oil_df.rename(columns={
        "price": "oil_price",
        "percentage_change": "oil_price_change"
    })

    # Combine economic and oil data
    final_df = df.merge(
        oil_df,
        on="year",
        how="inner"
    )

    final_df = final_df.sort_values(
        ["country", "year"]
    ).reset_index(drop=True)

    return final_df


def analyze_oil_relationships():
    df = prepare_model_dataset()

    results = {}

    indicators = [
        "inflation",
        "gdp_growth",
        "current_account"
    ]

    for indicator in indicators:
        correlation = df["oil_price_change"].corr(
            df[indicator]
        )

        results[indicator] = round(
            correlation, 3
        )

    return results


def analyze_country_oil_relationships():
    df = prepare_model_dataset()

    indicators = [
        "inflation",
        "gdp_growth",
        "current_account"
    ]

    results = {}

    for country in COUNTRIES.values():
        country_df = df[df["country"] == country]

        results[country] = {}

        for indicator in indicators:
            correlation = country_df["oil_price_change"].corr(
                country_df[indicator]
            )

            results[country][indicator] = (
                round(float(correlation), 3)
                if pd.notna(correlation)
                else None
            )

    return results

def prepare_change_dataset():
    df = prepare_model_dataset()

    indicators = ["inflation", "gdp_growth", "current_account"]

    for indicator in indicators:
        df[indicator + "_change"] = (
            df.groupby("country_code")[indicator].diff()
        )

    df = df.dropna().reset_index(drop=True)

    return df
def analyze_country_oil_impact():
    df = prepare_change_dataset()

    indicators = [
        "inflation_change",
        "gdp_growth_change",
        "current_account_change"
    ]

    results = {}

    for country in COUNTRIES.values():
        country_df = df[df["country"] == country]

        results[country] = {}

        for indicator in indicators:
            correlation = country_df["oil_price_change"].corr(
                country_df[indicator]
            )

            results[country][indicator] = (
                round(float(correlation), 3)
                if pd.notna(correlation)
                else None
            )

    return results

def calculate_oil_sensitivity():
    df = prepare_change_dataset()

    indicators = [
        "inflation_change",
        "gdp_growth_change",
        "current_account_change"
    ]

    results = {}

    for country in COUNTRIES.values():
        country_df = df[df["country"] == country]

        results[country] = {}

        for indicator in indicators:
            x = country_df["oil_price_change"]
            y = country_df[indicator]

            slope = x.cov(y) / x.var()

            results[country][indicator] = round(float(slope), 4)

    return results

def evaluate_oil_sensitivity():
    df = prepare_change_dataset()

    indicators = [
        "inflation_change",
        "gdp_growth_change",
        "current_account_change"
    ]

    results = {}

    for country in COUNTRIES.values():
        country_df = df[df["country"] == country]
        results[country] = {}

        for indicator in indicators:
            data = country_df[["oil_price_change", indicator]].dropna()

            x = data["oil_price_change"]
            y = data[indicator]

            slope = x.cov(y) / x.var()
            intercept = y.mean() - slope * x.mean()
            r_squared = x.corr(y) ** 2

            results[country][indicator] = {
                "slope": round(float(slope), 4),
                "intercept": round(float(intercept), 4),
                "r_squared": round(float(r_squared), 4),
                "observations": len(data)
            }

    return results

def evaluate_model_performance():
    df = prepare_change_dataset()

    indicators = [
        "inflation_change",
        "gdp_growth_change",
        "current_account_change"
    ]

    results = {}

    for country in COUNTRIES.values():
        country_df = df[df["country"] == country]
        train_df = country_df[country_df["year"] <= 2019]
        test_df = country_df[country_df["year"] >= 2020]

        results[country] = {}

        for indicator in indicators:
            train_data = train_df[["oil_price_change", indicator]].dropna()
            test_data = test_df[["oil_price_change", indicator]].dropna()

            x_train = train_data["oil_price_change"]
            y_train = train_data[indicator]

            x_test = test_data["oil_price_change"]
            y_test = test_data[indicator]

            slope = x_train.cov(y_train) / x_train.var()
            intercept = y_train.mean() - slope * x_train.mean()

            predictions = slope * x_test + intercept

            mae = (y_test - predictions).abs().mean()
            rmse = ((y_test - predictions) ** 2).mean() ** 0.5
            ss_total = ((y_test - y_test.mean()) ** 2).sum()
            ss_residual = ((y_test - predictions) ** 2).sum()

            if ss_total == 0:
                r_squared = None
            else:
                r_squared = 1 - (ss_residual / ss_total)

            results[country][indicator] = {
                "mae": round(float(mae), 4),
                "rmse": round(float(rmse), 4),
                "r_squared": (
                    None if r_squared is None else round(float(r_squared), 4)
                ),
                "training_observations": len(train_data),
                "testing_observations": len(test_data)
            }

    return results