from datetime import date, datetime
from typing import Any
from typing import Literal

from pydantic import BaseModel, EmailStr, Field



class CategoryCreate(BaseModel):
    name: str
    description: str | None = None


class CategoryRead(CategoryCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class VendorCreate(BaseModel):
    name: str
    support_email: EmailStr | None = None
    support_phone: str | None = None


class VendorRead(VendorCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class LocationCreate(BaseModel):
    name: str
    address: str | None = None


class LocationRead(LocationCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class StockTypeCreate(BaseModel):
    name: str
    description: str | None = None


class StockTypeRead(StockTypeCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class AssetTypeCreate(BaseModel):
    name: str
    description: str | None = None


class AssetTypeRead(AssetTypeCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class AssetStatusCreate(BaseModel):
    name: str
    description: str | None = None


class AssetStatusRead(AssetStatusCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class RenewalCycleCreate(BaseModel):
    name: str
    description: str | None = None


class RenewalCycleRead(RenewalCycleCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class LicenseStatusCreate(BaseModel):
    name: str
    description: str | None = None
    badge_tone: Literal["default", "info", "success", "warning", "danger"] = "info"


class LicenseStatusRead(LicenseStatusCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    class Config:
        from_attributes = True


class AssetCreate(BaseModel):
    asset_tag: str
    name: str
    asset_type: str = "하드웨어"
    serial_number: str | None = None
    model_number: str | None = None
    license_plan: str | None = None
    purchase_date: date | None = None
    purchase_cost: float | None = None
    warranty_expiry: date | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    renewal_cycle: str | None = None
    status: str = "재고"
    notes: str | None = None
    category_id: int | None = None
    vendor_id: int | None = None
    location_id: int | None = None
    stock_type_id: int | None = None


class AssetRead(AssetCreate):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class AssetUpdate(BaseModel):
    asset_tag: str | None = None
    name: str | None = None
    asset_type: str | None = None
    serial_number: str | None = None
    model_number: str | None = None
    license_plan: str | None = None
    purchase_date: date | None = None
    purchase_cost: float | None = None
    warranty_expiry: date | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    renewal_cycle: str | None = None
    status: str | None = None
    notes: str | None = None
    category_id: int | None = None
    vendor_id: int | None = None
    location_id: int | None = None
    stock_type_id: int | None = None


class AssetHistoryRead(BaseModel):
    id: int
    asset_id: int
    changed_at: datetime
    changed_summary: str | None = None
    changes: dict[str, dict[str, Any]]


class AssignmentCreate(BaseModel):
    assignee_name: str
    assignee_email: EmailStr | None = None
    department: str | None = None
    purpose: str | None = None


class AssignmentRead(BaseModel):
    id: int
    asset_id: int
    assignee_name: str
    assignee_email: EmailStr | None = None
    department: str | None = None
    purpose: str | None = None
    checkout_at: datetime
    checkin_at: datetime | None = None

    class Config:
        from_attributes = True


class AssetMemoUpdate(BaseModel):
    notes: str | None = None


class LicenseMemoUpdate(BaseModel):
    notes: str | None = None


class LicenseCreate(BaseModel):
    software_name: str
    license_key: str
    seats_total: int = Field(gt=0)
    seats_used: int = Field(default=0, ge=0)
    vendor_name: str | None = None
    purchase_date: date | None = None
    purchase_cost: float | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    renewal_date: date | None = None
    notes: str | None = None
    status: str | None = None


class LicenseRead(LicenseCreate):
    id: int

    class Config:
        from_attributes = True


class LicenseUpdate(BaseModel):
    software_name: str | None = None
    license_key: str | None = None
    seats_total: int | None = Field(default=None, gt=0)
    seats_used: int | None = Field(default=None, ge=0)
    vendor_name: str | None = None
    purchase_date: date | None = None
    purchase_cost: float | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    renewal_date: date | None = None
    notes: str | None = None
    status: str | None = None


class LicenseHistoryRead(BaseModel):
    id: int
    license_id: int
    changed_at: datetime
    changed_summary: str | None = None
    changes: dict[str, dict[str, Any]]


class DashboardSummary(BaseModel):
    total_assets: int
    assigned_assets: int
    in_stock_assets: int
    maintenance_assets: int
    retired_assets: int
    expiring_licenses_30d: int


class DashboardCountItem(BaseModel):
    key: str
    label: str
    count: int


class DashboardDueItem(BaseModel):
    due_type: str
    name: str
    due_date: date
    days_left: int


class DashboardMonthlyPoint(BaseModel):
    month: str
    count: int


class DashboardMonitor(BaseModel):
    summary: DashboardSummary
    status_distribution: list[DashboardCountItem]
    asset_type_distribution: list[DashboardCountItem]
    top_categories: list[DashboardCountItem]
    top_locations: list[DashboardCountItem]
    due_soon: list[DashboardDueItem]
    monthly_registrations: list[DashboardMonthlyPoint]


class AssetExcelImportResult(BaseModel):
    imported_count: int
    skipped_count: int
    errors: list[str]


class LicenseExcelImportResult(BaseModel):
    imported_count: int
    skipped_count: int
    errors: list[str]


class ReferenceReorderRequest(BaseModel):
    ids: list[int]


class ReferenceNameUpdate(BaseModel):
    name: str


class LicenseStatusStyleUpdate(BaseModel):
    badge_tone: Literal["default", "info", "success", "warning", "danger"]


class SampleReferenceSeedResult(BaseModel):
    created_categories: int
    created_vendors: int
    created_locations: int
    created_stock_types: int
    created_asset_types: int
    created_asset_statuses: int
    created_license_statuses: int
    created_renewal_cycles: int


class AuthMeRead(BaseModel):
    username: str
    display_name: str | None = None
    role: str
    session_expires_in_seconds: int
    session_ttl_seconds: int


class UserCreate(BaseModel):
    username: str
    password: str = Field(min_length=8)
    display_name: str | None = None
    role: Literal["admin", "asset_manager", "user"] = "user"
    is_active: bool = True


class UserUpdate(BaseModel):
    display_name: str | None = None
    role: Literal["admin", "asset_manager", "user"] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8)


class UserRead(BaseModel):
    id: int
    username: str
    display_name: str | None = None
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class AuthPasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)
