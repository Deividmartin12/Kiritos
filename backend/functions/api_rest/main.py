"""API REST (FastAPI) detras de API Gateway. El handler de Lambda es `main.handler`."""
from fastapi import FastAPI
from mangum import Mangum

from functions.api_rest.routers import admin, ciudadano, lugares, operadores, publico

app = FastAPI(title="API de incidencias")
app.include_router(publico.router)
app.include_router(ciudadano.router)
app.include_router(lugares.router)
app.include_router(admin.router)
app.include_router(operadores.router)

handler = Mangum(app, lifespan="off")
