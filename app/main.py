from dotenv import load_dotenv
load_dotenv(override=True)

from pathlib import Path

import requests
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from app.api.routes import router
from app.auth import router as auth_router
from app.database import get_connection
from app.models import create_tables
from app.security import get_secret_key


# Fail at startup, not on the first login, if the secret is missing.
get_secret_key()

app = FastAPI(
    title="ATLAS",
    description="Global Economic Intelligence Platform",
    version="1.1.0"
)

conn = get_connection()
create_tables(conn)
conn.close()


@app.exception_handler(requests.RequestException)
def world_bank_error(request: Request, exc: requests.RequestException):
    return JSONResponse(
        status_code=502,
        content={"detail": "Could not retrieve data from the World Bank API"}
    )


app.include_router(auth_router)
app.include_router(router)

# The web interface. Its files are public; the data it requests is not.
app.mount(
    "/app",
    StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend", html=True),
    name="frontend"
)
