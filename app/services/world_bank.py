import requests
from app.database import get_connection
from app.models import get_economic_data, save_economic_data


BASE_URL = "https://api.worldbank.org/v2"

INDICATORS = {
    "gdp": "NY.GDP.MKTP.CD",
    "gdp_growth": "NY.GDP.MKTP.KD.ZG",
    "inflation": "FP.CPI.TOTL.ZG",
    "unemployment": "SL.UEM.TOTL.ZS",
    "population": "SP.POP.TOTL",
    "government_debt": "GC.DOD.TOTL.GD.ZS",
    "current_account": "BN.CAB.XOKA.GD.ZS"
}

UNITS = {
    "gdp": "Current US$",
    "gdp_growth": "%",
    "inflation": "%",
    "unemployment": "%",
    "population": "People",
    "government_debt": "% of GDP",
    "current_account": "% of GDP"
}


def get_gdp(country_code, year):
    url = f"{BASE_URL}/country/{country_code}/indicator/NY.GDP.MKTP.CD"

    params = {
        "format": "json",
        "date": year
    }

    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()

    data = response.json()

    if len(data) < 2 or not data[1]:
        return None

    result = data[1][0]

    return {
        "country": result["country"]["value"],
        "country_code": result["countryiso3code"],
        "indicator": result["indicator"]["value"],
        "year": int(result["date"]),
        "gdp": result["value"],
        "unit": "Current US$"
    }

def get_indicator(country_code, indicator_name, year):
    indicator_code = INDICATORS.get(indicator_name)

    if indicator_code is None:
        return None

    url = f"{BASE_URL}/country/{country_code}/indicator/{indicator_code}"

    params = {
        "format": "json",
        "date": year
    }

    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()

    data = response.json()

    if len(data) < 2 or not data[1]:
        return None

    result = data[1][0]

    return {
        "country": result["country"]["value"],
        "country_code": result["countryiso3code"],
        "indicator": result["indicator"]["value"],
        "indicator_name": indicator_name,
        "year": int(result["date"]),
        "value": result["value"]
    }

def compare_gdp(year):
    countries = ["IND", "USA", "CHN", "JPN", "DEU"]
    results = []

    for code in countries:
        data = get_gdp(code, year)

        if data is not None:
            results.append(data)
        else:
            results.append({
                "country_code": code,
                "message": "GDP data not available"
            })

    return results

def get_indicator_cached(country_code, indicator_name, year):
    """Return one indicator value, or None if the World Bank has none."""
    conn = get_connection()

    stored_data = get_economic_data(
        conn, country_code, indicator_name, year
    )

    conn.close()

    # Older databases may hold empty rows; ask the World Bank again for those.
    if stored_data is not None and stored_data["value"] is not None:
        value = stored_data["value"]
    else:
        data = get_indicator(country_code, indicator_name, year)

        if data is None or data["value"] is None:
            return None

        value = data["value"]

        conn = get_connection()

        save_economic_data(
            conn,
            country_code,
            indicator_name,
            year,
            value,
            UNITS[indicator_name]
        )

        conn.close()

    return {
        "country_code": country_code,
        "indicator_name": indicator_name,
        "year": year,
        "value": value,
        "unit": UNITS[indicator_name],
        "source": "World Bank"
    }


def get_historical_indicator(country_code, indicator_name, start_year=2000, end_year=2024):
    indicator_code = INDICATORS.get(indicator_name)

    if indicator_code is None:
        return []

    url = f"{BASE_URL}/country/{country_code}/indicator/{indicator_code}"

    params = {
        "format": "json",
        "date": f"{start_year}:{end_year}",
        "per_page": 200
    }

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()

    data = response.json()

    if len(data) < 2 or not data[1]:
        return []

    results = []
    conn = get_connection()

    try:
        for item in data[1]:
            if item["value"] is None:
                continue

            year = int(item["date"])
            value = item["value"]

            save_economic_data(
                conn,
                country_code,
                indicator_name,
                year,
                value,
                UNITS[indicator_name]
            )

            results.append({
                "country_code": country_code,
                "indicator": indicator_name,
                "year": year,
                "value": value
            })

    finally:
        conn.close()

    # The World Bank returns newest first; callers expect chronological order.
    results.sort(key=lambda item: item["year"])

    return results
