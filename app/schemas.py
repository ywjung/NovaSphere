from datetime import date, datetime
from typing import Any
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

ReferenceTone = Literal["default", "info", "success", "warning", "danger"]
AssetStatusSystemKey = Literal["in_stock", "assigned", "maintenance", "retired", "disposed"]
StockTypeSystemKey = Literal["in_stock", "assigned", "maintenance", "retired", "disposed"]
AssetFieldDataType = Literal["text", "date", "number", "reference", "multiline"]
AssetFieldInputType = Literal["text", "date", "number", "select", "textarea"]
AssetFieldStorageKind = Literal["column", "meta"]
AssetFieldOptionsSource = Literal[
    "none",
    "asset_types",
    "asset_statuses",
    "renewal_cycles",
    "categories",
    "vendors",
    "locations",
    "work_groups",
    "stock_types",
    "custom_reference_items",
]


class CategoryCreate(BaseModel):
    name: str
    description: str | None = None


class CategoryRead(CategoryCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class VendorCreate(BaseModel):
    name: str
    support_email: EmailStr | None = None
    support_phone: str | None = None


class VendorRead(VendorCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class LocationCreate(BaseModel):
    name: str
    address: str | None = None


class LocationRead(LocationCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class WorkGroupCreate(BaseModel):
    name: str
    description: str | None = None


class WorkGroupRead(WorkGroupCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class CustomReferenceTabCreate(BaseModel):
    name: str


class CustomReferenceTabRead(CustomReferenceTabCreate):
    id: int
    key: str
    sort_order: int
    item_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class CustomReferenceItemCreate(BaseModel):
    name: str
    description: str | None = None


class CustomReferenceItemRead(CustomReferenceItemCreate):
    id: int
    tab_id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class StockTypeCreate(BaseModel):
    name: str
    description: str | None = None
    system_key: StockTypeSystemKey | None = None


class StockTypeRead(StockTypeCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class AssetTypeCreate(BaseModel):
    name: str
    description: str | None = None


class AssetTypeRead(AssetTypeCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class AssetStatusCreate(BaseModel):
    name: str
    description: str | None = None
    system_key: AssetStatusSystemKey | None = None
    badge_tone: ReferenceTone = "default"


class AssetStatusRead(AssetStatusCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class RenewalCycleCreate(BaseModel):
    name: str
    description: str | None = None


class RenewalCycleRead(RenewalCycleCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class LicenseStatusCreate(BaseModel):
    name: str
    description: str | None = None
    badge_tone: ReferenceTone = "info"


class LicenseStatusRead(LicenseStatusCreate):
    id: int
    sort_order: int
    usage_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class AssetFieldAliasRead(BaseModel):
    id: int
    alias: str
    source: str
    sort_order: int

    model_config = ConfigDict(from_attributes=True)


class AssetFieldDefinitionBase(BaseModel):
    label: str
    description: str | None = None
    section_key: str = "general"
    data_type: AssetFieldDataType = "text"
    input_type: AssetFieldInputType = "text"
    storage_kind: AssetFieldStorageKind = "meta"
    column_name: str | None = None
    meta_key: str | None = None
    options_source: AssetFieldOptionsSource = "none"
    options_source_key: str | None = None
    is_required: bool = False
    is_unique: bool = False
    is_searchable: bool = False
    is_filterable: bool = False
    is_list_column: bool = False
    is_exportable: bool = True
    is_importable: bool = True
    is_active: bool = True
    validation_rules: dict[str, Any] | None = None
    ui_props: dict[str, Any] | None = None


class AssetFieldDefinitionCreate(AssetFieldDefinitionBase):
    field_key: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_:-]+$")


class AssetFieldDefinitionUpdate(BaseModel):
    label: str | None = None
    description: str | None = None
    section_key: str | None = None
    data_type: AssetFieldDataType | None = None
    input_type: AssetFieldInputType | None = None
    storage_kind: AssetFieldStorageKind | None = None
    column_name: str | None = None
    meta_key: str | None = None
    options_source: AssetFieldOptionsSource | None = None
    options_source_key: str | None = None
    is_required: bool | None = None
    is_unique: bool | None = None
    is_searchable: bool | None = None
    is_filterable: bool | None = None
    is_list_column: bool | None = None
    is_exportable: bool | None = None
    is_importable: bool | None = None
    is_active: bool | None = None
    validation_rules: dict[str, Any] | None = None
    ui_props: dict[str, Any] | None = None


class AssetFieldDefinitionRead(AssetFieldDefinitionCreate):
    id: int
    sort_order: int
    is_system: bool
    aliases: list[AssetFieldAliasRead] = []

    model_config = ConfigDict(from_attributes=True)


class AssetFieldDefinitionReorderRequest(BaseModel):
    ids: list[int]


class AssetCreate(BaseModel):
    asset_tag: str
    fixed_asset_number: str | None = None
    name: str
    asset_type: str | None = None
    asset_ownership: str | None = None
    ownership_name: str | None = None
    hostname: str | None = None
    operating_ip: str | None = None
    other_ip: str | None = None
    manufacturer: str | None = None
    maintenance_company: str | None = None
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
    asset_meta: dict[str, str] | None = None
    category_id: int | None = None
    vendor_id: int | None = None
    location_id: int | None = None
    work_group_id: int | None = None
    stock_type_id: int | None = None


class AssetRead(AssetCreate):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AssetListPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AssetRead]


class AssetUpdate(BaseModel):
    asset_tag: str | None = None
    fixed_asset_number: str | None = None
    name: str | None = None
    asset_type: str | None = None
    asset_ownership: str | None = None
    ownership_name: str | None = None
    hostname: str | None = None
    operating_ip: str | None = None
    other_ip: str | None = None
    manufacturer: str | None = None
    maintenance_company: str | None = None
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
    asset_meta: dict[str, str] | None = None
    category_id: int | None = None
    vendor_id: int | None = None
    location_id: int | None = None
    work_group_id: int | None = None
    stock_type_id: int | None = None


class AssetHistoryRead(BaseModel):
    id: int
    asset_id: int
    changed_at: datetime
    event_type: str
    changed_by: str | None = None
    source: str | None = None
    comment: str | None = None
    request_id: str | None = None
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

    model_config = ConfigDict(from_attributes=True)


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

    model_config = ConfigDict(from_attributes=True)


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
    event_type: str
    changed_by: str | None = None
    source: str | None = None
    comment: str | None = None
    request_id: str | None = None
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
    tone: str | None = None


class DashboardDueItem(BaseModel):
    due_type: str
    name: str
    due_date: date
    days_left: int


class DashboardMonthlyPoint(BaseModel):
    month: str
    count: int


class DashboardHealthSummary(BaseModel):
    score: int
    tone: str
    missing_critical: int
    overdue_due_items: int
    due_in_30_days: int


class DashboardOperationalInsights(BaseModel):
    average_purchase_age_years: float | None = None
    contracts_due_90d: int
    eos_due_90d: int
    recent_assets_30d: int


class DashboardDataQuality(BaseModel):
    location_rate: int
    work_group_rate: int
    contract_end_rate: int
    eos_rate: int
    serial_rate: int
    ownership_rate: int
    missing_critical: int


class DashboardRiskMetrics(BaseModel):
    overdue_due_items: int
    due_in_30_days: int
    due_after_30_days: int
    missing_critical: int
    stale_assets: int
    missing_ownership: int
    location_concentration_pct: int
    exposure_pct: int


class DashboardRecentAssetItem(BaseModel):
    id: int
    fixed_asset_number: str | None = None
    asset_tag: str
    name: str
    asset_type: str | None = None
    status: str | None = None
    created_at: datetime


class DashboardRiskAssetItem(BaseModel):
    id: int
    score: int
    name: str
    asset_tag: str
    status: str | None = None
    reason: str


class DashboardMonitor(BaseModel):
    summary: DashboardSummary
    status_distribution: list[DashboardCountItem]
    asset_type_distribution: list[DashboardCountItem]
    top_categories: list[DashboardCountItem]
    top_locations: list[DashboardCountItem]
    due_soon: list[DashboardDueItem]
    monthly_registrations: list[DashboardMonthlyPoint]
    health_summary: DashboardHealthSummary
    operational_insights: DashboardOperationalInsights
    data_quality: DashboardDataQuality
    risk_metrics: DashboardRiskMetrics
    recent_assets: list[DashboardRecentAssetItem]
    risky_assets: list[DashboardRiskAssetItem]


class DashboardRiskWeightsRead(BaseModel):
    contract_overdue: int
    contract_due_30d: int
    eos_overdue: int
    eos_due_30d: int
    missing_location: int
    missing_work_group: int
    missing_serial: int
    missing_model: int
    missing_ownership: int
    age_over_5y: int
    retired_discount: int


class DashboardRiskWeightsUpdate(BaseModel):
    contract_overdue: int | None = Field(default=None, ge=0, le=100)
    contract_due_30d: int | None = Field(default=None, ge=0, le=100)
    eos_overdue: int | None = Field(default=None, ge=0, le=100)
    eos_due_30d: int | None = Field(default=None, ge=0, le=100)
    missing_location: int | None = Field(default=None, ge=0, le=100)
    missing_work_group: int | None = Field(default=None, ge=0, le=100)
    missing_serial: int | None = Field(default=None, ge=0, le=100)
    missing_model: int | None = Field(default=None, ge=0, le=100)
    missing_ownership: int | None = Field(default=None, ge=0, le=100)
    age_over_5y: int | None = Field(default=None, ge=0, le=100)
    retired_discount: int | None = Field(default=None, ge=0, le=100)


class AssetExcelImportResult(BaseModel):
    imported_count: int
    skipped_count: int
    errors: list[str]
    warnings: list[str] = []


class AssetExcelSheetListRead(BaseModel):
    sheet_names: list[str]
    default_sheet: str | None = None


class AssetExcelPreviewResult(AssetExcelImportResult):
    preview_token: str
    sheet_name: str | None = None


class LicenseExcelImportResult(BaseModel):
    imported_count: int
    skipped_count: int
    errors: list[str]


class ReferenceReorderRequest(BaseModel):
    ids: list[int]


class ReferenceNameUpdate(BaseModel):
    name: str


class LicenseStatusStyleUpdate(BaseModel):
    badge_tone: ReferenceTone


class StockTypeUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    system_key: StockTypeSystemKey | None = None


class AssetStatusUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    system_key: AssetStatusSystemKey | None = None
    badge_tone: ReferenceTone | None = None


class ReferenceTabLabelUpdate(BaseModel):
    label: str = Field(min_length=1, max_length=50)


class ReferenceTabLabelsRead(BaseModel):
    labels: dict[str, str]


class ReferenceTabOrderRead(BaseModel):
    order: list[str]


class ReferenceTabOrderUpdate(BaseModel):
    order: list[str]


class ReferenceGroupOrderRead(BaseModel):
    order: list[str]


class ReferenceGroupOrderUpdate(BaseModel):
    order: list[str]


class ReferenceGroupRead(BaseModel):
    kind: Literal["default", "custom"]
    name: str
    key: str | None = None
    id: int | None = None
    item_count: int = 0
    is_visible: bool = True
    order_token: str | None = None


class CustomReferenceTabBundleRead(CustomReferenceTabRead):
    items: list[CustomReferenceItemRead] = []


class ReferenceCatalogRead(BaseModel):
    labels: dict[str, str]
    tab_order: list[str]
    group_order: list[str]
    categories: list[CategoryRead]
    vendors: list[VendorRead]
    locations: list[LocationRead]
    work_groups: list[WorkGroupRead]
    stock_types: list[StockTypeRead]
    asset_types: list[AssetTypeRead]
    asset_statuses: list[AssetStatusRead]
    license_statuses: list[LicenseStatusRead]
    renewal_cycles: list[RenewalCycleRead]
    custom_tabs: list[CustomReferenceTabBundleRead]


class AssetCreateContextRead(BaseModel):
    field_layout: list[AssetFieldDefinitionRead]
    reference_catalog: ReferenceCatalogRead


class SampleReferenceSeedResult(BaseModel):
    created_categories: int
    created_vendors: int
    created_locations: int
    created_work_groups: int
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
    created_at: datetime
    is_default_admin: bool = False


class AuthProfileUpdateRequest(BaseModel):
    display_name: str | None = None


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
    is_current_user: bool = False
    is_default_admin: bool = False
    can_change_role: bool = True
    can_toggle_active: bool = True
    can_reset_password: bool = True
    can_delete: bool = True
    management_note: str | None = None

    model_config = ConfigDict(from_attributes=True)


class AuthPasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)
