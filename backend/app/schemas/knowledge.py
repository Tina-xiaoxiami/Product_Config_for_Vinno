"""Schemas for the unified product knowledge API."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class LocalFileOpenRequest(BaseModel):
    """在本机打开受控原件的方式。"""

    mode: str = Field(default="open", pattern="^(open|reveal)$")


class LocalFileOpenResult(BaseModel):
    file_name: str
    mode: str
    file_path: str


class KnowledgeDocumentArchiveResult(BaseModel):
    """退役一份受控资料的结果。"""

    document_id: int
    status: str
    removed_chunks: int = 0
    removed_extractions: int = 0


class FeatureKnowledgeName(BaseModel):
    language: str
    name: str
    name_type: str
    source: str


class FeatureKnowledgeIpn(BaseModel):
    ipn: str
    relation_type: str
    zh_desc: str | None = None
    en_desc: str | None = None


class FeatureKnowledgeItem(BaseModel):
    id: int
    legacy_name: str
    group_name: str
    identity_status: str
    primary_cn_name: str | None = None
    display_cn_name: str | None = None
    primary_en_name: str | None = None
    names: list[FeatureKnowledgeName] = Field(default_factory=list)
    ipns: list[FeatureKnowledgeIpn] = Field(default_factory=list)


class FeatureKnowledgeList(BaseModel):
    items: list[FeatureKnowledgeItem]
    total: int
    skip: int
    limit: int


class KnowledgeStats(BaseModel):
    total_features: int
    auto_matched: int
    confirmed: int
    related: int
    pending: int


class KnowledgeDocumentItem(BaseModel):
    id: int
    document_type: str
    title: str
    file_name: str
    version: str | None = None
    market: str
    country: str | None = None
    product_series: str | None = None
    mime_type: str | None = None
    file_size: int
    available: bool
    preview_url: str
    extraction_status: str = "not_extracted"
    chunk_count: int = 0
    extracted_at: str | None = None


class KnowledgeDocumentList(BaseModel):
    items: list[KnowledgeDocumentItem]
    total: int
    skip: int
    limit: int


class KnowledgeQueryScope(BaseModel):
    model_config = {"extra": "forbid"}
    country: str | None = Field(default=None, max_length=10)
    market: str | None = Field(default=None, pattern="^(domestic|overseas)$")
    product_model_id: int | None = Field(default=None, gt=0)
    software_version: str | None = Field(default=None, max_length=80)


class KnowledgeQuestionDelete(BaseModel):
    expected_question: str = Field(min_length=1, max_length=500)
    expected_scope: dict[str, Any] | None
    expected_answer_version: int | None = Field(ge=1)
    expected_draft_revision: int = Field(default=0, ge=0)


class KnowledgeQuestionAsk(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    scope: KnowledgeQueryScope | None = None
    configuration_version_id: int | None = Field(default=None, gt=0)
    unified: bool = False


class KnowledgeAnswerCitationInput(BaseModel):
    document_id: int
    source_ref: str | None = Field(default=None, max_length=500)
    excerpt: str | None = Field(default=None, max_length=4000)


class KnowledgeDraftAnswerRevision(BaseModel):
    question_text: str | None = Field(default=None, min_length=2, max_length=500)
    expected_version: int = Field(ge=0)
    expected_draft_revision: int = Field(default=0, ge=0)
    answer_text: str = Field(min_length=1, max_length=20000)
    change_note: str = Field(min_length=1, max_length=1000)
    alias_questions: list[str] | None = Field(default=None, max_length=50)
    citations: list[KnowledgeAnswerCitationInput] | None = Field(default=None, max_length=50)


class KnowledgeNewDraft(KnowledgeDraftAnswerRevision):
    question_text: str = Field(min_length=2, max_length=500)
    scope: KnowledgeQueryScope | None = None
    infer_scope: bool = False


class KnowledgeDraftScopePreview(BaseModel):
    question_text: str = Field(min_length=2, max_length=500)


class KnowledgeAnswerPublish(BaseModel):
    answer_text: str | None = Field(default=None, min_length=1, max_length=20000)
    draft_revision: int | None = Field(default=None, gt=0)
    alias_questions: list[str] = Field(default_factory=list, max_length=50)
    citations: list[KnowledgeAnswerCitationInput] = Field(default_factory=list, max_length=50)
    change_note: str | None = Field(default=None, max_length=1000)


class KnowledgeAnswerCitationItem(BaseModel):
    id: int
    document_id: int
    document_title: str
    source_ref: str | None = None
    excerpt: str | None = None
    preview_url: str
    version_id: str | None = None


class KnowledgeAnswerItem(BaseModel):
    id: int
    answer_text: str
    display_answer_text: str | None = None
    review_status: str
    version: int
    change_note: str | None = None
    updated_at: str
    basis_changed: bool = False
    condition_label: str | None = None
    citations: list[KnowledgeAnswerCitationItem] = Field(default_factory=list)


class KnowledgeQuestionItem(BaseModel):
    id: int
    question_text: str
    display_question_text: str | None = None
    name_bindings: list[dict] = Field(default_factory=list)
    status: str
    asked_count: int
    last_asked_at: str
    alias_questions: list[str] = Field(default_factory=list)
    answer: KnowledgeAnswerItem | None = None
    draft: dict | None = None
    scope: dict | None = None
    intake: dict | None = None
    evidence_review: dict | None = None


class KnowledgeAnswerReviewRequest(BaseModel):
    model_config = {"extra": "forbid"}
    expected_answer_version: int = Field(ge=1)
    expected_fingerprint: str = Field(pattern="^[0-9a-f]{64}$")
    expected_review_revision: int = Field(ge=0)
    action: Literal["confirm_scope", "record_reference", "defer"]
    country: str | None = Field(default=None, max_length=10)
    market: Literal["domestic", "overseas"] | None = None
    product_model_ids: list[int] = Field(default_factory=list, max_length=50)
    software_version: str | None = Field(default=None, max_length=80)
    version_applicability: Literal["specific", "not_applicable", "unknown"] = "unknown"
    evidence_reference: str = Field(default="", max_length=5000)
    note: str = Field(default="", max_length=5000)
    confirmed_by: str = Field(min_length=1, max_length=100)


class KnowledgeQuestionList(BaseModel):
    items: list[KnowledgeQuestionItem]
    total: int
    skip: int
    limit: int


class KnowledgeDocumentExtractionReview(BaseModel):
    item_count: int = 0
    needs_review_count: int = 0


class KnowledgeDocumentExtractionItem(BaseModel):
    document_id: int
    status: str
    chunk_count: int
    extracted_at: str | None = None
    extractor_version: str
    reused: bool = False
    review: KnowledgeDocumentExtractionReview | None = None


class KnowledgeCandidateEvidence(BaseModel):
    version_id: str | None = None
    chunk_id: int
    document_id: int
    document_title: str
    document_type: str
    market: str | None = None
    country: str | None = None
    product_series: str | None = None
    software_version: str | None = None
    source_ref: str
    page_number: int | None = None
    excerpt: str
    score: float
    preview_url: str


class KnowledgeCandidateEvidenceList(BaseModel):
    items: list[KnowledgeCandidateEvidence]


class KnowledgeParameterTopicCandidate(BaseModel):
    id: int
    name: str
    question: str
    match_type: Literal['question', 'alias']


class KnowledgeRelatedAnswer(BaseModel):
    id: int
    question_text: str
    display_question_text: str | None = None
    scope: dict
    answer: KnowledgeAnswerItem


class KnowledgeQuestionResult(BaseModel):
    configuration_answers: list[dict] = Field(default_factory=list)
    history_trace: dict | None = None
    status: str
    question_id: int | None = None
    question: str
    display_question: str | None = None
    match_type: str
    similarity: float
    answer: KnowledgeAnswerItem | None = None
    related_answers: list[KnowledgeRelatedAnswer] = Field(default_factory=list)
    candidates: list[KnowledgeCandidateEvidence] = Field(default_factory=list)
    parameter_topics: list[KnowledgeParameterTopicCandidate] = Field(default_factory=list)
    scope: dict | None = None
    matched_scope: dict | None = None
    answer_condition_notice: str | None = None
    missing_fields: list[str] = Field(default_factory=list)


class KnowledgeAnswerRevisionItem(BaseModel):
    version: int | None
    draft_revision: int | None = None
    legacy_version: int | None = None
    answer_text: str
    review_status: str
    change_note: str | None = None
    created_at: str
    citations: list[dict] = Field(default_factory=list)
    scope: dict | None = None
    question_text: str | None = None


class KnowledgeAnswerHistory(BaseModel):
    items: list[KnowledgeAnswerRevisionItem]


class DataReviewBatchItem(BaseModel):
    data_type: str
    batch_id: int
    document_id: int
    document_title: str
    document_type: str
    market: str
    batch_status: str | None = None
    snapshot_date: str | None = None
    total_count: int
    needs_review_count: int
    corrected_count: int
    excluded_count: int
    preview_url: str


class DataReviewBatchList(BaseModel):
    items: list[DataReviewBatchItem] = Field(default_factory=list)
    total: int


class DataReviewItem(BaseModel):
    id: int
    document_id: int
    document_title: str
    data_type: str
    batch_id: int
    source_record_key: str
    source_ref: str
    raw_payload: dict[str, Any]
    effective_payload: dict[str, Any]
    issue_codes: list[str] = Field(default_factory=list)
    review_status: str
    updated_by: str | None = None
    change_note: str | None = None
    created_at: str
    updated_at: str
    preview_url: str


class DataReviewItemList(BaseModel):
    items: list[DataReviewItem] = Field(default_factory=list)
    total: int
    skip: int
    limit: int


class DataReviewItemUpdate(BaseModel):
    effective_payload: dict[str, Any]
    review_status: str = Field(pattern="^(corrected|confirmed|excluded)$")
    changed_by: str = Field(min_length=1, max_length=100)
    change_note: str | None = Field(default=None, max_length=1000)


class DataReviewRevisionItem(BaseModel):
    revision_no: int
    before_payload: dict[str, Any]
    after_payload: dict[str, Any]
    action: str
    change_note: str | None = None
    changed_by: str
    created_at: str


class DataReviewRevisionList(BaseModel):
    items: list[DataReviewRevisionItem] = Field(default_factory=list)


class DataReviewIssueSummaryItem(BaseModel):
    issue_code: str
    needs_review_count: int


class DataReviewIssueSummary(BaseModel):
    """一个批次的待修正问题分布，供「按问题类型批量处理」使用。"""

    data_type: str
    batch_id: int
    batch_status: str | None = None
    snapshot_date: str | None = None
    editable: bool = False
    needs_review_total: int
    issues: list[DataReviewIssueSummaryItem] = Field(default_factory=list)


class DataReviewBatchConfirmRequest(BaseModel):
    """按问题类型批量确认或排除；默认只预览，显式落库才写。

    预览（`dry_run=True`）不要求填修改人；落库时必填，会写进每一条留痕。
    命中条数超过 `limit` 时必须回传相同数字的 `confirm_count`。
    """

    data_type: str = Field(min_length=1, max_length=80)
    batch_id: int = Field(ge=1)
    review_status: str = Field(pattern="^(confirmed|excluded)$")
    changed_by: str | None = Field(default=None, max_length=100)
    change_note: str | None = Field(default=None, max_length=1000)
    issue_codes: list[str] | None = None
    item_ids: list[int] | None = None
    source_refs: list[str] | None = None
    confirm_count: int | None = Field(default=None, ge=0)
    dry_run: bool = True


class DataReviewBatchPreviewItem(BaseModel):
    id: int
    source_ref: str
    issue_codes: list[str] = Field(default_factory=list)
    review_status: str
    jurisdiction_name: str | None = None
    jurisdiction_code: str | None = None
    registration_status: str | None = None
    model_raw: str | None = None
    probe_raw: str | None = None


class DataReviewBatchConfirmGroup(BaseModel):
    issue_code: str
    matched: int


class DataReviewBatchConfirmResult(BaseModel):
    data_type: str
    batch_id: int
    batch_status: str | None = None
    editable: bool = False
    applied: bool
    dry_run: bool
    review_status: str
    action: str
    change_note: str
    matched: int
    limit: int
    requires_confirm_count: bool
    needs_review_total: int
    by_issue: list[DataReviewBatchConfirmGroup] = Field(default_factory=list)
    items: list[DataReviewBatchPreviewItem] = Field(default_factory=list)
