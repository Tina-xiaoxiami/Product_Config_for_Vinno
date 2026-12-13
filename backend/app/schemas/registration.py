"""注册红线与产品策略查询结构。"""

from typing import Literal

from pydantic import BaseModel, Field


class ConfiguredRegistrationModel(BaseModel):
    product_model_id: int
    product_model_name: str
    registration_model_id: int
    registration_model_name: str
    mapping_type: str
    channel_count: int | None = None
    registration_package_id: int
    registration_number: str
    registration_package_name: str


class ConfiguredRegistrationModelList(BaseModel):
    items: list[ConfiguredRegistrationModel]
    total: int


class RegistrationModelItem(BaseModel):
    id: int
    country_code: str
    model_name: str
    channel_count: int | None = None
    source_document_id: int | None = None


class RegistrationModelList(BaseModel):
    items: list[RegistrationModelItem]
    total: int
    skip: int
    limit: int


class RegistrationModelScope(BaseModel):
    registration_model_id: int | None = None
    channel_count: int | None = None
    source_document_id: int | None = None
    package_id: int
    package_name: str
    registration_number: str | None = None
    is_enabled: bool
    version_id: int
    version_no: int
    status: str
    effective_date: str | None = None
    published_at: str | None = None


class RegistrationModelCatalogItem(BaseModel):
    model_key: str
    model_name: str
    scopes: list[RegistrationModelScope]


class RegistrationModelCatalog(BaseModel):
    items: list[RegistrationModelCatalogItem]
    total: int
    skip: int
    limit: int


class RegistrationMasterProbeItem(BaseModel):
    matrix_id: int
    probe_id: int
    probe_model: str
    ipn: str | None = None
    registration_status: str
    config_item_id: int | None = None
    config_name: str | None = None
    probe_master_id: int | None = None
    probe_master_model: str | None = None
    source_document_id: int | None = None
    source_ref: str | None = None


class RegistrationMasterProbeList(BaseModel):
    registration_model_id: int
    country_code: str
    model_name: str
    source_document_id: int | None = None
    items: list[RegistrationMasterProbeItem] = Field(default_factory=list)
    total: int


class RegistrationDifferenceProbe(BaseModel):
    probe_model: str
    ipn: str | None = None


class RegistrationDifferenceModel(BaseModel):
    registration_model_id: int
    model_name: str
    channel_count: int | None = None
    registered_count: int
    unregistered_count: int
    unregistered_probes: list[RegistrationDifferenceProbe] = Field(default_factory=list)


class RegistrationDifferenceSummary(BaseModel):
    version_id: int
    total_models: int
    total_probes: int
    all_applicable_probes: int = 0
    different_probes: int = 0
    models: list[RegistrationDifferenceModel] = Field(default_factory=list)


class RegistrationProbeStrategyItem(BaseModel):
    probe_id: int
    probe_model: str
    ipn: str | None = None
    registration_status: str
    registration_symbol: str
    selection_config: str | None = None
    current_config: str | None = None
    effective_status: str
    status_source: str
    strategy_is_formal: bool
    current_config_note: str | None = None
    conflict: bool
    config_item_id: int | None = None
    config_name: str | None = None
    probe_master_id: int | None = None
    probe_master_model: str | None = None
    source_document_id: int | None = None


class RegistrationProbeSummary(BaseModel):
    registered: int = 0
    unregistered: int = 0
    standard: int = 0
    optional: int = 0
    tender: int = 0
    undefined: int = 0
    auxiliary: int = 0
    conflicts: int = 0


class RegistrationProbeStrategyGroup(BaseModel):
    items: list[RegistrationProbeStrategyItem] = Field(default_factory=list)
    total: int
    skip: int
    limit: int
    registration_model_id: int
    registration_model_name: str
    source_document_id: int | None = None
    mapping_type: str
    registration_package_id: int
    registration_number: str
    registration_package_name: str
    summary: RegistrationProbeSummary


class RegistrationProbeStrategyList(BaseModel):
    product_model_id: int
    product_model_name: str
    registrations: list[RegistrationProbeStrategyGroup] = Field(default_factory=list)
    total_registrations: int


class RegistrationMaterialReference(BaseModel):
    document_id: int
    title: str
    version: str | None = None
    sha256: str
    preview_url: str


class RegistrationSupportingMaterialReference(RegistrationMaterialReference):
    role: str


class RegistrationPackageVersionItem(BaseModel):
    id: int
    package_id: int
    version_no: int
    previous_version_id: int | None = None
    status: str
    change_note: str | None = None
    effective_date: str | None = None
    model_count: int
    probe_count: int
    matrix_count: int
    created_at: str
    published_at: str | None = None
    diff: dict
    certificate: RegistrationMaterialReference
    difference: RegistrationMaterialReference
    supporting_documents: list[RegistrationSupportingMaterialReference] = Field(
        default_factory=list
    )


class RegistrationPackageBase(BaseModel):
    id: int
    country_code: str
    unit_code: str
    display_name: str
    product_series: str | None = None
    registration_number: str | None = None
    identity_source: str | None = None
    confirmed_by: str | None = None
    is_enabled: bool = True
    enable_status_changed_at: str | None = None
    enable_status_changed_by: str | None = None


class RegistrationPackageItem(RegistrationPackageBase):
    current_version: RegistrationPackageVersionItem | None = None


class RegistrationPackageList(BaseModel):
    items: list[RegistrationPackageItem] = Field(default_factory=list)
    total: int


class RegistrationPackageVersionList(BaseModel):
    package: RegistrationPackageBase
    items: list[RegistrationPackageVersionItem] = Field(default_factory=list)


class RegistrationPackageMappingUpdate(BaseModel):
    mappings: dict[int, str]


class RegistrationPackagePublishRequest(BaseModel):
    confirmed_by: str = Field(min_length=1, max_length=100)


class RegistrationPackageEnableUpdate(BaseModel):
    is_enabled: bool
    updated_by: str = Field(min_length=1, max_length=100)


class OverseasRegistrationCountry(BaseModel):
    country_code: str
    relation_count: int


class OverseasRegistrationCountryList(BaseModel):
    items: list[OverseasRegistrationCountry] = Field(default_factory=list)
    total: int


class OverseasRegistrationSnapshotItem(BaseModel):
    """海外注册快照（含未发布的草稿）。"""

    id: int
    source_document_id: int
    source_file_name: str
    snapshot_date: str | None = None
    status: str
    relation_count: int = 0
    country_count: int = 0
    model_count: int = 0
    probe_count: int = 0
    # 同一份原件的第几版：0 是首次导入，之后每次「基于现有快照重建草稿」+1。
    revision: int = 0
    # 由哪条快照重建而来；首次导入为空。
    derived_from_snapshot_id: int | None = None
    created_at: str | None = None
    published_at: str | None = None
    confirmed_by: str | None = None


class OverseasNameMappingItem(BaseModel):
    """人工确认的「原表写法 → 系统名称」映射。"""

    entity_type: str
    source_name: str
    target_name: str
    confirmed_by: str
    change_note: str | None = None


class OverseasNameMappingList(BaseModel):
    items: list[OverseasNameMappingItem] = Field(default_factory=list)
    total: int


class OverseasNameMappingCreate(BaseModel):
    entity_type: str = Field(pattern="^(model|probe)$")
    source_name: str = Field(min_length=1, max_length=200)
    target_name: str = Field(min_length=1, max_length=200)
    confirmed_by: str = Field(min_length=1, max_length=100)
    change_note: str | None = Field(default=None, max_length=500)


class OverseasNameMappingDeleteResult(BaseModel):
    deleted: bool


class OverseasSeriesMappingItem(BaseModel):
    """人工确认的「系列 → 机型清单」；导入/重建时自动展开。"""

    source_name: str
    target_models: list[str] = Field(default_factory=list)
    confirmed_by: str
    change_note: str | None = None


class OverseasSeriesMappingList(BaseModel):
    items: list[OverseasSeriesMappingItem] = Field(default_factory=list)
    total: int


class OverseasSeriesMappingCreate(BaseModel):
    source_name: str = Field(min_length=1, max_length=200)
    target_models: list[str] = Field(min_length=1)
    confirmed_by: str = Field(min_length=1, max_length=100)
    change_note: str | None = Field(default=None, max_length=500)


class OverseasSeriesMappingDeleteResult(BaseModel):
    deleted: bool


class OverseasRegistrationSnapshotList(BaseModel):
    items: list[OverseasRegistrationSnapshotItem] = Field(default_factory=list)
    total: int


class OverseasRegistrationRelationItem(BaseModel):
    id: int
    country_code: str
    model_name: str
    probe_model: str
    registration_status: str
    address_version: str
    source_ref: str | None = None
    model_match_status: str
    product_model_id: int | None = None
    probe_match_status: str
    probe_model_id: int | None = None
    snapshot_id: int
    snapshot_date: str | None = None
    source_document_id: int
    data_scope: str
    tracking_scope_status: str | None = None
    visible_in_current_config: bool


class OverseasCeRegistrationRelationItem(BaseModel):
    id: str
    country_code: Literal["CE"] = "CE"
    model_name: str
    probe_model: str
    registration_status: Literal["reference_listed"] = "reference_listed"
    snapshot_date: str
    data_scope: Literal["ce_reference"] = "ce_reference"
    source_ref: str
    ce_page: int


class OverseasRegistrationRelationList(BaseModel):
    items: list[OverseasRegistrationRelationItem | OverseasCeRegistrationRelationItem] = Field(default_factory=list)
    total: int
    skip: int
    limit: int


class OverseasRegistrationDraftRequest(BaseModel):
    source_document_id: int = Field(ge=1)


class RegistrationArtifactSheet(BaseModel):
    name: str
    row_start: int = 1
    rows: list[list[str]] = Field(default_factory=list)
    truncated: bool = False


class RegistrationArtifactWorkbook(BaseModel):
    file_name: str
    sheets: list[RegistrationArtifactSheet] = Field(default_factory=list)


class OverseasRegistrationWorkbook(RegistrationArtifactWorkbook):
    source_sha256: str
