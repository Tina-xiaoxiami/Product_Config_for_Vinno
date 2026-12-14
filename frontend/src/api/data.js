import api from './index'

// ==================== 产品系列 ====================
export const getSeriesList = (params) => api.get('/series', { params })
export const getSeries = (id) => api.get(`/series/${id}`)
export const createSeries = (data) => api.post('/series', data)
export const updateSeries = (id, data) => api.put(`/series/${id}`, data)
export const deleteSeries = (id) => api.delete(`/series/${id}`)

// ==================== 产品型号 ====================
export const getModels = (seriesId, params) => api.get('/models', { params: { series_id: seriesId, ...params } })
export const getModel = (id) => api.get(`/models/${id}`)
export const createModel = (data) => api.post('/models', data)
export const updateModel = (id, data) => api.put(`/models/${id}`, data)
export const deleteModel = (id) => api.delete(`/models/${id}`)
export const setModelEnabled = (id, isEnabled) => api.put(`/models/${id}/enabled`, { is_enabled: isEnabled })

// ==================== 配置数据 ====================
export const getConfigRows = (params) => api.get('/config/rows', { params })
export const updateConfigValue = (valueId, data) => api.put(`/config/value/${valueId}`, null, { params: data })
export const compareConfigs = (data) => api.post('/config/compare', data)
export const exportCompareResult = (data) => api.post('/config/compare/export', data, { responseType: 'blob' })
export const batchUpdateConfigValues = (data) => api.post('/config/batch-update', data)

// ==================== 版本管理 ====================
export const getVersions = (seriesId, params) => api.get('/versions', { params: { series_id: seriesId, ...params } })
export const getCartReleaseCheck = (id) => api.get(`/versions/${id}/cart-release`)
export const getCartReleaseHistory = (id) => api.get(`/versions/${id}/cart-release/history`)
export const retryCartReleaseCheck = (id) => api.post(`/versions/${id}/cart-release`)
export const getVersion = (id) => api.get(`/versions/${id}`)
export const createVersion = (data) => api.post('/versions', data)
export const updateVersion = (id, data) => api.put(`/versions/${id}`, null, { params: data })
export const deleteVersion = (id) => api.delete(`/versions/${id}`)
export const compareVersions = (data) => api.post('/versions/compare', data)
export const rollbackVersion = (id) => api.post(`/versions/${id}/rollback`)
export const exportVersionCompare = (data) => api.post('/versions/compare/export', data, { responseType: 'blob' })
export const getChangeLogs = (params) => api.get('/versions/change-logs', { params })
export const getChangeLog = (id) => api.get(`/versions/change-logs/${id}`)

// ==================== 版本清理 ====================
export const getStorageStatus = () => api.get('/version-cleanup/status')
export const checkVersionPolicy = () => api.get('/version-cleanup/check-policy')
export const cleanupOldVersions = (dryRun = true) => api.post('/version-cleanup/cleanup', null, { params: { dry_run: dryRun } })

// ==================== 草稿管理 ====================
export const getCurrentDraftBatch = (seriesId) => api.get(`/drafts/batch/current/${seriesId}`)
export const getDraftBatch = (batchId) => api.get(`/drafts/batch/${batchId}`)
export const createDraftBatch = (seriesId, filename) => api.post('/drafts/batch', null, { params: { series_id: seriesId, filename } })
export const getDraftStats = (batchId) => api.get(`/drafts/batch/${batchId}/stats`)
export const getDraftList = (batchId) => api.get(`/drafts/batch/${batchId}/drafts`)
export const createDraft = (data) => api.post('/drafts/draft', data)
export const previewDraftSubmission = (batchId, data) => api.post(`/drafts/batch/${batchId}/submit-preview`, data)
export const submitDraftBatch = (batchId, data) => api.post(`/drafts/batch/${batchId}/submit`, data)
export const discardDraftBatch = (batchId) => api.delete(`/drafts/batch/${batchId}`)
export const deleteDraft = (draftId) => api.delete(`/drafts/draft/${draftId}`)
export const deleteDraftByKey = (batchId, itemId, modelId, fieldName) =>
  api.delete('/drafts/draft/by-key', { params: { batch_id: batchId, item_id: itemId, model_id: modelId, field_name: fieldName } })
export const batchDiscardDrafts = (data) => api.post('/drafts/batch/discard', data)
export const batchSubmitDrafts = (data) => api.post('/drafts/batch/submit', data)

// ==================== 导入导出 ====================
// 不设置 Content-Type，让 axios 自动处理（包含 boundary）
export const importExcel = (formData, params) => api.post('/import-export/import', formData, { params })
export const previewImport = (formData) => api.post('/import-export/preview', formData)
export const previewImportBatch = (formData) => api.post('/import-export/preview-batch', formData)
export const exportExcel = (seriesId, params) => api.post('/import-export/export', {
  series_id: seriesId,
  ...params
}, {
  responseType: 'blob'
})
export const exportOriginalExcel = (modelIds) => api.post('/import-export/export-original', {
  model_ids: modelIds
}, {
  responseType: 'blob',
  transformResponse: [(blob, headers, status) => {
    if (status >= 400) return blob
    const extension = blob.type === 'application/zip' ? 'zip' : 'xlsx'
    return {
      blob,
      filename: headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1] || 'Export_SpecExcel_配置.' + extension,
      unmatchedRows: Number(headers.get('x-unmatched-config-rows') || 0)
    }
  }]
})
export const downloadTemplate = () => api.get('/import-export/template', {
  responseType: 'blob'
})

// ==================== 枚举值 ====================
export const getEnumValues = (params) => api.get('/enums/extract', { params })
export const getSelectionTypes = () => api.get('/enums/selection-types')
export const getRdStatuses = () => api.get('/enums/rd-statuses')
export const getConfigValueOptions = () => api.get('/enums/config-values')

// ==================== 探头配置 ====================
// 探头类别
export const getProbeCategories = (params) => api.get('/probe-categories', { params })
export const createProbeCategory = (data) => api.post('/probe-categories', data)
export const updateProbeCategory = (id, data) => api.put(`/probe-categories/${id}`, data)
export const deleteProbeCategory = (id) => api.delete(`/probe-categories/${id}`)

// 探头型号
export const getProbeModels = (params) => api.get('/probe-models', { params })
export const createProbeModel = (data) => api.post('/probe-models', data)
export const updateProbeModel = (id, data) => api.put(`/probe-models/${id}`, data)
export const deleteProbeModel = (id) => api.delete(`/probe-models/${id}`)
export const getProbeModelApps = (modelId) => api.get(`/probe-models/${modelId}/apps`)
export const exportVariantsExcel = () => api.get('/probe-models/variants/export', { responseType: 'blob' })
export const importVariantsExcel = (formData) => api.post('/probe-models/variants/import', formData)
export const exportModelVariantsExcel = (modelId) => api.get(`/probe-models/${modelId}/variants/export`, { responseType: 'blob' })
export const importModelVariantsExcel = (modelId, formData) => api.post(`/probe-models/${modelId}/variants/import`, formData)
export const autoPopulateVariants = () => api.post('/probe-models/variants/auto-populate')
export const setProbeModelApps = (modelId, appIds) => api.post(`/probe-models/${modelId}/apps`, { app_ids: appIds })

// 应用定义
export const getApplications = (params) => api.get('/applications', { params })
export const createApplication = (data) => api.post('/applications', data)
export const updateApplication = (id, data) => api.put(`/applications/${id}`, data)
export const deleteApplication = (id) => api.delete(`/applications/${id}`)

// 功能组 & 功能
export const getFeatureGroups = (params) => api.get('/features/groups', { params })
export const createFeatureGroup = (data) => api.post('/features/groups', data)
export const updateFeatureGroup = (id, data) => api.put(`/features/groups/${id}`, data)
export const deleteFeatureGroup = (id) => api.delete(`/features/groups/${id}`)
export const getFeatures = (params) => api.get('/features', { params })
export const createFeature = (data) => api.post('/features', data)
export const updateFeature = (id, data) => api.put(`/features/${id}`, data)
export const deleteFeature = (id) => api.delete(`/features/${id}`)
export const getFeatureMasterData = (id) => api.get(`/features/${id}/master-data`)
export const createFeatureMasterData = (data) => api.post('/features/master-data', data)
export const updateFeatureMasterData = (id, data) => api.put(`/features/${id}/master-data`, data)
export const downloadFeatureTemplate = () => api.get('/features/import/template', { responseType: 'blob' })
export const previewFeatureImport = (formData) => api.post('/features/import/preview', formData)
export const applyFeatureImport = (formData) => api.post('/features/import', formData)
export const getFeatureNameStandardFlags = () => api.get('/features/standards/flags')
export const getFeatureNameStandards = () => api.get('/features/standards')
export const importFeatureNameStandards = (formData) => api.post('/features/standards/import', formData)
export const getWhitepaperNameAudit = (params) => api.get('/features/standards/whitepaper-names', { params })
export const getWhitepaperDocuments = () => api.get('/features/standards/whitepaper-documents')

// 模板配置
export const getTemplateFeatureCatalog = () => api.get('/template-features/catalog')
export const saveTemplateCatalogDraft = (data) => api.post('/template-features/catalog-draft', data)
export const getTemplateFeatures = (categoryId) => api.get('/template-features/by-category/' + categoryId)
export const saveTemplateFeature = (data) => api.post('/template-features', data)
export const deleteTemplateFeature = (id) => api.delete(`/template-features/${id}`)

// 产品探头配置
export const getProbeConfig = (productModelId) => api.get(`/probes/config/${productModelId}`)
export const initProbeConfig = (productModelId, data) => api.post(`/probes/config/${productModelId}/init`, data)
export const updateProbeFeature = (productModelId, data) => api.put(`/probes/config/${productModelId}/feature`, data)
export const getProbeDrafts = (productModelId) => api.get(`/probes/config/${productModelId}/drafts`)
export const submitProbeDrafts = (productModelId, data) => api.post(`/probes/config/${productModelId}/submit`, data)
export const discardProbeDrafts = (productModelId) => api.post(`/probes/config/${productModelId}/discard`)
export const getProbeVersions = (productModelId) => api.get(`/probes/config/${productModelId}/versions`)
export const rollbackProbeVersion = (productModelId, versionId) => api.post(`/probes/config/${productModelId}/rollback/${versionId}`)
export const exportProbeConfig = (productModelId) => api.get(`/probes/config/${productModelId}/export`, { responseType: 'blob' })
export const applyTemplateToProduct = (productModelId) => api.post(`/probes/config/${productModelId}/apply-template`)
export const batchSetStatus = (productModelId, data) => api.post(`/probes/config/${productModelId}/batch-set`, data)
export const getProductProbes = (productModelId) => api.get(`/probes/config/${productModelId}/probes`)
export const setProductProbes = (productModelId, data) => api.post(`/probes/config/${productModelId}/probes`, data)
export const batchFromTemplate = (productModelId, data) => api.post(`/probes/config/${productModelId}/batch-from-template`, data)
export const getSeriesProbes = (seriesIds) => api.get('/probes/config/by-series', { params: { series_ids: seriesIds.join(',') } })

// ==================== 系列级探头配置 ====================
export const getSeriesMatrix = (params) => api.get('/probes/config/series-matrix', { params })
export const updateSeriesFeature = (data) => api.put('/probes/config/series-feature', data)
export const getSeriesDrafts = (modelIds) => api.get('/probes/config/series-drafts', { params: { model_ids: modelIds.join(',') } })
export const discardSeriesDrafts = (data) => api.post('/probes/config/series-discard', data)
export const submitSeriesDrafts = (data) => api.post('/probes/config/series-submit', data)
export const getSeriesProbeVersions = (seriesIds) => api.get('/probes/config/series-versions', { params: seriesIds?.length ? { series_ids: seriesIds.join(',') } : {} })
export const rollbackSeriesVersion = (versionId) => api.post(`/probes/config/series-rollback/${versionId}`)
export const getAllProbesByCategory = () => api.get('/probes/config/all-probes')
export const setSeriesProbes = (data) => api.post('/probes/config/series-probes', data)

// ==================== 机型分组 ====================
export const getModelGroups = () => api.get('/model-groups')

// ==================== 产品知识库 ====================
export const getKnowledgeFeatures = (params) => api.get('/knowledge/features', { params })
export const getKnowledgeFeature = (id) => api.get(`/knowledge/features/${id}`)
export const getKnowledgeStats = () => api.get('/knowledge/stats')
export const getKnowledgeFeatureCoverage = () => api.get('/knowledge/feature-coverage')
export const getKnowledgeDocuments = (params) => api.get('/knowledge/documents', { params })
export const getKnowledgeDocumentPreviewUrl = (id) => `/api/knowledge/documents/${id}/preview`
export const extractKnowledgeDocument = (id, force = false) =>
  api.post(`/knowledge/documents/${id}/extract`, null, { params: { force } })
export const askKnowledgeQuestion = (data) => api.post('/knowledge/questions/ask', data)
export const getKnowledgeQuestions = (params) => api.get('/knowledge/questions', { params })
export const getKnowledgeQuestion = (id) => api.get(`/knowledge/questions/${id}`)
export const getKnowledgeConfigurationIssues = () => api.get('/knowledge/questions/configuration-issues')
export const createKnowledgeDraft = data => api.post('/knowledge/questions/draft', data)
export const deleteKnowledgePendingQuestion = (row) => api.delete(`/knowledge/questions/${row.id}`, { data: {
  expected_question: row.question_text,
  expected_scope: row.scope ?? null,
  expected_answer_version: row.answer?.version ?? null,
  expected_draft_revision: row.draft?.revision ?? 0
} })
export const reviseKnowledgeDraft = (id, data) => api.put(`/knowledge/questions/${id}/draft-answer`, data)
export const publishKnowledgeAnswer = (id, data) => api.put(`/knowledge/questions/${id}/answer`, data)
export const reviewKnowledgeAnswer = (id, data) => api.post(`/knowledge/questions/${id}/review`, data)
export const getKnowledgeAnswerHistory = (id) => api.get(`/knowledge/questions/${id}/history`)
export const getKnowledgeQuestionCandidates = (id) => api.get(`/knowledge/questions/${id}/candidates`)
export const getDataReviewBatches = () => api.get('/knowledge/review-batches')
export const getDataReviewItems = (params) => api.get('/knowledge/review-items', { params })
export const updateDataReviewItem = (id, data) => api.put(`/knowledge/review-items/${id}`, data)
export const getDataReviewItemHistory = (id) => api.get(`/knowledge/review-items/${id}/history`)
export const getDataReviewIssueSummary = (params) =>
  api.get('/knowledge/review-items/issue-summary', { params })
export const batchConfirmDataReviewItems = (data) =>
  api.post('/knowledge/review-items/batch-confirm', data)

// ==================== 功能发布 ====================
export const getFeatureReleaseTimeline = (featureId, params) =>
  api.get(`/release/features/${featureId}/versions`, { params })
export const createFeatureReleaseVersion = (featureId, data) =>
  api.post(`/release/features/${featureId}/versions`, data)
export const getReleaseVersions = (params) => api.get('/release/versions', { params })
export const updateReleaseVersion = (id, data) => api.put(`/release/versions/${id}`, data)
export const batchReviewReleaseVersions = (data) =>
  api.post('/release/versions/batch-review', data)
export const getReleaseVersionRevisions = (id) =>
  api.get(`/release/versions/${id}/revisions`)
export const deleteReleaseVersion = (id) => api.delete(`/release/versions/${id}`)
export const getReleaseOverview = () => api.get('/release/overview')
export const getReleaseEvidenceDocuments = (params) =>
  api.get('/release/evidence-documents', { params })
export const getReleaseIntroduction = (versionId) =>
  api.get(`/release/versions/${versionId}/introduction`)
export const saveReleaseIntroduction = (versionId, data) =>
  api.put(`/release/versions/${versionId}/introduction`, data)
export const getReleaseIntroductionHistory = (versionId) =>
  api.get(`/release/versions/${versionId}/introduction/history`)
export const uploadReleaseAttachment = (versionId, file) => {
  const form = new FormData()
  form.append('file', file)
  return api.post(`/release/versions/${versionId}/introduction/attachments`, form)
}
export const deleteReleaseAttachment = (attachmentId) =>
  api.delete(`/release/introduction-attachments/${attachmentId}`)
export const previewReleaseBackfill = (data) => api.post('/release/backfill', data)
export const applyReleaseBackfill = (data) => api.post('/release/backfill', { ...data, apply: true })
export const getReleaseTemplates = () => api.get('/release/templates')
export const createReleaseTemplate = (data) => api.post('/release/templates', data)
export const updateReleaseTemplate = (id, data) => api.put(`/release/templates/${id}`, data)
export const deleteReleaseTemplate = (id) => api.delete(`/release/templates/${id}`)
export const getReleaseIntroductionExportUrl = (versionId, templateId) =>
  templateId
    ? `/api/release/versions/${versionId}/introduction/export?template_id=${templateId}`
    : `/api/release/versions/${versionId}/introduction/export`

// ==================== 注册红线与产品策略 ====================
export const getConfiguredRegistrationModels = (params) =>
  api.get('/registrations/configured-models', { params })
export const getRegistrationModels = (params) =>
  api.get('/registrations/models', { params })
export const getRegistrationModelCatalog = (params) =>
  api.get('/registrations/model-catalog', { params })
export const getRegistrationProbes = (params) =>
  api.get('/registrations/probes', { params })
export const getRegistrationModelProbes = (registrationModelId, { includeHistory = false, signal } = {}) =>
  api.get(`/registrations/models/${registrationModelId}/probes`, {
    params: includeHistory ? { include_history: true } : undefined,
    signal
  })
export const getRegistrationCertificateUrl = (versionId) =>
  `/api/registrations/package-versions/${versionId}/artifacts/certificate`
export const getRegistrationPackages = (params) =>
  api.get('/registrations/packages', { params })
export const setRegistrationPackageEnabled = (packageId, data) =>
  api.patch(`/registrations/packages/${packageId}/enabled`, data)
export const getRegistrationPackageVersions = (packageId) =>
  api.get(`/registrations/packages/${packageId}/versions`)
export const getRegistrationDifferenceSummary = (versionId) =>
  api.get(`/registrations/package-versions/${versionId}/difference-summary`)
export const getRegistrationPackageVersion = (versionId) =>
  api.get(`/registrations/package-versions/${versionId}`)
export const getOverseasRegistrationCountries = () =>
  api.get('/registrations/overseas/countries')
export const getOverseasRegistrationRelations = (params) =>
  api.get('/registrations/overseas/relations', { params, paramsSerializer: { indexes: null } })
export const getOverseasRegistrationModels = (includeCe = false) =>
  api.get('/registrations/overseas/models', { params: { include_ce: includeCe } })
export const getOverseasRegistrationComparison = (params, signal) =>
  api.get('/registrations/overseas/comparison', { params, signal, paramsSerializer: { indexes: null } })
export const getOverseasRegistrationSeries = () =>
  api.get('/registrations/overseas/series-mappings')
export const getOverseasCeReferenceUrl = (page) =>
  '/api/registrations/overseas/ce-reference' + (page ? `#page=${page}` : '')
export const getOverseasNameMappings = () =>
  api.get('/registrations/overseas/name-mappings')
export const saveOverseasNameMapping = (payload) =>
  api.post('/registrations/overseas/name-mappings', payload)
export const deleteOverseasNameMapping = (params) =>
  api.delete('/registrations/overseas/name-mappings', { params })
export const getOverseasRegistrationSnapshots = () =>
  api.get('/registrations/overseas/snapshots')
export const getOverseasSnapshotComparison = (params, signal) =>
  api.get('/registrations/overseas/snapshots/comparison', { params, signal, paramsSerializer: { indexes: null } })
export const getOverseasSnapshotComparisonModels = (params, signal) =>
  api.get('/registrations/overseas/snapshots/comparison/models', { params, signal })
export const getOverseasRegistrationWorkbook = (snapshotId, params) =>
  api.get(`/registrations/overseas/snapshots/${snapshotId}/workbook`, { params })
export const stageOverseasRegistrationSnapshot = (sourceDocumentId) =>
  api.post('/registrations/overseas/snapshots/drafts', { source_document_id: sourceDocumentId })
export const publishOverseasRegistrationSnapshot = (snapshotId, confirmedBy) =>
  api.post(`/registrations/overseas/snapshots/${snapshotId}/publish`, { confirmed_by: confirmedBy })
// 原件没变、但解析规则或名称映射更新了：基于已发布快照重新解析出一版草稿。
export const rebuildOverseasRegistrationDraft = (snapshotId) =>
  api.post(`/registrations/overseas/snapshots/${snapshotId}/rebuild-draft`)
// 放弃一版未发布的草稿：关系、审核条目与修订记录一并删除。
export const discardOverseasRegistrationDraft = (snapshotId) =>
  api.delete(`/registrations/overseas/snapshots/${snapshotId}`)
export const previewRegistrationPackageFile = (formData) =>
  api.post('/registrations/packages/file-preview', formData, { timeout: 180000 })
export const stageRegistrationPackageDraft = (formData) =>
  api.post('/registrations/packages/drafts', formData)
export const getRegistrationPackageMappings = (versionId) =>
  api.get(`/registrations/package-versions/${versionId}/mappings`)
export const updateRegistrationPackageMappings = (versionId, mappings) =>
  api.put(`/registrations/package-versions/${versionId}/mappings`, { mappings })
export const publishRegistrationPackageVersion = (versionId, confirmedBy) =>
  api.post(`/registrations/package-versions/${versionId}/publish`, { confirmed_by: confirmedBy })
export const getRegistrationArtifactSheets = (versionId, artifactType) =>
  api.get(`/registrations/package-versions/${versionId}/artifacts/${artifactType}/sheets`)
export const openKnowledgeDocumentLocally = (id, mode = 'open') =>
  api.post(`/knowledge/documents/${id}/open-locally`, { mode })
export const openRegistrationArtifactLocally = (versionId, artifactType, mode = 'open') =>
  api.post(`/registrations/package-versions/${versionId}/artifacts/${artifactType}/open-locally`, { mode })
export const archiveKnowledgeDocument = (id) => api.post(`/knowledge/documents/${id}/archive`)

export const getSubseries = () => api.get('/models/subseries')
export const saveSubseries = data => api.put('/models/subseries', data)

export const checkSubmissionVersion = ({ seriesIds, versionNumber }) => {
  const params = new URLSearchParams()
  seriesIds.forEach(id => params.append('series_ids', id))
  params.set('version_number', versionNumber || '')
  return api.get('/drafts/version-check', { params })
}

export const getFeatureNameReviews = id => api.get(`/features/standards/reviews/${id}`)
export const confirmFeatureNames = (id, data) => api.post(`/features/standards/reviews/${id}`, data)
export const revokeFeatureNameReview = (id, review) => api.post(`/features/standards/reviews/${id}/${review}/revoke`)

export const applyFeatureStandardNames = (id, data) => api.post(`/features/standards/reviews/${id}/apply-standard`, data)

export const updateFeatureDisplayName = (id, data) => api.put(`/features/standards/reviews/${id}/display-name`, data)

export const getKnowledgeFeatureDetail = (id, data) => api.post(`/knowledge/features/${id}/detail`, data)
