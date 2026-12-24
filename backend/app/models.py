from datetime import date, datetime
from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    trips: Mapped[list['Trip']] = relationship(back_populates='owner', cascade='all, delete-orphan')

class Trip(Base):
    __tablename__ = 'trips'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    title: Mapped[str] = mapped_column(String(180))
    origin: Mapped[str] = mapped_column(String(180), default='')
    destination: Mapped[str] = mapped_column(String(180))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    travelers: Mapped[int] = mapped_column(Integer, default=1)
    budget: Mapped[float] = mapped_column(Float, default=0)
    travel_type: Mapped[str] = mapped_column(String(40), default='solo')
    preferences: Mapped[str] = mapped_column(Text, default='')
    transport_preference: Mapped[str] = mapped_column(String(60), default='Flexible')
    accommodation_preference: Mapped[str] = mapped_column(String(60), default='Flexible')
    outbound_duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    return_duration_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    outbound_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    return_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    itinerary: Mapped[str] = mapped_column(Text, default='[]')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    owner: Mapped[User] = relationship(back_populates='trips')
    expenses: Mapped[list['Expense']] = relationship(cascade='all, delete-orphan')

class Expense(Base):
    __tablename__ = 'expenses'
    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey('trips.id', ondelete='CASCADE'), index=True)
    category: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(180))
    amount: Mapped[float] = mapped_column(Float)
    spent_on: Mapped[date] = mapped_column(Date, default=date.today)

class ChatSession(Base):
    __tablename__ = 'chat_sessions'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    title: Mapped[str] = mapped_column(String(160), default='Travel chat')
    messages: Mapped[list['ChatMessage']] = relationship(back_populates='session', cascade='all, delete-orphan', order_by='ChatMessage.id')

class ChatMessage(Base):
    __tablename__ = 'chat_messages'
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey('chat_sessions.id', ondelete='CASCADE'), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    session: Mapped[ChatSession] = relationship(back_populates='messages')
