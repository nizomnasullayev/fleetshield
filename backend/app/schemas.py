import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _blank_to_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


# ---------- Auth ----------

class RegisterIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    dot_number: str | None = Field(default=None, max_length=20)
    mc_number: str | None = Field(default=None, max_length=20)
    full_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=72)

    _clean = field_validator("dot_number", "mc_number", mode="before")(_blank_to_none)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower()


class CompanyOut(ORM):
    id: int
    name: str
    dot_number: str | None
    mc_number: str | None


class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    dot_number: str | None = Field(default=None, max_length=20, pattern=r"^\d{1,8}$")
    mc_number: str | None = Field(default=None, max_length=20)

    _clean = field_validator("dot_number", "mc_number", mode="before")(_blank_to_none)


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str


class MeOut(BaseModel):
    user: UserOut
    company: CompanyOut


class TokenOut(MeOut):
    access_token: str


# ---------- Team ----------

TeamRole = Literal["admin", "editor", "viewer"]  # roles that can be given; "owner" is the account creator


class MemberOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    last_login_at: datetime | None
    created_at: datetime


class InviteOut(ORM):
    id: int
    email: str
    role: str
    invited_by_name: str
    expires_at: datetime
    created_at: datetime


class TeamOut(BaseModel):
    members: list[MemberOut]
    invites: list[InviteOut]  # pending; only shown to admins
    email_configured: bool  # whether invites can be emailed (otherwise share the link)


class InviteIn(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: TeamRole = "editor"

    @field_validator("email", mode="before")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower() if isinstance(v, str) else v


class InviteCreatedOut(BaseModel):
    invite: InviteOut
    link: str  # shown once: only a hash of the token is stored
    emailed: bool
    email_error: str | None = None


class RoleIn(BaseModel):
    role: TeamRole


class InviteInfoOut(BaseModel):
    company_name: str
    email: str
    role: str
    invited_by_name: str


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=10, max_length=100)
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=72)


# ---------- Drivers ----------

DriverStatus = Literal["active", "inactive", "terminated"]
ChecklistStatus = Literal["waiting", "done", "na"]  # missing (None) = not started

class DriverIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    address_street: str | None = Field(default=None, max_length=200)
    address_city: str | None = Field(default=None, max_length=100)
    address_state: str | None = Field(default=None, max_length=2)
    address_zip: str | None = Field(default=None, max_length=10)
    cdl_number: str | None = Field(default=None, max_length=40)
    cdl_state: str | None = Field(default=None, max_length=2)
    cdl_expiry: date | None = None
    medical_card_expiry: date | None = None
    hire_date: date | None = None
    date_of_birth: date | None = None
    truck_id: int | None = None
    status: DriverStatus = "active"
    termination_date: date | None = None
    paperwork_status: ChecklistStatus | None = None
    drug_test_status: ChecklistStatus | None = None
    clearinghouse_status: ChecklistStatus | None = None
    mvr_status: ChecklistStatus | None = None
    clearinghouse_date: date | None = None
    mvr_date: date | None = None

    _clean = field_validator(
        "phone", "email", "address_street", "address_city", "address_state", "address_zip",
        "cdl_number", "cdl_state", "cdl_expiry", "medical_card_expiry", "hire_date", "date_of_birth",
        "truck_id", "termination_date", "paperwork_status", "drug_test_status", "clearinghouse_status",
        "mvr_status", "clearinghouse_date", "mvr_date", mode="before",
    )(_blank_to_none)

    @field_validator("address_state", "cdl_state")
    @classmethod
    def upper_state(cls, v: str | None) -> str | None:
        return v.upper() if v else v


class DriverOut(ORM, DriverIn):
    id: int
    created_at: datetime


class CdlScanOut(BaseModel):
    source: Literal["barcode", "ocr", "ai"]
    first_name: str | None = None
    last_name: str | None = None
    cdl_number: str | None = None
    cdl_state: str | None = None
    cdl_expiry: date | None = None
    license_class: str | None = None
    address_street: str | None = None
    address_city: str | None = None
    address_state: str | None = None
    address_zip: str | None = None
    warnings: list[str] = []


# ---------- Trucks ----------

# State permits and accounts a truck can have, in the order they are shown.
PERMIT_LABELS = {
    "ifta": "IFTA decals",
    "ny_hut": "NY HUT",
    "kyu": "KYU",
    "nm": "NM permit",
    "or": "Oregon permit",
    "ct": "CT highway fee",
    "carb": "CARB",
    "prepass": "PrePass",
}
PermitKind = Literal["ifta", "ny_hut", "kyu", "nm", "or", "ct", "carb", "prepass"]


class PermitIn(ORM):
    kind: PermitKind
    number: str | None = Field(default=None, max_length=60)
    expiry: date | None = None

    _clean = field_validator("number", "expiry", mode="before")(_blank_to_none)


class TruckIn(BaseModel):
    unit_number: str = Field(min_length=1, max_length=40)
    vin: str | None = Field(default=None, max_length=17)
    make: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=60)
    year: int | None = Field(default=None, ge=1950, le=2100)
    plate_number: str | None = Field(default=None, max_length=20)
    plate_state: str | None = Field(default=None, max_length=2)
    registration_expiry: date | None = None
    annual_inspection_due: date | None = None
    insurance_expiry: date | None = None
    status: Literal["active", "inactive"] = "active"
    permits: list[PermitIn] = Field(default_factory=list, max_length=len(PERMIT_LABELS))

    _clean = field_validator(
        "vin", "make", "model", "year", "plate_number", "plate_state",
        "registration_expiry", "annual_inspection_due", "insurance_expiry", mode="before",
    )(_blank_to_none)

    @field_validator("permits")
    @classmethod
    def one_per_kind(cls, v: list[PermitIn]) -> list[PermitIn]:
        kinds = [p.kind for p in v]
        if len(kinds) != len(set(kinds)):
            raise ValueError("Each permit can be listed only once")
        return v


class TruckOut(ORM, TruckIn):
    id: int
    created_at: datetime


class RegistrationScanOut(BaseModel):
    source: Literal["barcode", "ocr", "ai"]
    unit_number: str | None = None
    vin: str | None = None
    vin_valid: bool = False  # the VIN's check digit is right, so it was read correctly
    year: int | None = None
    make: str | None = None
    model: str | None = None
    plate_number: str | None = None
    plate_state: str | None = None
    registration_expiry: date | None = None
    warnings: list[str] = []


# ---------- Import from Excel / CSV ----------
# Every field is optional: an import only changes what the file has a value for.

class ImportDriver(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    cdl_number: str | None = Field(default=None, max_length=40)
    cdl_state: str | None = Field(default=None, min_length=2, max_length=2)
    cdl_expiry: date | None = None
    medical_card_expiry: date | None = None
    hire_date: date | None = None
    date_of_birth: date | None = None
    termination_date: date | None = None
    status: DriverStatus | None = None
    paperwork_status: ChecklistStatus | None = None
    drug_test_status: ChecklistStatus | None = None
    clearinghouse_status: ChecklistStatus | None = None
    mvr_status: ChecklistStatus | None = None
    clearinghouse_date: date | None = None
    mvr_date: date | None = None


class ImportTruck(BaseModel):
    unit_number: str = Field(min_length=1, max_length=40)
    vin: str | None = Field(default=None, min_length=17, max_length=17)
    make: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=60)
    year: int | None = Field(default=None, ge=1950, le=2100)
    plate_number: str | None = Field(default=None, max_length=20)
    plate_state: str | None = Field(default=None, min_length=2, max_length=2)
    registration_expiry: date | None = None
    annual_inspection_due: date | None = None
    insurance_expiry: date | None = None


class ImportPermit(BaseModel):
    have: bool  # False: the truck doesn't have it (an existing one is removed)
    number: str | None = Field(default=None, max_length=60)
    expiry: date | None = None


class ImportRow(BaseModel):
    driver: ImportDriver | None = None
    truck: ImportTruck | None = None
    permits: dict[PermitKind, ImportPermit] = Field(default_factory=dict)


class PreviewRow(ImportRow):
    sheet: str
    row: int  # row number in the sheet, as the spreadsheet shows it
    issues: list[str] = []
    ok: bool = True  # False: can't be imported as it is (e.g. a driver with one name)
    driver_action: Literal["new", "update"] | None = None
    truck_action: Literal["new", "update"] | None = None


class ImportColumn(BaseModel):
    header: str
    field: str
    label: str


class ImportSheet(BaseModel):
    name: str
    used: bool  # False: no header row with drivers or trucks was found
    status: DriverStatus | None  # drivers on a "Terminated" sheet are imported as terminated
    columns: list[ImportColumn]
    ignored: list[str]  # headers we didn't recognise


class ImportPreviewOut(BaseModel):
    sheets: list[ImportSheet]
    rows: list[PreviewRow]


class ImportCommitIn(BaseModel):
    rows: list[ImportRow] = Field(min_length=1, max_length=2000)


class ImportResultOut(BaseModel):
    drivers_added: int
    drivers_updated: int
    trucks_added: int
    trucks_updated: int


# ---------- Documents ----------

DOC_TYPES = (
    "cdl", "medical_card", "mvr", "drug_test", "application",
    "registration", "insurance", "inspection", "permit", "lease", "other",
)


class DocumentOut(ORM):
    id: int
    driver_id: int | None
    truck_id: int | None
    doc_type: str
    title: str
    expiry_date: date | None
    original_filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


# ---------- Dashboard ----------

class Alert(BaseModel):
    kind: Literal["driver", "truck", "document"]
    entity_id: int
    name: str
    item: str
    due_date: date
    days_left: int
    status: Literal["expired", "due_soon"]


class DashboardOut(BaseModel):
    drivers: int
    trucks: int
    documents: int
    expired: int
    due_soon: int
    window_days: int
    alerts: list[Alert]


# ---------- Reminders ----------

_EMAIL_RE = r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$"


class ReminderSettings(BaseModel):
    enabled: bool = True
    email_enabled: bool = True
    emails: list[str] = Field(default_factory=list, max_length=10)
    days: list[int] = Field(default_factory=lambda: [30, 14, 7, 1], min_length=1, max_length=6)

    @field_validator("emails")
    @classmethod
    def check_emails(cls, v: list[str]) -> list[str]:
        out = []
        for e in v:
            e = e.strip().lower()
            if not e:
                continue
            if not re.match(_EMAIL_RE, e):
                raise ValueError(f"Not an email address: {e}")
            if e not in out:
                out.append(e)
        return out

    @field_validator("days")
    @classmethod
    def check_days(cls, v: list[int]) -> list[int]:
        if any(d < 1 or d > 120 for d in v):
            raise ValueError("Days must be between 1 and 120")
        return sorted(set(v), reverse=True)


class ReminderItem(Alert):
    step: str
    step_label: str
    channels: list[str] = []  # where this reminder is still to be sent: email, telegram


class TelegramChatOut(ORM):
    id: int
    title: str
    kind: str
    created_at: datetime


class TelegramStatus(BaseModel):
    configured: bool
    bot_username: str | None
    chats: list[TelegramChatOut]


class TelegramLinkOut(BaseModel):
    url: str  # open in Telegram, press Start (private chat)
    group_url: str  # pick a group to add the bot to
    expires_at: datetime


class ReminderStatusOut(BaseModel):
    settings: ReminderSettings
    default_emails: list[str]  # used when no emails are set: the company's owners
    email_configured: bool
    telegram: TelegramStatus
    send_hour: int
    pending: list[ReminderItem]  # what the next reminders will include


class ReminderRunOut(ORM):
    id: int
    channel: str | None
    trigger: str
    status: str
    items: int
    recipients: str
    detail: str
    created_at: datetime


# ---------- Audit ----------

class AuditOut(ORM):
    id: int
    user_name: str
    action: str
    entity_type: str
    entity_id: int | None
    detail: str
    created_at: datetime
