"""Benchmark host app for #231: Atlas Python over the OSM corpus, served by uvicorn.

ATLAS_DATABASE_URL=postgresql://... uvicorn benchmarks.python_app:app --workers 1
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from atlas import Atlas
from atlas.layers.models import LayerServices

LAYERS = ("osm.points", "osm.lines", "osm.polygons")
geo = Atlas(os.environ["ATLAS_DATABASE_URL"])  # defaults: pool max 10, limit 1000/10000


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with geo.lifespan(app):
        for source in LAYERS:
            await geo.register_layer(source, services=LayerServices(mvt=True))
        yield


app = FastAPI(lifespan=lifespan)
app.include_router(geo.router)
