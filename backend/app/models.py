from datetime import date, datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    dot_number: Mapped[str | None] = mapped_column(String(20))
    mc_number: Mapped[str | None] = mapped_column(String(20))
    # Email reminders (None = default: on, sent to the owner, 30/14/7/1 days before)
    reminders_enabled: Mapped[bool | None] = mapped_column(Boolean)
    reminder_emails: Mapped[str | None] = mapped_column(Text)  # comma-separated
    reminder_days: Mapped[str | None] = mapped_column(String(50))  # e.g. "30,14,7,1"
    reminders_last_run: Mapped[date | None] = mapped_column(Date)  # day the daily reminders last went out
    reminder_email_enabled: Mapped[bool | None] = mapped_column(Boolean)  # None = on
    telegram_link_code: Mapped[str | None] = mapped_column(String(40), index=True)  # one-time "connect" code
    telegram_link_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="owner")  # owner, admin, editor, viewer
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invite(Base):
    """An invitation for someone to join a company. The link carries a random token; only its
    SHA-256 hash is stored, so the database alone can't be used to accept an invite."""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    invited_by_name: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    address_street: Mapped[str | None] = mapped_column(String(200))
    address_city: Mapped[str | None] = mapped_column(String(100))
    address_state: Mapped[str | None] = mapped_column(String(2))
    address_zip: Mapped[str | None] = mapped_column(String(10))
    cdl_number: Mapped[str | None] = mapped_column(String(40))
    cdl_state: Mapped[str | None] = mapped_column(String(2))
    cdl_expiry: Mapped[date | None] = mapped_column(Date)
    medical_card_expiry: Mapped[date | None] = mapped_column(Date)
    hire_date: Mapped[date | None] = mapped_column(Date)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    truck_id: Mapped[int | None] = mapped_column(ForeignKey("trucks.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active, inactive, terminated
    termination_date: Mapped[date | None] = mapped_column(Date)
    # Hiring checklist. Each: None = not started, "waiting" = waiting for driver, "done", "na" = not needed.
    paperwork_status: Mapped[str | None] = mapped_column(String(20))
    drug_test_status: Mapped[str | None] = mapped_column(String(20))  # pre-employment test
    clearinghouse_status: Mapped[str | None] = mapped_column(String(20))
    mvr_status: Mapped[str | None] = mapped_column(String(20))
    # Both are needed again every year: the next one is due a year after these dates.
    clearinghouse_date: Mapped[date | None] = mapped_column(Date)
    mvr_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Truck(Base):
    __tablename__ = "trucks"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    unit_number: Mapped[str] = mapped_column(String(40))
    vin: Mapped[str | None] = mapped_column(String(17))
    make: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(60))
    year: Mapped[int | None] = mapped_column(Integer)
    plate_number: Mapped[str | None] = mapped_column(String(20))
    plate_state: Mapped[str | None] = mapped_column(String(2))
    registration_expiry: Mapped[date | None] = mapped_column(Date)
    annual_inspection_due: Mapped[date | None] = mapped_column(Date)
    insurance_expiry: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    permits: Mapped[list["TruckPermit"]] = relationship(
        back_populates="truck", cascade="all, delete-orphan", order_by="TruckPermit.kind"
    )


class TruckPermit(Base):
    """A state permit or account a truck has (IFTA decals, NY HUT, KYU, PrePass...). No row = doesn't have it."""

    __tablename__ = "truck_permits"
    __table_args__ = (UniqueConstraint("truck_id", "kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    truck_id: Mapped[int] = mapped_column(ForeignKey("trucks.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    number: Mapped[str | None] = mapped_column(String(60))  # permit, account or transponder number
    expiry: Mapped[date | None] = mapped_column(Date)

    truck: Mapped[Truck] = relationship(back_populates="permits")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id", ondelete="SET NULL"), index=True)
    truck_id: Mapped[int | None] = mapped_column(ForeignKey("trucks.id", ondelete="SET NULL"), index=True)
    doc_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    file_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FmcsaCache(Base):
    """Public FMCSA data for one USDOT number (shared by all companies, it's public)."""

    __tablename__ = "fmcsa_cache"

    dot_number: Mapped[str] = mapped_column(String(10), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReminderDelivery(Base):
    """One reminder step already delivered for one item on one channel (email or telegram),
    so it is never sent twice. The step is e.g. "before-30", "today" or "overdue-2"."""

    __tablename__ = "reminder_deliveries"
    __table_args__ = (UniqueConstraint("company_id", "channel", "kind", "entity_id", "item", "due_date", "step"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20))
    entity_id: Mapped[int] = mapped_column(Integer)
    item: Mapped[str] = mapped_column(String(60))
    due_date: Mapped[date] = mapped_column(Date)
    step: Mapped[str] = mapped_column(String(20))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TelegramChat(Base):
    """A Telegram chat (person or group) that gets a company's reminders."""

    __tablename__ = "telegram_chats"
    __table_args__ = (UniqueConstraint("company_id", "chat_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # private, group, supergroup
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReminderRun(Base):
    """One reminder email (or attempt), for the history list."""

    __tablename__ = "reminder_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str | None] = mapped_column(String(20))  # email, telegram (None = email, older rows)
    trigger: Mapped[str] = mapped_column(String(20))  # daily, manual, test
    status: Mapped[str] = mapped_column(String(20))  # sent, failed, nothing_due
    items: Mapped[int] = mapped_column(Integer, default=0)
    recipients: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    user_name: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(40))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
