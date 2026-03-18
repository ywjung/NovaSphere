from datetime import UTC, date, datetime
from enum import Enum

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum as SqlEnum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class AssetStatus(str, Enum):
    IN_STOCK = "재고"
    ASSIGNED = "할당됨"
    MAINTENANCE = "유지보수"
    RETIRED = "퇴역"
    DISPOSED = "폐기"


class LicenseStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"


class AssetType(str, Enum):
    HARDWARE = "하드웨어"
    SOFTWARE = "소프트웨어"
    SUBSCRIPTION = "서브스크립션"
    OTHER = "기타"


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    assets = relationship("Asset", back_populates="category")


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    support_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    support_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    assets = relationship("Asset", back_populates="vendor")


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    assets = relationship("Asset", back_populates="location")


class WorkGroup(Base):
    __tablename__ = "work_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    assets = relationship("Asset", back_populates="work_group")


class StockType(Base):
    __tablename__ = "stock_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_key: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    assets = relationship("Asset", back_populates="stock_type")


class AssetTypeRef(Base):
    __tablename__ = "asset_type_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)


class AssetStatusRef(Base):
    __tablename__ = "asset_status_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_key: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    badge_tone: Mapped[str] = mapped_column(String(20), default="default", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)


class RenewalCycleRef(Base):
    __tablename__ = "renewal_cycle_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)


class LicenseStatusRef(Base):
    __tablename__ = "license_status_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    badge_tone: Mapped[str] = mapped_column(String(20), default="info", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)


class AppUser(Base):
    __tablename__ = "app_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[str] = mapped_column(String(30), default="user", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    setting_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    setting_value: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class CustomReferenceTab(Base):
    __tablename__ = "custom_reference_tabs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    items = relationship("CustomReferenceItem", back_populates="tab", cascade="all, delete-orphan")


class CustomReferenceItem(Base):
    __tablename__ = "custom_reference_items"
    __table_args__ = (UniqueConstraint("tab_id", "name", name="uq_custom_reference_items_tab_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tab_id: Mapped[int] = mapped_column(ForeignKey("custom_reference_tabs.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    tab = relationship("CustomReferenceTab", back_populates="items")


class AssetFieldDefinition(Base):
    __tablename__ = "asset_field_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    section_key: Mapped[str] = mapped_column(String(50), default="general", nullable=False, index=True)
    data_type: Mapped[str] = mapped_column(String(30), default="text", nullable=False)
    input_type: Mapped[str] = mapped_column(String(30), default="text", nullable=False)
    storage_kind: Mapped[str] = mapped_column(String(20), default="meta", nullable=False)
    column_name: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    meta_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    options_source: Mapped[str] = mapped_column(String(50), default="none", nullable=False)
    options_source_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_unique: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_searchable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_filterable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_list_column: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_exportable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_importable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)
    validation_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ui_props: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    aliases = relationship(
        "AssetFieldAlias",
        back_populates="field_definition",
        cascade="all, delete-orphan",
        order_by="AssetFieldAlias.sort_order",
    )


class AssetFieldAlias(Base):
    __tablename__ = "asset_field_aliases"
    __table_args__ = (UniqueConstraint("field_definition_id", "alias", "source", name="uq_asset_field_aliases_field_alias_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    field_definition_id: Mapped[int] = mapped_column(ForeignKey("asset_field_definitions.id"), nullable=False, index=True)
    alias: Mapped[str] = mapped_column(String(120), nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="excel", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    field_definition = relationship("AssetFieldDefinition", back_populates="aliases")


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_tag: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    fixed_asset_number: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(30), default=AssetType.HARDWARE.value, nullable=False)
    asset_ownership: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    ownership_name: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    hostname: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    operating_ip: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    other_ip: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(150), nullable=True, index=True)
    maintenance_company: Mapped[str | None] = mapped_column(String(150), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    license_plan: Mapped[str | None] = mapped_column(String(120), nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    warranty_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    contract_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    contract_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    renewal_cycle: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default=AssetStatus.IN_STOCK.value, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    asset_meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"), nullable=True)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"), nullable=True)
    work_group_id: Mapped[int | None] = mapped_column(ForeignKey("work_groups.id"), nullable=True)
    stock_type_id: Mapped[int | None] = mapped_column(ForeignKey("stock_types.id"), nullable=True)

    category = relationship("Category", back_populates="assets")
    vendor = relationship("Vendor", back_populates="assets")
    location = relationship("Location", back_populates="assets")
    work_group = relationship("WorkGroup", back_populates="assets")
    stock_type = relationship("StockType", back_populates="assets")
    assignments = relationship("Assignment", back_populates="asset", cascade="all, delete-orphan")
    histories = relationship("AssetHistory", back_populates="asset", cascade="all, delete-orphan")


class AssetHistory(Base):
    __tablename__ = "asset_histories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False, index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(50), default="update", nullable=False, index=True)
    changed_by: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    changed_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changed_fields: Mapped[str] = mapped_column(Text, nullable=False)

    asset = relationship("Asset", back_populates="histories")


class Assignment(Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False, index=True)
    assignee_name: Mapped[str] = mapped_column(String(120), nullable=False)
    assignee_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    purpose: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checkout_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    checkin_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    asset = relationship("Asset", back_populates="assignments")


class SoftwareLicense(Base):
    __tablename__ = "software_licenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    software_name: Mapped[str] = mapped_column(String(150), nullable=False)
    license_key: Mapped[str] = mapped_column(String(255), nullable=False)
    seats_total: Mapped[int] = mapped_column(Integer, nullable=False)
    seats_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    vendor_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    contract_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    contract_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    renewal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="사용중", nullable=False)
    histories = relationship("SoftwareLicenseHistory", back_populates="license", cascade="all, delete-orphan")


class SoftwareLicenseHistory(Base):
    __tablename__ = "software_license_histories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    license_id: Mapped[int] = mapped_column(ForeignKey("software_licenses.id"), nullable=False, index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(50), default="update", nullable=False, index=True)
    changed_by: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    changed_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changed_fields: Mapped[str] = mapped_column(Text, nullable=False)

    license = relationship("SoftwareLicense", back_populates="histories")
