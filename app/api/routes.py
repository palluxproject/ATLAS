from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from app.countries import COUNTRIES
from app.database import get_connection
from app.models import (
    delete_simulation,
    get_simulation,
    list_simulations,
    save_simulation
)
from app.schemas import SimulationRequest
from app.security import get_current_user
from app.services.world_bank import (
    INDICATORS,
    UNITS,
    get_gdp,
    get_historical_indicator,
    get_indicator_cached
)
from app.analysis.economic_analysis import (
    rank_countries_by_gdp,
    get_gdp_gap,
    compare_indicator_dataframe,
    compare_gdp_dataframe,
    evaluate_model_performance
)
from app.analysis.scenario_model import calculate_scenario

# Every route on this router requires a logged-in user.
router = APIRouter(dependencies=[Depends(get_current_user)])


def require_country(country_code):
    code = country_code.upper()

    if code not in COUNTRIES:
        raise HTTPException(status_code=404, detail="Country not found")

    return code


def require_indicator(indicator_name):
    name = indicator_name.lower()

    if name not in INDICATORS:
        raise HTTPException(status_code=400, detail="Unsupported economic indicator")

    return name


def unavailable_countries(df):
    found = set(df["country_code"]) if not df.empty else set()
    return [code for code in COUNTRIES if code not in found]


@router.get("/")
def home():
    return {
        "message": "Welcome to ATLAS",
        "project": "Global Economic Intelligence Platform",
        "status": "Running"
    }


@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "ATLAS API"
    }


@router.get("/countries")
def get_countries():
    return {
        "countries": [
            {"name": name, "code": code}
            for code, name in COUNTRIES.items()
        ]
    }


@router.get("/countries/{country_code}")
def get_country(country_code: str, year: int | None = None):
    """
    All indicators for one country. With `year`, values are for that year only.
    Without it, each indicator shows its latest available value and its year.
    """
    code = require_country(country_code)
    indicators = {}

    for name in INDICATORS:
        if year is None:
            history = get_historical_indicator(code, name, 2000, date.today().year)
            data = history[-1] if history else None
        else:
            data = get_indicator_cached(code, name, year)

        indicators[name] = {
            "value": data["value"] if data else None,
            "year": data["year"] if data else year,
            "unit": UNITS[name],
            "available": data is not None
        }

    return {
        "country_code": code,
        "country_name": COUNTRIES[code],
        "source": "World Bank",
        "indicators": indicators
    }


@router.get("/economic-data/gdp/comparison")
def gdp_comparison(year: int = 2024):
    df = compare_gdp_dataframe(year)

    if df.empty:
        raise HTTPException(status_code=404, detail="GDP data not available")

    return {
        "indicator": "GDP (current US$)",
        "year": year,
        "results": df[["country_code", "value"]].to_dict(orient="records"),
        "unavailable": unavailable_countries(df)
    }


@router.get("/economic-data/{country_code}")
def get_economic_data(country_code: str, year: int = 2024):
    data = get_gdp(require_country(country_code), year)

    if data is None:
        return {"message": "GDP data not available"}

    return data


@router.get("/economic-data/{country_code}/{indicator_name}")
def economic_data_by_indicator(country_code: str, indicator_name: str, year: int = 2024):
    data = get_indicator_cached(
        require_country(country_code),
        require_indicator(indicator_name),
        year
    )

    if data is None:
        raise HTTPException(
            status_code=404,
            detail="Economic data not available for this country and year"
        )

    return data


@router.get("/economic-data/{country_code}/{indicator_name}/history")
def indicator_history(
    country_code: str,
    indicator_name: str,
    start_year: int = 2000,
    end_year: int = 2024
):
    code = require_country(country_code)
    name = require_indicator(indicator_name)

    if not 1960 <= start_year <= end_year <= 2100:
        raise HTTPException(
            status_code=400,
            detail="Years must satisfy 1960 <= start_year <= end_year <= 2100"
        )

    history = get_historical_indicator(code, name, start_year, end_year)
    found = {item["year"] for item in history}

    return {
        "country_code": code,
        "country_name": COUNTRIES[code],
        "indicator": name,
        "unit": UNITS[name],
        "start_year": start_year,
        "end_year": end_year,
        "data": [
            {"year": item["year"], "value": item["value"]}
            for item in history
        ],
        "missing_years": [
            year for year in range(start_year, end_year + 1)
            if year not in found
        ]
    }


@router.get("/analysis/gdp/ranking")
def gdp_ranking(year: int = 2024):
    df = rank_countries_by_gdp(year)

    if df.empty:
        raise HTTPException(status_code=404, detail="GDP data not available")

    return {
        "year": year,
        "ranking": df[["country", "country_code", "gdp"]].to_dict(orient="records")
    }


@router.get("/analysis/gdp/gap")
def gdp_gap(year: int = 2024):
    data = get_gdp_gap(year)

    if data is None:
        raise HTTPException(
            status_code=404,
            detail="Not enough GDP data to calculate the gap"
        )

    return data


@router.get("/analysis/indicator/{indicator_name}")
def indicator_comparison(indicator_name: str, year: int = 2024):
    indicator_name = require_indicator(indicator_name)
    df = compare_indicator_dataframe(indicator_name, year)

    if df.empty:
        raise HTTPException(status_code=404, detail="Indicator data not available")

    return {
        "indicator": indicator_name,
        "year": year,
        "results": df[["country", "country_code", "value"]].to_dict(orient="records"),
        "unavailable": unavailable_countries(df)
    }


@router.get("/analysis/model-performance")
def model_performance():
    return evaluate_model_performance()


@router.post("/simulations", status_code=201)
def run_simulation(
    request: SimulationRequest,
    user: dict = Depends(get_current_user)
):
    # Accept ISO3 codes ("IND") as well as names ("India").
    countries = list(dict.fromkeys(
        COUNTRIES.get(country.upper(), country)
        for country in request.countries
    ))

    invalid = [name for name in countries if name not in COUNTRIES.values()]

    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid country: {invalid[0]}")

    results = calculate_scenario(request.percentage_change, countries)

    conn = get_connection()
    simulation = save_simulation(
        conn,
        user["id"],
        request.commodity,
        request.percentage_change,
        countries,
        results
    )
    conn.close()

    return simulation


@router.get("/simulations")
def get_simulations(user: dict = Depends(get_current_user)):
    conn = get_connection()
    simulations = list_simulations(conn, user["id"])
    conn.close()

    return {"simulations": simulations}


@router.get("/simulations/{simulation_id}")
def get_saved_simulation(simulation_id: int, user: dict = Depends(get_current_user)):
    conn = get_connection()
    simulation = get_simulation(conn, user["id"], simulation_id)
    conn.close()

    if simulation is None:
        raise HTTPException(status_code=404, detail="Simulation not found")

    return simulation


@router.delete("/simulations/{simulation_id}", status_code=204)
def remove_simulation(simulation_id: int, user: dict = Depends(get_current_user)):
    conn = get_connection()
    deleted = delete_simulation(conn, user["id"], simulation_id)
    conn.close()

    if not deleted:
        raise HTTPException(status_code=404, detail="Simulation not found")
