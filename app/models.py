from datetime import date, datetime
from enum import Enum

from sqlalchemy import Boolean, Date, DateTime, Enum as SqlEnum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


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


class StockType(Base):
    __tablename__ = "stock_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_tag: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(30), default=AssetType.HARDWARE.value, nullable=False)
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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"), nullable=True)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"), nullable=True)
    stock_type_id: Mapped[int | None] = mapped_column(ForeignKey("stock_types.id"), nullable=True)

    category = relationship("Category", back_populates="assets")
    vendor = relationship("Vendor", back_populates="assets")
    location = relationship("Location", back_populates="assets")
    stock_type = relationship("StockType", back_populates="assets")
    assignments = relationship("Assignment", back_populates="asset", cascade="all, delete-orphan")
    histories = relationship("AssetHistory", back_populates="asset", cascade="all, delete-orphan")


class AssetHistory(Base):
    __tablename__ = "asset_histories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False, index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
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
    checkout_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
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
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    changed_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changed_fields: Mapped[str] = mapped_column(Text, nullable=False)

    license = relationship("SoftwareLicense", back_populates="histories")
