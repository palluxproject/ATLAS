# ATLAS — Global Economic Intelligence Platform

ATLAS is a global economic intelligence platform designed to explore, analyse and simulate economic conditions across countries using real-world economic data.

The platform uses World Bank data, statistical analysis and regression-based scenario modelling to help users understand economic indicators and explore the potential effects of commodity price changes.

The planned frontend will feature an interactive 2D world map where users can select countries and explore their economic indicators.

---

## 1. Project Objectives

The main objectives of ATLAS are:

- Retrieve real-world economic data from the World Bank API.
- Explore economic indicators across multiple countries.
- Compare countries using economic indicators.
- Analyse historical economic trends.
- Study relationships between crude oil prices and macroeconomic indicators.
- Simulate potential economic impacts of crude oil price changes.
- Evaluate the performance and limitations of the statistical models.
- Provide an interactive geographical interface for economic exploration.

---

## 2. Technology Stack

### Backend

- Python
- FastAPI
- SQLite
- PyJWT (access tokens)
- python-dotenv
- Pandas
- NumPy
- Requests
- Scikit-learn is not currently required for the existing regression implementation.

### Data Source

- World Bank Open Data API
- World Bank Pink Sheet crude oil price dataset

### Frontend

- HTML
- CSS
- JavaScript
- Chart.js
- D3 for the interactive 2D world map

---

## 3. Current Project Structure

```text
ATLAS/
├── app/
│   ├── analysis/
│   │   ├── crude_oil_analysis.py
│   │   ├── economic_analysis.py
│   │   └── scenario_model.py
│   ├── api/
│   │   └── routes.py
│   ├── services/
│   │   └── world_bank.py
│   ├── auth.py
│   ├── countries.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   └── security.py
├── data/
├── tests/
│   └── test_backend.py
├── atlas.db
├── requirements.txt
├── .env
├── .env.example
├── .gitignore
└── README.md
```

The frontend lives in `frontend/` and is served by FastAPI.

---

## 4. Backend Features Completed

### 4.1 World Bank API Integration

File: `app/services/world_bank.py`

ATLAS retrieves economic data through the World Bank API.

Currently supported indicators:

| Indicator | Description |
|---|---|
| GDP | Gross Domestic Product |
| GDP Growth | Annual GDP growth |
| Inflation | Consumer price inflation |
| Unemployment | Unemployment rate |
| Population | Total population |
| Government Debt | Government debt as percentage of GDP |
| Current Account | Current account balance as percentage of GDP |

Supported countries:

- India (IND)
- United States (USA)
- China (CHN)
- Japan (JPN)
- Germany (DEU)

### 4.2 SQLite Database

Files:
- `app/database.py`
- `app/models.py`

SQLite is used to store economic data retrieved from the World Bank API.

Implemented functionality:

- Database connection.
- Economic data table creation.
- Saving economic indicator data.
- Retrieving stored data.
- Caching indicator responses to reduce repeated API requests.

### 4.3 Economic Analysis

File: `app/analysis/economic_analysis.py`

Implemented analysis includes:

- GDP comparison.
- Country GDP ranking.
- GDP gap analysis.
- Economic indicator comparison.
- Historical economic dataset preparation.
- Crude oil and economic indicator relationship analysis.
- Oil sensitivity regression.
- Model performance evaluation.

The historical dataset covers the period 2000–2024 for the supported countries.

The current change-based regression dataset contains approximately 24 annual observations per country.

### 4.4 Crude Oil Analysis

File: `app/analysis/crude_oil_analysis.py`

Uses annual crude oil price data from the World Bank Pink Sheet dataset.

The analysis combines oil price movements with economic indicators to explore their statistical relationships.

### 4.5 Scenario Simulation

File: `app/analysis/scenario_model.py`

The existing simulation model estimates the potential relationship between crude oil price changes and:

- Inflation changes.
- GDP growth changes.
- Current account changes.

The model uses country-specific regression sensitivity coefficients.

Important: These results are exploratory statistical estimates, not guaranteed forecasts or proof of causation. The estimated impacts concern changes in year-to-year indicator movements, not necessarily changes in the absolute indicator levels.

### 4.6 Authentication

Files: `app/auth.py`, `app/security.py`

- Users register and log in with email and password.
- Passwords are hashed with scrypt and a random salt.
- Login returns a JWT access token, valid for 60 minutes by default.
- Logout revokes the token that was used.
- Every endpoint except register and login requires a token.

### 4.7 Model Performance Evaluation

The backend includes a train/test evaluation function.

The model uses:

- Training observations through 2019.
- Testing observations from 2020 onward.
- Mean Absolute Error (MAE).
- Root Mean Squared Error (RMSE).
- Out-of-sample R².

The test dataset is small, so results must be interpreted cautiously. Negative R² values indicate that the model performs worse than predicting the test-set mean.

---

## 5. API Endpoints

All endpoints except `/auth/register` and `/auth/login` require `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Create an account |
| POST | `/auth/login` | Get an access token |
| GET | `/auth/me` | Current user |
| POST | `/auth/logout` | Revoke the current token |
| GET | `/` | API welcome information |
| GET | `/health` | API health check |
| GET | `/countries` | Supported countries |
| GET | `/countries/{country_code}` | All indicators for a country (optional `year`) |
| GET | `/economic-data/{country_code}` | GDP data |
| GET | `/economic-data/{country_code}/{indicator_name}` | A selected indicator |
| GET | `/economic-data/{country_code}/{indicator_name}/history` | History (`start_year`, `end_year`) |
| GET | `/economic-data/gdp/comparison` | Compare GDP |
| GET | `/analysis/gdp/ranking` | Rank countries by GDP |
| GET | `/analysis/gdp/gap` | GDP gap |
| GET | `/analysis/indicator/{indicator_name}` | Compare an indicator |
| GET | `/analysis/model-performance` | Model evaluation results |
| POST | `/simulations` | Run and save a crude oil simulation |
| GET | `/simulations` | List your saved simulations |
| GET | `/simulations/{simulation_id}` | One saved simulation |
| DELETE | `/simulations/{simulation_id}` | Delete a saved simulation |

Missing values are never filled in: they are returned as unavailable, listed under `unavailable` or `missing_years`, or answered with 404. A World Bank outage returns 502.

---

## 6. Running the Backend

In PowerShell, from the project folder:

```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "import secrets; print(secrets.token_hex(32))"
```

Put the printed value in `.env`:

```text
ATLAS_JWT_SECRET=paste-the-value-here
ATLAS_TOKEN_EXPIRE_MINUTES=60
```

The old `ATLAS_API_TOKEN` line is no longer used and can be deleted. Then start the server:

```powershell
python -m uvicorn app.main:app --reload
```

The web interface is at `http://127.0.0.1:8000/app/`. It serves its own copies of D3, TopoJSON, Chart.js, flag icons and the IBM Plex Sans font from `frontend/vendor/`. Map boundaries are from Natural Earth (India point of view).

For the API docs, open `http://127.0.0.1:8000/docs`, register, log in, then paste the `access_token` into **Authorize**.

Run the tests (offline, uses a temporary database):

```powershell
pip install httpx
python -m unittest discover -s tests -v
```

Never commit `.env`, tokens or other secrets to GitHub.

---

# 7. Known Limitations

- No login rate limiting, password reset or email verification.
- History, country and simulation requests call the World Bank each time, so they can be slow.

---

# 8. Final Frontend Vision

## ATLAS — Interactive World Economic Intelligence

The final frontend will use an interactive 2D world map as its primary workspace.

### Main Interface

- Dark visual appearance.
- Teal accent colour.
- Interactive world map.
- Hoverable and clickable countries.
- Country search.
- Zoom and pan controls.
- Economic indicator colour legends.

### Country Intelligence Panel

When a user clicks a country, a panel slides in from the side.

It displays:

- Country name and flag.
- GDP.
- GDP growth.
- Inflation.
- Unemployment.
- Population.
- Government debt.
- Current account.
- Historical indicator charts.

All available economic values will be fetched from the FastAPI backend.

### Country Comparison

Users can select multiple countries on the map and compare economic indicators.

### Scenario Simulator

Users can:

1. Select crude oil.
2. Enter a percentage price change.
3. Select countries from the map.
4. Run the simulation.
5. View estimated economic impacts.
6. Save and revisit simulation results.

### Saved Simulations

Logged-in users will be able to view their own previous simulations.

### Model Performance

Display:

- MAE.
- RMSE.
- R².
- Training and testing observation counts.

---

# 9. Final Development Roadmap

The remaining work will follow this order:

| Order | Task | Status |
|---|---|---|
| 1 | Existing economic backend | Completed |
| 2 | Existing API authentication | Replaced by item 4 |
| 3 | Existing model evaluation | Completed |
| 4 | Individual user authentication | Completed |
| 5 | Persistent simulation history | Completed |
| 6 | Historical indicator API | Completed |
| 7 | Country intelligence API | Completed |
| 8 | Final backend testing | Tested offline; live World Bank run pending |
| 9 | Interactive 2D world map frontend | Completed (first version) |
| 10 | Country detail panels and charts | Completed (first version) |
| 11 | Comparison and simulation interface | Completed (first version) |
| 12 | Final integration and testing | Pending |

---

## 10. Development Principles

The following principles will be maintained throughout development:

1. Keep FastAPI as the backend framework.
2. Continue using SQLite with Python's built-in `sqlite3`.
3. Avoid unnecessary frameworks and dependencies.
4. Preserve existing economic analysis functionality.
5. Use real economic data wherever available.
6. Clearly identify unavailable data.
7. Never present exploratory regression results as guaranteed forecasts.
8. Protect user accounts and simulation history.
9. Keep backend and frontend responsibilities separate.
10. Maintain clear documentation and a reproducible setup.

---

## Project Status

The backend now has user accounts, saved simulation history, historical data and country endpoints. It is tested against stand-in data; a run against the live World Bank API is still needed.

A first version of the interactive 2D world map frontend is in place.

**The goal is to transform ATLAS from an economic data API into an interactive global economic intelligence platform.**
