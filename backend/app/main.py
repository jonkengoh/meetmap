from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import Base, engine
from app.participants.models import Participant
from app.rooms.models import Room
from app.rooms.router import router as rooms_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="MeetMap API",
    lifespan=lifespan,
)

app.include_router(rooms_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}