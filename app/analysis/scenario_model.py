from app.analysis.economic_analysis import evaluate_oil_sensitivity

def calculate_scenario(percentage_change, countries):
    sensitivity = evaluate_oil_sensitivity()

    results = {}

    indicators = {
        "inflation_change": "Inflation",
        "gdp_growth_change": "GDP growth",
        "current_account_change": "Current account"
    }

    for country in countries:
        if country not in sensitivity:
            raise ValueError(f"Invalid country: {country}")

        results[country] = {}

        for key, name in indicators.items():
            model = sensitivity[country][key]

            impact = model["slope"] * percentage_change

            r_squared = model["r_squared"]

            if r_squared >= 0.5:
                reliability = "Moderate fit"
            elif r_squared >= 0.25:
                reliability = "Weak fit"
            else:
                reliability = "Very weak fit"

            results[country][name] = {
                "estimated_impact": round(impact, 4),
                "sensitivity_coefficient": model["slope"],
                "r_squared": r_squared,
                "reliability": reliability,
                "observations": model["observations"]
            }
    return results