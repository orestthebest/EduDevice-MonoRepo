"""Raeume (V4.14): Verwaltung, freie Raeume fuer den Stundenplan-Dialog, Raumbelegung pro Woche.
Vorher stand der Raum als Freitext in timetable.room - jetzt verweist timetable.room_id auf rooms.id,
ein neuer Name erscheint damit sofort im ganzen Stundenplan."""

import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models as m
from app.core.database import get_db
from app.core.security import require_roles
from app.routers.timetable import week_out, week_query
from app.schemas import RoomAvailabilityOut, RoomIn, RoomOut, WeekOut
from app.services import timetable as tt

router = APIRouter(prefix="/rooms", tags=["Raeume"])


def natural(name: str):
    """K2 vor K10 (wie im Frontend: localeCompare mit numeric)."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def room_or_404(db: Session, room_id: int) -> m.Room:
    room = db.get(m.Room, room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return room


def check_name_free(db: Session, name: str, own_id: int | None = None) -> None:
    q = db.query(m.Room).filter(func.lower(m.Room.name) == name.lower())
    if own_id is not None:
        q = q.filter(m.Room.id != own_id)
    if q.first():
        raise HTTPException(status_code=409, detail=f"Room {name} already exists")


def room_out(r: m.Room) -> RoomOut:
    return RoomOut(id=r.id, name=r.name, capacity=r.capacity)


@router.get("", response_model=list[RoomOut])
def list_rooms(db: Session = Depends(get_db), current: m.User = Depends(require_roles("admin"))):
    return [room_out(r) for r in sorted(db.query(m.Room).all(), key=lambda r: natural(r.name))]


@router.post("", response_model=RoomOut, status_code=201)
def create_room(data: RoomIn, db: Session = Depends(get_db), current: m.User = Depends(require_roles("admin"))):
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Invalid room name")
    check_name_free(db, name)
    room = m.Room(name=name, capacity=data.capacity)
    db.add(room)
    db.commit()
    return room_out(room)


@router.get("/availability", response_model=list[RoomAvailabilityOut])
def availability(weekday: Literal["Mo", "Di", "Mi", "Do", "Fr"], period_from: int = Query(ge=1, le=11),
                 period_to: int = Query(ge=1, le=11), ignore: str = "", db: Session = Depends(get_db),
                 current: m.User = Depends(require_roles("admin"))):
    """Alle Raeume, belegte mit taken_by = Klassenname (fuer das Dropdown im Stundenplan-Dialog).
    ignore = Komma-Liste von timetable-IDs, die nicht zaehlen (der Block, der gerade bearbeitet wird)."""
    if period_to < period_from:
        raise HTTPException(status_code=422, detail="period_to must not be before period_from")
    try:
        ignored = {int(x) for x in ignore.split(",") if x.strip()}
    except ValueError:
        raise HTTPException(status_code=422, detail="ignore must be a list of ids")
    taken = tt.rooms_taken(db, weekday, list(range(period_from, period_to + 1)), date.today(), ignored)
    return [RoomAvailabilityOut(id=r.id, name=r.name, capacity=r.capacity, taken_by=taken.get(r.id))
            for r in sorted(db.query(m.Room).all(), key=lambda r: natural(r.name))]


@router.put("/{room_id}", response_model=RoomOut)
def update_room(room_id: int, data: RoomIn, db: Session = Depends(get_db),
                current: m.User = Depends(require_roles("admin"))):
    """Umbenennen / Plaetze aendern. Der Stundenplan zeigt den neuen Namen sofort (room_id)."""
    room = room_or_404(db, room_id)
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Invalid room name")
    check_name_free(db, name, room.id)
    room.name, room.capacity = name, data.capacity
    db.commit()
    return room_out(room)


@router.delete("/{room_id}", status_code=204)
def delete_room(room_id: int, db: Session = Depends(get_db), current: m.User = Depends(require_roles("admin"))):
    """409, solange der Raum im Stundenplan steht (auch in beendeten Eintraegen - die Geschichte bleibt)."""
    room = room_or_404(db, room_id)
    if db.query(m.TimetableEntry.id).filter(m.TimetableEntry.room_id == room.id).first():
        raise HTTPException(status_code=409, detail=f"Room {room.name} is still used in the timetable")
    db.delete(room)
    db.commit()
    return Response(status_code=204)


@router.get("/{room_id}/week", response_model=WeekOut)
def room_week(room_id: int, date: date, db: Session = Depends(get_db),
              current: m.User = Depends(require_roles("lehrkraft", "admin"))):
    """Raumbelegung einer Woche, gleiche Form wie GET /timetable/week."""
    room_or_404(db, room_id)
    monday, friday, q = week_query(db, date)
    return week_out(db, monday, friday, q.filter(m.TimetableEntry.room_id == room_id))
