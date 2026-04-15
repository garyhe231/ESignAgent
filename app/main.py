from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.database import create_tables
from app.routers import envelopes, sign

app = FastAPI(title="ESignAgent")

app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(envelopes.router)
app.include_router(sign.router)


@app.on_event("startup")
def on_startup():
    create_tables()
