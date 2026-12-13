<template>
  <div
    class="registration-manage-page"
    :class="{ 'registration-detail-active': registrationMarket === 'domestic' && domesticView === 'detail' }"
  >
    <el-tabs v-model="registrationMarket" class="registration-market-tabs">
      <el-tab-pane label="国内注册" name="domestic" class="domestic-registration-pane">
        <div class="registration-actions">
          <el-radio-group v-model="domesticView" aria-label="国内注册视图">
            <el-radio-button value="summary">差异汇总</el-radio-button>
            <el-radio-button value="detail">逐型号明细</el-radio-button>
          </el-radio-group>
          <form v-show="domesticView === 'detail'" class="registration-model-search" @submit.prevent="loadModels">
            <el-input
              v-model="modelQuery"
              clearable
              placeholder="搜索注册型号"
              aria-label="搜索注册型号"
              :prefix-icon="Search"
              @clear="loadModels"
            />
            <el-button native-type="submit">查询</el-button>
          </form>
          <div class="registration-package-actions">
            <el-button type="primary" :icon="Plus" @click="openPackageDialog">新增注册资料包</el-button>
            <el-button @click="historyExpanded = true">查看注册资料版本（{{ packageGroups.length }}）</el-button>
          </div>
          <span class="registration-source-note">注册红线以注册证和注册差异表的受控导入结果为准。</span>
        </div>
        <section
          v-show="domesticView === 'summary'"
          data-testid="registration-difference-summary"
          class="difference-panel"
          v-loading="differenceLoading"
        >
          <div class="difference-toolbar">
            <el-select
              v-model="selectedPackageVersionId"
              aria-label="注册资料包"
              placeholder="选择注册资料包"
              @change="loadDifferenceSummary"
            >
              <el-option
                v-for="group in currentPackageGroups"
                :key="group.current_version.id"
                :label="`${group.display_name} · ${group.registration_number}`"
                :value="group.current_version.id"
              />
            </el-select>
            <el-input
              v-model="differenceQuery"
              clearable
              placeholder="在当前注册证内搜索型号"
              :prefix-icon="Search"
            />
            <div class="difference-actions">
              <el-button
                v-if="selectedPackageGroup?.current_version"
                tag="a"
                :href="selectedPackageGroup.current_version.certificate.preview_url"
                target="_blank"
                rel="noopener"
                :icon="View"
              >
                查看注册证
              </el-button>
              <el-button
                v-if="selectedPackageGroup?.current_version"
                :icon="View"
                @click="openArtifactPreview(selectedPackageGroup.current_version, 'difference')"
              >
                查看差异表
              </el-button>
              <el-button
                v-if="selectedPackageGroup?.current_version"
                link
                type="primary"
                tag="a"
                :href="selectedPackageGroup.current_version.difference.preview_url"
                target="_blank"
                rel="noopener"
              >
                下载原件
              </el-button>
            </div>
          </div>

          <div class="summary-row difference-metrics">
            <span>注册型号 <strong>{{ differenceSummary.total_models }}</strong></span>
            <span>探头范围 <strong>{{ differenceSummary.total_probes }}</strong></span>
            <span>全部适用探头 <strong>{{ allApplicableProbeCount }}</strong></span>
            <span class="danger">存在差异探头 <strong>{{ differenceProbeCount }}</strong></span>
            <!-- 紧跟在它筛选的那个数字之后，而不是跟资料包/搜索框挤在顶部工具栏 -->
            <el-select
              v-model="differenceProbeFilter"
              class="difference-probe-filter"
              data-testid="difference-probe-filter"
              size="small"
              clearable
              aria-label="按差异探头筛选"
              placeholder="按差异探头筛选影响的机型"
            >
              <el-option
                v-for="option in differenceProbeOptions"
                :key="option.probe_model"
                :label="differenceProbeOptionLabel(option)"
                :value="option.probe_model"
              />
            </el-select>
          </div>

          <div class="difference-section-title">
            <span>不适用/未注册探头差异</span>
          </div>
          <el-empty
            v-if="differenceTableGroups.length === 0"
            description="当前注册资料包暂无型号差异数据"
            :image-size="56"
          />
          <div v-else class="difference-original-grid">
            <table
              v-for="(group, groupIndex) in differenceTableGroups"
              :key="group[0]?.registration_model_id || groupIndex"
              class="difference-original-table"
            >
              <tbody>
                <tr>
                  <th scope="row">型号</th>
                  <td v-for="model in group" :key="model.registration_model_id">
                    <strong>{{ model.model_name }}</strong>
                    <small v-if="model.channel_count">{{ model.channel_count }} 通道</small>
                  </td>
                </tr>
                <tr>
                  <th scope="row">差异</th>
                  <td v-for="model in group" :key="`${model.registration_model_id}-difference`">
                    <span v-if="model.unregistered_probes.length === 0" class="all-applicable">
                      探头全适用
                    </span>
                    <span v-else class="not-applicable">
                      <span
                        v-for="(probe, index) in model.unregistered_probes"
                        :key="probe.probe_model"
                        :class="{ 'probe-hit': probe.probe_model === differenceProbeFilter }"
                      >{{ probe.probe_model }}{{ isLastProbe(model.unregistered_probes, index) ? '' : '、' }}</span>不适用
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <section v-show="domesticView === 'detail'" class="content-grid" aria-label="逐型号明细">
          <aside class="model-panel" v-loading="modelLoading">
            <div class="panel-title">注册型号</div>
            <div class="model-list">
              <div v-for="series in domesticModelSeries" :key="series.key" class="model-series">
                <button type="button" class="model-series-toggle"
                  :class="{ 'contains-selection': series.key === selectedSeriesKey }"
                  :aria-expanded="expandedDomesticSeries.has(series.key)"
                  :aria-controls="`registration-series-${series.key}`" @click="toggleDomesticSeries(series.key)">
                  <el-icon aria-hidden="true"><ArrowRight /></el-icon>
                  <span>{{ series.label }}</span>
                  <small>{{ series.models.length }} 个型号</small>
                </button>
                <div v-show="expandedDomesticSeries.has(series.key)" :id="`registration-series-${series.key}`">
                  <button
                    v-for="model in series.models"
                    :key="model.model_key"
                    type="button"
                    :class="['model-item', { active: selectedModelKey === model.model_key }]"
                    :aria-pressed="selectedModelKey === model.model_key"
                    @click="selectModel(model)"
                  >
                    <span>{{ model.model_name }}</span>
                    <small v-if="model.scopes.length > 1">{{ model.scopes.length }} 份记录</small>
                    <small v-else-if="model.scopes[0]?.channel_count">{{ model.scopes[0].channel_count }} 通道</small>
                  </button>
                </div>
              </div>
              <el-empty v-if="!modelLoading && models.length === 0" description="暂无注册型号" :image-size="56" />
            </div>
          </aside>

          <main class="probe-panel">
            <div class="probe-header">
              <div>
                <h3>{{ selectedModel?.model_name || '请选择注册型号' }}</h3>
                <p v-if="mappedProductModels.length">
                  对应产品型号：{{ mappedProductModels.join('、') }}
                </p>
                <p v-else-if="selectedScope?.status === 'active' && selectedScope.registration_model_id">尚未关联产品型号</p>
              </div>
            </div>

            <div v-if="selectedScope" class="registration-scope-controls">
              <el-select v-model="selectedScopeVersionId" filterable aria-label="注册证与版本">
                <el-option v-for="scope in selectedModel.scopes" :key="scope.version_id"
                  :label="registrationScopeLabel(scope)" :value="scope.version_id" />
              </el-select>
              <el-button @click="scopeComparisonVisible = true" :disabled="selectedModel.scopes.length < 2">对比变更</el-button>
              <el-button tag="a" :href="getRegistrationCertificateUrl(selectedScope.version_id)"
                target="_blank" rel="noopener">查看证书</el-button>
              <el-button v-if="selectedScope.source_document_id" tag="a" :icon="View"
                :href="getKnowledgeDocumentPreviewUrl(selectedScope.source_document_id)"
                target="_blank" rel="noopener">查看差异表</el-button>
            </div>
            <el-alert v-if="probeError" :title="probeError" type="error" show-icon :closable="false" />
            <div v-if="selectedScope?.registration_model_id && !probeError && !probeLoading" class="summary-row">
              <span>探头总数 <strong>{{ probeRows.length }}</strong></span>
              <span>已注册 <strong>{{ registeredCount }}</strong></span>
              <span class="danger">未注册 <strong>{{ unregisteredCount }}</strong></span>
              <span>已关联配置项 <strong>{{ linkedConfigCount }}</strong></span>
            </div>

            <el-table
              ref="domesticProbeTable"
              :data="probeRows"
              height="100%"
              v-loading="probeLoading"
              border
              stripe
              :empty-text="probeEmptyText"
              class="probe-table"
            >
              <el-table-column prop="probe_model" label="注册探头型号" min-width="150" />
              <el-table-column prop="probe_master_model" label="基础探头型号" min-width="150">
                <template #default="scope">
                  <span v-if="scope.row.probe_master_id">{{ scope.row.probe_master_model }}</span>
                  <span v-else class="unlinked">未匹配探头主数据</span>
                </template>
              </el-table-column>
              <el-table-column prop="ipn" label="IPN" min-width="115" />
              <el-table-column label="注册状态" width="110" align="center">
                <template #default="scope">
                  <el-tag
                    :type="scope.row.registration_status === 'registered' ? 'success' : 'danger'"
                    effect="plain"
                  >
                    {{ scope.row.registration_status === 'registered' ? '已注册' : '# 未注册' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="config_name" label="基础配置项" min-width="210">
                <template #default="scope">
                  <span v-if="scope.row.config_item_id">{{ scope.row.config_name }}</span>
                  <span v-else class="unlinked">未匹配配置项</span>
                </template>
              </el-table-column>
              <el-table-column prop="source_ref" label="来源位置" min-width="160" />
            </el-table>
          </main>
        </section>
      </el-tab-pane>

      <el-tab-pane label="海外注册" name="overseas">
        <section
          data-testid="overseas-registration-query"
          class="overseas-panel"
          v-loading="overseasMode === 'query' && overseasLoading"
        >
          <el-alert
            v-if="overseasDraftSnapshot"
            type="warning"
            :closable="false"
            show-icon
            class="source-alert"
          >
            <template #title>
              有 1 份海外注册草稿快照尚未发布（{{ overseasDraftSnapshot.source_file_name }} ·
              第 {{ (overseasDraftSnapshot.revision || 0) + 1 }} 版 ·
              {{ overseasDraftSnapshot.relation_count }} 条关系）。
              <template v-if="overseasActiveSnapshot">
                当前查询仍使用已发布快照 #{{ overseasActiveSnapshot.id }}（{{
                  overseasActiveSnapshot.relation_count
                }}
                条关系），发布这份草稿后才会切换。
              </template>
              <template v-else>草稿不参与查询，因此下面结果为空。</template>
            </template>
            <el-button
              type="warning"
              size="small"
              class="overseas-publish-button"
              @click="publishOverseasDraft"
            >
              发布此快照
            </el-button>
            <el-button size="small" class="overseas-discard-button" @click="discardOverseasDraft">
              放弃草稿
            </el-button>
          </el-alert>
          <OverseasRegistrationCompare
            v-if="overseasMode === 'compare'"
            :countries="overseasCountries"
            :initial-country="overseasCountryCode"
            :snapshot-id="overseasActiveSnapshot?.id"
            @open-workbook="openOverseasWorkbook"
          >
            <template #mode-actions>
              <OverseasRegistrationModeActions v-model="overseasMode" @name-mappings="openNameMappings" />
            </template>
          </OverseasRegistrationCompare>
          <OverseasRegistrationVersionCompare
            v-else-if="overseasMode === 'versions'"
            :snapshots="overseasSnapshots"
            :initial-country="isCeScope ? '' : overseasCountryCode"
            :initial-model-keys="isCeScope ? [] : overseasModelKeys"
            @open-workbook="openOverseasWorkbook"
          >
            <template #mode-actions>
              <OverseasRegistrationModeActions v-model="overseasMode" @name-mappings="openNameMappings" />
            </template>
          </OverseasRegistrationVersionCompare>
          <template v-else>
            <div ref="overseasControls">
              <div class="overseas-toolbar">
                <OverseasRegistrationModeActions v-model="overseasMode" @name-mappings="openNameMappings" />
                <el-select
                  v-model="overseasCountryCode"
                  clearable
                  filterable
                  placeholder="全部国家"
                  aria-label="海外注册国家"
                  @change="changeOverseasCountry"
                >
                  <el-option label="CE（欧盟）" value="CE" />
                  <el-option
                    v-for="country in overseasCountries"
                    :key="country.country_code"
                    :label="`${formatOverseasRegistrationCountry(country.country_code)}（${country.relation_count}）`"
                    :value="country.country_code"
                  />
                </el-select>
                <el-select
                  v-model="overseasModelKeys"
                  multiple
                  clearable
                  filterable
                  collapse-tags
                  collapse-tags-tooltip
                  aria-label="注册型号筛选"
                  placeholder="选择注册型号（可多选）"
                  @change="runOverseasQuery"
                >
                  <el-option v-for="model in overseasModelOptions" :key="model.key" :label="model.name" :value="model.key" />
                </el-select>
                <el-input
                  v-model="overseasQuery"
                  clearable
                  placeholder="搜索型号或探头型号"
                  :prefix-icon="Search"
                  @keyup.enter="runOverseasQuery"
                  @clear="runOverseasQuery"
                />
                <el-button type="primary" :icon="Search" @click="runOverseasQuery">
                  查询
                </el-button>
                <el-button v-if="!isCeScope && overseasModelKeys.length" @click="overseasMode = 'versions'">对比所选型号</el-button>
              </div>
              <el-alert v-if="overseasError" :title="overseasError" type="error" show-icon :closable="false" />
              <div class="summary-row">
                <span>查询结果 <strong>{{ overseasTotal }}</strong></span>
                <span>数据范围 <strong>{{ overseasScopeLabel }}</strong></span>
              </div>
            </div>
            <div ref="overseasTableRegion" :style="{ '--registration-table-height': `${overseasTableMaxHeight}px` }">
              <el-table ref="overseasTable" :data="overseasRows"
                :class="{ 'registration-paged-table': overseasTotal > overseasPageSize }"
                max-height="var(--registration-table-height)"
                row-key="id" border stripe :empty-text="overseasError || '当前筛选无海外注册记录'">
                <el-table-column prop="country_code" label="国家/地区" min-width="150">
                  <template #default="scope">{{ formatOverseasRegistrationCountry(scope.row.country_code) }}</template>
                </el-table-column>
                <el-table-column prop="model_name" label="注册型号" min-width="150" show-overflow-tooltip />
                <el-table-column prop="probe_model" label="注册探头型号" min-width="150" show-overflow-tooltip>
                  <template #default="{ row }">{{ row.probe_model || '—' }}</template>
                </el-table-column>
                <el-table-column label="注册状态" width="120" align="center">
                  <template #default="{ row }">
                    <el-tag v-if="row.data_scope === 'ce_reference'" type="success" effect="plain">CE 范围列明</el-tag>
                    <el-tag v-else-if="row.registration_status === 'in_progress'" type="warning" effect="plain">注册中</el-tag>
                    <el-tag v-else type="success" effect="plain">已完成注册</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="数据属性" min-width="150">
                  <template #default="scope">
                    <el-tag v-if="scope.row.data_scope === 'ce_reference'" type="info" effect="plain">受控 CE 原件</el-tag>
                    <el-tag v-else-if="scope.row.data_scope === 'registration_tracking'" type="info" effect="plain">
                      {{ scope.row.tracking_scope_status === 'needs_review' ? '范围待核对' : scope.row.tracking_scope_status === 'model_only' ? '仅列型号' : '新地址跟踪' }}
                    </el-tag>
                    <el-tag v-else type="info" effect="plain">仅注册历史数据</el-tag>
                    <small v-if="scope.row.product_model_id || scope.row.probe_model_id" class="master-link-note">
                      已找到当前基础数据候选
                    </small>
                  </template>
                </el-table-column>
                <el-table-column prop="snapshot_date" label="资料日期" width="120" />
                <el-table-column label="原始材料" width="120" align="center">
                  <template #default="scope">
                    <el-button
                      v-if="scope.row.data_scope === 'ce_reference'"
                      link type="primary" tag="a" target="_blank" rel="noopener"
                      :href="getOverseasCeReferenceUrl(scope.row.ce_page)" :title="scope.row.source_ref"
                    >
                      查看 CE 原件
                    </el-button>
                    <el-button
                      v-else
                      link
                      type="primary"
                      :title="scope.row.source_ref"
                      @click="openOverseasWorkbook(scope.row)"
                    >
                      查看原表
                    </el-button>
                  </template>
                </el-table-column>
              </el-table>
              <el-pagination
                v-if="overseasTotal > overseasPageSize"
                :current-page="overseasPage"
                aria-label="海外注册查询分页"
                :page-size="overseasPageSize"
                :total="overseasTotal"
                layout="prev, pager, next, total"
                class="review-pagination"
                @update:current-page="changeOverseasPage"
              />
            </div>
          </template>
        </section>
      </el-tab-pane>
    </el-tabs>

    <div class="registration-review-entry">
      <el-button @click="reviewCenterVisible = true">待审核</el-button>
    </div>

    <el-drawer
      v-model="reviewCenterVisible"
      title="数据审核与修正"
      size="min(1120px, 100%)"
      append-to-body
    >
        <section
          data-testid="data-review-center"
          class="review-center"
          v-loading="dataReviewLoading"
        >
          <el-alert
            title="原文和原始识别值始终保留；修正后内容作为草稿的有效值，每次修改都会留下记录。"
            type="info"
            :closable="false"
            show-icon
            class="source-alert"
          />
          <div class="review-toolbar">
            <el-select
              v-model="selectedReviewBatchKey"
              placeholder="选择待审核材料"
              aria-label="待审核材料"
              @change="handleReviewBatchChange"
            >
              <el-option
                v-for="batch in dataReviewBatches"
                :key="reviewBatchKey(batch)"
                :label="`${batch.document_title}（${batch.total_count} ${reviewBatchUnit(batch)}）`"
                :value="reviewBatchKey(batch)"
              />
            </el-select>
            <el-select
              v-model="dataReviewStatus"
              clearable
              placeholder="全部审核状态"
              aria-label="审核状态"
              @change="loadDataReviewItems"
            >
              <el-option label="待修正" value="needs_review" />
              <el-option label="已修正" value="corrected" />
              <el-option label="已确认" value="confirmed" />
              <el-option label="自动可用" value="auto_ready" />
              <el-option label="已排除" value="excluded" />
            </el-select>
            <el-input
              v-model="dataReviewQuery"
              clearable
              placeholder="搜索国家、型号、探头或原文位置"
              :prefix-icon="Search"
              @keyup.enter="loadDataReviewItems"
              @clear="loadDataReviewItems"
            />
            <el-button type="primary" :icon="Search" @click="loadDataReviewItems">查询</el-button>
          </div>

          <div v-if="selectedReviewBatch" class="summary-row review-summary">
            <span>{{ reviewRecordLabel(selectedReviewBatch) }} <strong>{{ selectedReviewBatch.total_count }}</strong></span>
            <span class="danger">待修正 <strong>{{ selectedReviewBatch.needs_review_count }}</strong></span>
            <span>已修正 <strong>{{ selectedReviewBatch.corrected_count }}</strong></span>
            <span>已排除 <strong>{{ selectedReviewBatch.excluded_count }}</strong></span>
            <el-tag
              v-if="selectedReviewBatch.batch_status"
              :type="reviewBatchEditable ? 'warning' : 'success'"
              size="small"
              effect="plain"
            >
              {{ reviewBatchEditable ? '草稿 · 可审核修正' : '已发布 · 不可修改' }}
            </el-tag>
            <el-button
              link
              type="primary"
              tag="a"
              :href="selectedReviewBatch.preview_url"
              target="_blank"
              rel="noopener"
            >
              查看原文
            </el-button>
          </div>

          <div
            v-if="reviewIssueSummary && reviewIssueSummary.issues.length"
            class="issue-batch-panel"
            data-testid="issue-batch-panel"
          >
            <div class="issue-batch-head">
              <span class="issue-batch-title">按问题类型批量处理</span>
              <span class="issue-batch-hint">
                一类问题一次处理；每行仍各留一条审核记录，原文不变。
              </span>
              <span v-if="!reviewBatchEditable" class="issue-batch-locked">
                该批次已发布冻结，如需修订请更新源表后重新导入并发布新版本
              </span>
            </div>
            <div class="issue-batch-list">
              <div
                v-for="issue in reviewIssueSummary.issues"
                :key="issue.issue_code"
                class="issue-batch-item"
                :data-testid="`issue-batch-item-${issue.issue_code}`"
              >
                <span class="issue-batch-name">{{ issueLabel(issue.issue_code) }}</span>
                <span class="issue-batch-count">{{ issue.needs_review_count }}</span>
                <el-button
                  size="small"
                  type="primary"
                  plain
                  :disabled="!reviewBatchEditable"
                  :data-testid="`issue-batch-confirm-${issue.issue_code}`"
                  @click="openIssueBatch(issue, 'confirmed')"
                >
                  确认这类
                </el-button>
                <el-button
                  size="small"
                  :disabled="!reviewBatchEditable"
                  :data-testid="`issue-batch-exclude-${issue.issue_code}`"
                  @click="openIssueBatch(issue, 'excluded')"
                >
                  排除这类
                </el-button>
              </div>
            </div>
          </div>

          <el-table
            :data="dataReviewRows"
            border
            stripe
            empty-text="暂无待审核数据"
            class="review-table"
          >
            <el-table-column prop="source_ref" label="原表位置" min-width="155" />
            <el-table-column label="原始识别值" min-width="235">
              <template #default="scope">
                <div v-if="isChunkReviewRow(scope.row)" class="source-values">
                  <span class="review-type-label">识别正文</span>
                  <span class="chunk-content">{{ scope.row.raw_payload.content }}</span>
                </div>
                <div v-else class="source-values">
                  <span>{{ scope.row.raw_payload.jurisdiction_raw || scope.row.raw_payload.jurisdiction_code }}</span>
                  <strong>{{ scope.row.raw_payload.model_raw }}</strong>
                  <span>{{ scope.row.raw_payload.probe_raw }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="修正后内容" min-width="235">
              <template #default="scope">
                <div v-if="isChunkReviewRow(scope.row)" class="source-values effective-values">
                  <span class="review-type-label">识别正文</span>
                  <span class="chunk-content">{{ scope.row.effective_payload.content }}</span>
                </div>
                <div v-else class="source-values effective-values">
                  <span>{{ scope.row.effective_payload.jurisdiction_code }}</span>
                  <strong>{{ scope.row.effective_payload.model_raw }}</strong>
                  <span>{{ scope.row.effective_payload.probe_raw }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="问题/状态" min-width="190">
              <template #default="scope">
                <el-tag :type="reviewStatusType(scope.row.review_status)" effect="plain" size="small">
                  {{ reviewStatusLabel(scope.row.review_status) }}
                </el-tag>
                <div v-if="scope.row.issue_codes.length" class="issue-list">
                  {{ scope.row.issue_codes.map(issueLabel).join('、') }}
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="165" align="center" fixed="right">
              <template #default="scope">
                <el-button
                  v-if="reviewBatchEditable"
                  link
                  type="primary"
                  @click="openDataReviewEditor(scope.row)"
                >
                  审核/修正
                </el-button>
                <span v-else class="review-locked">已发布，需走修订</span>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination
            v-if="dataReviewTotal > dataReviewPageSize"
            v-model:current-page="dataReviewPage"
            :page-size="dataReviewPageSize"
            :total="dataReviewTotal"
            layout="prev, pager, next, total"
            class="review-pagination"
            @current-change="loadDataReviewItems"
          />
        </section>
    </el-drawer>

    <el-dialog v-model="scopeComparisonVisible" :title="`${selectedModel?.model_name || ''} · 注册变更对比`"
      width="min(1100px, 94vw)" append-to-body destroy-on-close>
      <RegistrationScopeComparison v-if="selectedScope && selectedModel.scopes.length > 1"
        :scopes="selectedModel.scopes" :selected-id="selectedScopeVersionId" />
    </el-dialog>

    <el-dialog v-model="historyExpanded" title="注册资料版本" width="min(900px, 90vw)" append-to-body>
    <section
      data-testid="registration-package-history"
      class="package-history"
      v-loading="packageLoading"
    >
      <div class="package-heading">
        <div>
          <h3>注册资料版本</h3>
          <p>共 {{ packageGroups.length }} 个注册资料包；注册证与差异表成对留存版本。</p>
        </div>
      </div>
      <div class="package-list">
        <el-empty
          v-if="!packageLoading && packageGroups.length === 0"
          description="暂无注册资料版本"
          :image-size="52"
        />
        <article v-for="group in packageGroups" :key="group.id" class="package-card">
        <div class="package-title">
          <div class="package-identity">
            <strong>{{ group.display_name }}</strong>
            <span>
              {{ group.country_code }} · {{ group.unit_code }} ·
              {{ group.registration_number || '未登记注册证号' }}
            </span>
          </div>
          <div class="package-state">
            <el-tag :type="group.is_enabled ? 'success' : 'info'" effect="plain">
              {{ group.is_enabled ? '已启用' : '未启用' }}
            </el-tag>
            <el-button size="small" @click="handleTogglePackageEnabled(group)">
              {{ group.is_enabled ? '停用' : '启用' }}
            </el-button>
          </div>
        </div>
        <el-collapse>
          <el-collapse-item
            v-for="version in group.versions"
            :key="version.id"
            :name="version.id"
          >
            <template #title>
              <div class="version-title">
                <span>第 {{ version.version_no }} 版</span>
                <el-tag
                  :type="version.status === 'active' ? 'success' : version.status === 'draft' ? 'warning' : 'info'"
                  size="small"
                  effect="plain"
                >
                  {{ version.status === 'active' ? '正式版本' : version.status === 'draft' ? '待确认草稿' : '历史版本' }}
                </el-tag>
                <span class="version-counts">
                  {{ version.model_count }} 型号 · {{ version.probe_count }} 探头 ·
                  {{ version.matrix_count }} 关系
                </span>
              </div>
            </template>
            <div class="version-body">
              <div class="material-actions">
                <el-button
                  v-if="version.status === 'draft'"
                  type="warning"
                  @click="openDraftReview(group, version)"
                >
                  继续确认并发布
                </el-button>
                <el-button
                  tag="a"
                  :href="version.certificate.preview_url"
                  target="_blank"
                  rel="noopener"
                  :icon="View"
                >
                  {{ primaryCertificateLabel(version.certificate.title) }}
                </el-button>
                <el-button
                  v-for="document in version.supporting_documents"
                  :key="`${version.id}-${document.document_id}`"
                  tag="a"
                  :href="document.preview_url"
                  target="_blank"
                  rel="noopener"
                  :icon="View"
                >
                  {{ supportingDocumentLabel(document.role) }}
                </el-button>
                <el-button
                  :icon="View"
                  @click="openArtifactPreview(version, 'difference')"
                >
                  查看差异表
                </el-button>
              </div>
              <p class="material-versions">
                注册证：{{ version.certificate.version || '未标版本' }}；
                差异表：{{ version.difference.version || '未标版本' }}
              </p>
              <p v-if="version.supporting_documents?.length" class="material-versions">
                共同使用：{{ version.supporting_documents.map(document => document.title).join('、') }}
              </p>
              <div v-if="version.diff.kind === 'baseline'" class="baseline-note">
                基线版本：{{ version.diff.summary.models }} 个型号、
                {{ version.diff.summary.probes }} 个探头、
                {{ version.diff.summary.relations }} 条关系。
              </div>
              <div v-else class="change-summary">
                <strong>变更摘要</strong>
                <span>新增型号 {{ version.diff.summary.models_added }}</span>
                <span>删除型号 {{ version.diff.summary.models_removed }}</span>
                <span>探头 IPN 变化 {{ version.diff.summary.probe_ipn_changed }}</span>
                <span>型号通道数变化 {{ version.diff.summary.model_channel_count_changed || 0 }}</span>
                <span>注册状态变化 {{ version.diff.summary.registration_status_changed }}</span>
                <span v-if="version.diff.documents?.certificate_changed">注册证文件已变化</span>
                <span v-if="version.diff.documents?.difference_changed">注册差异表文件已变化</span>
              </div>
              <el-table
                v-if="version.diff.registration_status_changes?.length"
                :data="version.diff.registration_status_changes"
                size="small"
                border
                class="change-table"
              >
                <el-table-column prop="model" label="型号" />
                <el-table-column prop="probe" label="探头" />
                <el-table-column prop="from" label="变更前" />
                <el-table-column prop="to" label="变更后" />
              </el-table>
              <p v-if="version.change_note" class="change-note">
                更新说明：{{ version.change_note }}
              </p>
            </div>
          </el-collapse-item>
        </el-collapse>
        </article>
      </div>
    </section>

    </el-dialog>

    <el-dialog
      v-model="nameMappingVisible"
      title="海外名称映射（编辑一次，后续导入自动沿用）"
      width="780px"
      :close-on-click-modal="false"
    >
      <el-alert
        title="登记「原表写法 → 系统名称」。只影响系统内的解析结果，不会改写受控原件。"
        type="info"
        :closable="false"
        show-icon
        class="dialog-alert"
      />
      <div class="mapping-form">
        <el-select v-model="nameMappingForm.entity_type" aria-label="映射类型">
          <el-option label="探头" value="probe" />
          <el-option label="机型" value="model" />
        </el-select>
        <el-input v-model="nameMappingForm.source_name" placeholder="原表写法，如 X4-12" />
        <el-input v-model="nameMappingForm.target_name" placeholder="系统名称，如 X4-12L" />
        <el-input v-model="nameMappingForm.confirmed_by" placeholder="确认人（必填）" />
        <el-button type="primary" :loading="nameMappingSaving" @click="saveNameMapping">
          登记
        </el-button>
      </div>
      <el-table
        :data="nameMappings"
        border
        stripe
        empty-text="暂无名称映射"
        max-height="320px"
      >
        <el-table-column label="类型" width="86">
          <template #default="scope">
            {{ scope.row.entity_type === 'probe' ? '探头' : '机型' }}
          </template>
        </el-table-column>
        <el-table-column prop="source_name" label="原表写法" min-width="130" />
        <el-table-column prop="target_name" label="系统名称" min-width="130" />
        <el-table-column prop="confirmed_by" label="确认人" width="110" />
        <el-table-column prop="change_note" label="备注" min-width="150" />
        <el-table-column label="操作" width="86" align="center">
          <template #default="scope">
            <el-button link type="danger" @click="removeNameMapping(scope.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button
          v-if="overseasRebuildAvailable"
          :loading="overseasRebuilding"
          title="按当前解析规则和已确认名称映射生成待发布草稿"
          @click="rebuildOverseasDraft"
        >
          基于此快照重建草稿
        </el-button>
        <el-button @click="nameMappingVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="artifactPreviewVisible"
      :title="artifactPreviewTitle"
      width="86%"
      top="5vh"
      :close-on-click-modal="false"
      @opened="scrollToArtifactReference"
      @close="artifactPreviewRequest++"
    >
      <div ref="artifactPreviewContent" v-loading="artifactPreviewLoading" class="artifact-preview">
        <p v-if="artifactPreviewLocation" class="artifact-preview-location">
          原表位置 <strong>{{ artifactPreviewLocation.ref }}</strong>
        </p>
        <el-tabs v-if="artifactPreview.sheets.length" v-model="artifactPreviewSheet" @tab-change="scrollToArtifactReference">
          <el-tab-pane
            v-for="sheet in artifactPreview.sheets"
            :key="sheet.name"
            :label="`${sheet.name}（${sheet.rows.length} 行）`"
            :name="sheet.name"
          >
            <el-alert
              v-if="sheet.truncated"
              title="此处仅显示部分行或列，完整内容可下载原件查看。"
              type="warning"
              :closable="false"
              class="dialog-alert"
            />
            <div class="artifact-preview-scroll">
              <table class="artifact-preview-table">
                <tbody>
                  <tr v-for="(row, rowIndex) in sheet.rows" :key="rowIndex"
                    :class="{ 'artifact-preview-reference-row': isArtifactReferenceRow(sheet, rowIndex) }">
                    <th scope="row">{{ (sheet.row_start || 1) + rowIndex }}</th>
                    <td v-for="(cell, cellIndex) in row" :key="cellIndex">{{ cell }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </el-tab-pane>
        </el-tabs>
        <el-empty
          v-else-if="!artifactPreviewLoading"
          description="该原件没有可预览的工作表"
          :image-size="56"
        />
      </div>
      <template #footer>
        <span class="artifact-preview-name">{{ artifactPreview.file_name }}</span>
        <el-button @click="artifactPreviewVisible = false">关闭</el-button>
        <el-button v-if="artifactPreviewTarget?.versionId" link type="primary" @click="openArtifactLocally('reveal')">
          在访达中显示
        </el-button>
        <el-button v-if="artifactPreviewTarget?.versionId" link type="primary" @click="openArtifactLocally('open')">
          本机打开
        </el-button>
        <el-button
          v-if="artifactPreviewDownloadUrl"
          type="primary"
          tag="a"
          :href="artifactPreviewDownloadUrl"
          target="_blank"
          rel="noopener"
        >
          下载原件
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="dataReviewDialogVisible"
      title="审核与修正提取结果"
      width="680px"
      :close-on-click-modal="false"
    >
      <el-alert
        v-if="editingReviewItem && !isChunkReviewRow(editingReviewItem)"
        :title="`原始识别值：${editingReviewItem.raw_payload.model_raw || '-'} / ${editingReviewItem.raw_payload.probe_raw || '-'}`"
        type="info"
        :closable="false"
        class="dialog-alert"
      />
      <el-alert
        v-else-if="editingReviewItem"
        :title="`原始识别正文：${editingReviewItem.raw_payload.content || '-'}`"
        type="info"
        :closable="false"
        class="dialog-alert"
      />
      <el-form :model="dataReviewForm" label-width="100px">
        <el-form-item v-if="isChunkReviewRow(editingReviewItem)" label="识别正文">
          <el-input v-model="dataReviewForm.content" type="textarea" :rows="6" />
        </el-form-item>
        <div v-else class="form-grid">
          <el-form-item label="国家代码">
            <el-input v-model="dataReviewForm.jurisdiction_code" maxlength="2" />
          </el-form-item>
          <el-form-item label="注册状态">
            <el-select v-model="dataReviewForm.registration_status">
              <el-option label="已完成注册" value="completed" />
              <el-option label="进行中" value="in_progress" />
              <el-option label="不需注册" value="not_required" />
              <el-option label="暂停/失败" value="suspended" />
            </el-select>
          </el-form-item>
          <el-form-item label="机型">
            <el-input v-model="dataReviewForm.model_raw" />
          </el-form-item>
          <el-form-item label="探头型号">
            <el-input v-model="dataReviewForm.probe_raw" />
          </el-form-item>
        </div>
        <el-form-item label="修改人">
          <el-input v-model="dataReviewChangedBy" placeholder="姓名或工号" />
        </el-form-item>
        <el-form-item label="修正说明">
          <el-input
            v-model="dataReviewChangeNote"
            type="textarea"
            :rows="2"
            placeholder="如：OCR 将 VINNO 识别为 VINNNO"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dataReviewDialogVisible = false">取消</el-button>
        <el-button type="danger" plain :loading="dataReviewSaving" @click="saveDataReview('excluded')">
          排除此行
        </el-button>
        <el-button type="success" :loading="dataReviewSaving" @click="saveDataReview('corrected')">
          保存修正
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="issueBatchDialogVisible"
      :title="issueBatchTitle"
      width="760px"
      data-testid="issue-batch-dialog"
    >
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="批量动作不会改动原文与识别值，只会给命中的每一行各写一条审核记录；未确认前不写入。"
      />
      <template v-if="issueBatchPreview">
        <p class="issue-batch-summary" data-testid="issue-batch-summary">
          本批共 {{ issueBatchPreview.needs_review_total }} 行待修正，本次将处理
          <strong>{{ issueBatchPreview.matched }}</strong> 行（同一行可能带多个问题类型）。
        </p>
        <el-table
          :data="issueBatchPreview.items"
          border
          stripe
          size="small"
          max-height="300"
          class="review-table"
        >
          <el-table-column prop="source_ref" label="原表位置" min-width="150" />
          <el-table-column prop="jurisdiction_name" label="国家/地区" width="110" />
          <el-table-column prop="model_raw" label="机型（原文）" min-width="180" />
          <el-table-column prop="probe_raw" label="探头（原文）" min-width="180" />
        </el-table>
        <el-form label-width="90px" class="issue-batch-form">
          <el-form-item label="修改人" required>
            <el-input
              v-model="issueBatchChangedBy"
              placeholder="姓名或工号，会写进审核记录"
              data-testid="issue-batch-changed-by"
            />
          </el-form-item>
          <el-form-item label="批量说明">
            <el-input
              v-model="issueBatchChangeNote"
              placeholder="留空则自动写成「批量确认｜问题类型：…｜本次 N 条」"
            />
          </el-form-item>
          <el-form-item
            v-if="issueBatchPreview.requires_confirm_count"
            label="确认条数"
            required
          >
            <el-input
              v-model="issueBatchConfirmCount"
              :placeholder="`超过 ${issueBatchPreview.limit} 条需输入 ${issueBatchPreview.matched}`"
              data-testid="issue-batch-confirm-count"
            />
          </el-form-item>
        </el-form>
      </template>
      <template #footer>
        <el-button @click="issueBatchDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="issueBatchLoading"
          data-testid="issue-batch-apply"
          @click="applyIssueBatch"
        >
          确认写入 {{ issueBatchPreview?.matched ?? 0 }} 条
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="packageDialogVisible"
      title="新增注册资料包"
      width="760px"
      :close-on-click-modal="false"
    >
      <el-alert
        title="注册证文件和注册差异表必须成对提交；先生成草稿，确认机型映射后才会发布。"
        type="warning"
        :closable="false"
        show-icon
        class="dialog-alert"
      />
      <el-form v-if="!draftReview" :model="packageForm" label-width="120px">
        <div class="upload-grid">
          <el-form-item label="注册证文件">
            <el-upload
              action="#"
              :auto-upload="false"
              :limit="1"
              accept=".pdf,application/pdf"
              :on-change="handleCertificateChange"
              :on-remove="handleCertificateRemove"
            >
              <el-button :icon="UploadFilled">选择 PDF</el-button>
            </el-upload>
          </el-form-item>
          <el-form-item label="注册差异表">
            <el-upload
              action="#"
              :auto-upload="false"
              :limit="1"
              accept=".xlsx,.xlsm"
              :on-change="handleDifferenceChange"
              :on-remove="handleDifferenceRemove"
            >
              <el-button :icon="UploadFilled">选择 Excel</el-button>
            </el-upload>
          </el-form-item>
        </div>
        <div v-if="certificatePreviewMessage || differencePreviewMessage" class="file-preview-messages" aria-live="polite">
          <p v-if="certificatePreviewMessage">{{ certificatePreviewMessage }}</p>
          <p v-if="differencePreviewMessage">{{ differencePreviewMessage }}</p>
        </div>
        <div class="form-grid">
          <el-form-item label="国家">
            <el-select v-model="packageForm.country_code" disabled>
              <el-option label="中国 / CN" value="CN" />
            </el-select>
          </el-form-item>
          <el-form-item label="注册单元标识">
            <el-input v-model="packageForm.unit_code" placeholder="如 V10-CS-2026" />
          </el-form-item>
          <el-form-item label="资料包名称">
            <el-input v-model="packageForm.display_name" placeholder="如 V10 系列长沙注册" />
          </el-form-item>
          <el-form-item label="产品系列">
            <el-input v-model="packageForm.product_series" placeholder="如 V10" />
          </el-form-item>
          <el-form-item label="注册证号">
            <el-input v-model="packageForm.registration_number" />
          </el-form-item>
          <el-form-item label="生效日期">
            <el-date-picker v-model="packageForm.effective_date" type="date" value-format="YYYY-MM-DD" />
          </el-form-item>
          <el-form-item label="注册证版本">
            <el-input v-model="packageForm.certificate_version" placeholder="日期或文件版本" />
          </el-form-item>
          <el-form-item label="差异表版本">
            <el-input v-model="packageForm.difference_version" placeholder="日期或文件版本" />
          </el-form-item>
        </div>
        <el-form-item label="确认人">
          <el-input v-model="packageForm.confirmed_by" placeholder="填写你的姓名或工号" />
        </el-form-item>
        <el-form-item label="更新说明">
          <el-input v-model="packageForm.change_note" type="textarea" :rows="2" />
        </el-form-item>

      </el-form>

      <div v-else class="mapping-review">
        <div class="review-heading">
          <div>
            <h3>机型映射确认</h3>
            <p>
              已解析 {{ draftReview.model_count }} 个注册型号、
              {{ draftReview.probe_count }} 个探头；以下映射只对本注册证生效。
            </p>
          </div>
          <el-tag type="warning" effect="plain">待发布</el-tag>
        </div>
        <el-table :data="draftReview.mappings" border size="small" empty-text="未自动匹配到产品机型">
          <el-table-column prop="product_model_name" label="产品机型" min-width="180" />
          <el-table-column label="注册基础型号" min-width="210">
            <template #default="scope">
              <el-select v-model="scope.row.registration_model_name" style="width: 100%">
                <el-option
                  v-for="model in draftReview.registration_models"
                  :key="model.id"
                  :label="model.model_name"
                  :value="model.model_name"
                />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column prop="mapping_type" label="匹配方式" width="140" />
        </el-table>
        <el-alert
          v-if="!draftReview.mappings?.length"
          title="没有自动匹配到产品机型，当前草稿不能发布；请先在产品型号中补齐基础型号或衍生型号关系。"
          type="error"
          :closable="false"
          show-icon
          class="mapping-alert"
        />
      </div>

      <template #footer>
        <el-button @click="packageDialogVisible = false">关闭</el-button>
        <el-button v-if="!draftReview" type="primary" :loading="staging" @click="handleStagePackage">
          解析并生成草稿
        </el-button>
        <el-button
          v-else
          type="success"
          :loading="publishing"
          :disabled="!draftReview.mappings?.length"
          @click="handlePublishPackage"
        >
          发布正式版本
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { formatOverseasRegistrationCountry, isOverseasNewAddress } from '../utils/countryNames.js'
import { registrationModelOptions } from '../utils/overseasRegistrationModels.js'
import OverseasRegistrationCompare from '../components/OverseasRegistrationCompare.vue'
import OverseasRegistrationVersionCompare from '../components/OverseasRegistrationVersionCompare.vue'
import OverseasRegistrationModeActions from '../components/OverseasRegistrationModeActions.vue'
import RegistrationScopeComparison from '../components/RegistrationScopeComparison.vue'
import { registrationScopeLabel } from '../utils/registrationScopeComparison'
import { groupRegistrationModelsBySeries } from '../utils/registrationModelSeries'
import { useRegistrationTableViewport } from '../utils/useRegistrationTableViewport'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowRight, Plus, Search, UploadFilled, View } from '@element-plus/icons-vue'
import {
  getConfiguredRegistrationModels,
  getKnowledgeDocumentPreviewUrl,
  getDataReviewBatches,
  getDataReviewItems,
  getDataReviewIssueSummary,
  batchConfirmDataReviewItems,
  getRegistrationCertificateUrl,
  getRegistrationModelCatalog,
  getRegistrationModelProbes,
  getRegistrationDifferenceSummary,
  getRegistrationArtifactSheets,
  getRegistrationPackageMappings,
  getRegistrationPackages,
  getRegistrationPackageVersions,
  openRegistrationArtifactLocally,
  getOverseasRegistrationCountries,
  getOverseasCeReferenceUrl,
  getOverseasRegistrationModels,
  getOverseasRegistrationRelations,
  getOverseasRegistrationSnapshots,
  getOverseasRegistrationWorkbook,
  getOverseasNameMappings,
  saveOverseasNameMapping,
  deleteOverseasNameMapping,
  publishOverseasRegistrationSnapshot,
  rebuildOverseasRegistrationDraft,
  discardOverseasRegistrationDraft,
  updateDataReviewItem,
  publishRegistrationPackageVersion,
  setRegistrationPackageEnabled,
  previewRegistrationPackageFile,
  stageRegistrationPackageDraft,
  updateRegistrationPackageMappings
} from '../api/data'

const DOMESTIC_COUNTRY_CODE = 'CN'
const modelQuery = ref('')
const appliedModelQuery = ref('')
const models = ref([])
const selectedModelKey = ref('')
const openBrowseSeries = ref(null)
const closedSearchSeries = ref(new Set())
const domesticModelSeries = computed(() => groupRegistrationModelsBySeries(models.value))
const selectedSeriesKey = computed(() => domesticModelSeries.value.find(series =>
  series.models.some(model => model.model_key === selectedModelKey.value)
)?.key)
const expandedDomesticSeries = computed(() => {
  if (appliedModelQuery.value) {
    return new Set(domesticModelSeries.value.map(series => series.key).filter(key => !closedSearchSeries.value.has(key)))
  }
  return openBrowseSeries.value ?? new Set(selectedSeriesKey.value ? [selectedSeriesKey.value] : [])
})
const toggleDomesticSeries = key => {
  if (appliedModelQuery.value) {
    if (closedSearchSeries.value.has(key)) closedSearchSeries.value.delete(key)
    else closedSearchSeries.value.add(key)
    return
  }
  const open = new Set(expandedDomesticSeries.value)
  if (open.has(key)) open.delete(key)
  else open.add(key)
  openBrowseSeries.value = open
}
const selectedScopeVersionId = ref(null)
const scopeComparisonVisible = ref(false)
const probeRows = ref([])
const domesticProbeTable = ref(null)
const productMappings = ref([])
const modelLoading = ref(false)
let modelRequest = 0
const probeLoading = ref(false)
const probeError = ref('')
const packageLoading = ref(false)
const packageGroups = ref([])
const historyExpanded = ref(false)
const registrationMarket = ref('domestic')
const domesticView = ref('summary')
const reviewCenterVisible = ref(false)
const selectedPackageVersionId = ref(null)
const differenceSummary = ref({ total_models: 0, total_probes: 0, all_applicable_probes: 0, different_probes: 0, models: [] })
const differenceQuery = ref('')
const differenceProbeFilter = ref('')
const differenceLoading = ref(false)
const packageDialogVisible = ref(false)
const certificateFile = ref(null)
const differenceFile = ref(null)
const staging = ref(false)
const certificatePreviewMessage = ref('')
const differencePreviewMessage = ref('')
let certificatePreviewSequence = 0
let differencePreviewSequence = 0
let certificateAutofill = {}
const publishing = ref(false)
const overseasLoading = ref(false)
const overseasError = ref('')
const overseasMode = ref('query')
const overseasCountries = ref([])
const overseasCountryCode = ref('CE')
const isCeScope = computed(() => overseasCountryCode.value === 'CE')
const overseasScopeLabel = computed(() => {
  if (isCeScope.value) return '受控 CE 注册范围'
  if (isOverseasNewAddress(overseasCountryCode.value)) return '新地址跟踪'
  return overseasCountryCode.value ? '注册历史' : '注册历史与在办跟踪'
})
const overseasModels = ref([])
const overseasModelKeys = ref([])
const overseasModelOptions = computed(() => registrationModelOptions(
  overseasModels.value,
  overseasCountryCode.value ? [overseasCountryCode.value] : overseasCountries.value.map(country => country.country_code)
))
const overseasQuery = ref('')
const overseasAppliedQuery = ref('')
const overseasRows = ref([])
const overseasTotal = ref(0)
const overseasPage = ref(1)
const overseasPageSize = 100
const overseasControls = ref(null)
const overseasTableRegion = ref(null)
const overseasTable = ref(null)
const overseasTableMaxHeight = useRegistrationTableViewport({
  region: overseasTableRegion, controls: overseasControls, table: overseasTable,
  page: overseasPage, rows: overseasRows
})
watch(probeRows, () => domesticProbeTable.value?.setScrollTop(0), { flush: 'post' })
let overseasQuerySequence = 0
const dataReviewLoading = ref(false)
const dataReviewBatches = ref([])
const selectedReviewBatchKey = ref('')
const dataReviewStatus = ref('needs_review')
const dataReviewQuery = ref('')
const dataReviewRows = ref([])
const dataReviewTotal = ref(0)
const dataReviewPage = ref(1)
const dataReviewPageSize = 50
const dataReviewDialogVisible = ref(false)
const dataReviewSaving = ref(false)
const editingReviewItem = ref(null)
const dataReviewForm = ref({})
const dataReviewChangedBy = ref('product_owner')
const dataReviewChangeNote = ref('')
// 按问题类型批量处理：一个待修正行常带多个问题码，所以同一行会在多个类型下各计一次。
const reviewIssueSummary = ref(null)
const issueBatchDialogVisible = ref(false)
const issueBatchPreview = ref(null)
const issueBatchLoading = ref(false)
const issueBatchStatus = ref('confirmed')
const issueBatchIssueCode = ref('')
const issueBatchChangedBy = ref('product_owner')
const issueBatchChangeNote = ref('')
const issueBatchConfirmCount = ref('')
const draftReview = ref(null)
const newPackageForm = () => ({
  country_code: 'CN',
  unit_code: '',
  display_name: '',
  product_series: '',
  registration_number: '',
  certificate_version: '',
  difference_version: '',
  confirmed_by: '',
  change_note: '',
  effective_date: ''
})
const packageForm = ref(newPackageForm())

const selectedModel = computed(() => models.value.find(model => model.model_key === selectedModelKey.value))
const selectedScope = computed(() =>
  selectedModel.value?.scopes.find(scope => scope.version_id === selectedScopeVersionId.value)
)
const selectedRegistrationRowId = computed(() => selectedScope.value?.registration_model_id)
const mappedProductModels = computed(() => productMappings.value
  .filter(item => item.registration_model_id === selectedRegistrationRowId.value)
  .map(item => item.product_model_name))
const probeEmptyText = computed(() => {
  if (!selectedScope.value) return '请选择注册型号'
  return selectedRegistrationRowId.value ? '暂无该版本的探头记录' : '该版本未列出此型号'
})
const registeredCount = computed(() => probeRows.value.filter(row => row.registration_status === 'registered').length)
const unregisteredCount = computed(() => probeRows.value.filter(row => row.registration_status === 'unregistered').length)
const linkedConfigCount = computed(() => probeRows.value.filter(row => row.config_item_id).length)
const currentPackageGroups = computed(() => packageGroups.value.filter(group => group.current_version))
const selectedPackageGroup = computed(() => currentPackageGroups.value.find(
  group => group.current_version.id === selectedPackageVersionId.value
))
// 差异探头反查：从各机型的「不适用探头」汇总出 探头 → 受影响机型。
const differenceProbeOptions = computed(() => {
  const byProbe = new Map()
  for (const model of differenceSummary.value.models) {
    for (const probe of model.unregistered_probes) {
      if (!byProbe.has(probe.probe_model)) {
        byProbe.set(probe.probe_model, { probe_model: probe.probe_model, models: [] })
      }
      byProbe.get(probe.probe_model).models.push(model.model_name)
    }
  }
  return [...byProbe.values()].sort(
    (left, right) => right.models.length - left.models.length
      || left.probe_model.localeCompare(right.probe_model)
  )
})
// 下拉只给「型号（受影响机型数）」：IPN 没有决策价值，
// "影响 N 个机型"这类说明也不必写在每一项里，标题与筛选控件本身已交代口径
const differenceProbeOptionLabel = option => (
  `${option.probe_model}（${option.models.length}）`
)
const isLastProbe = (probes, index) => index === probes.length - 1
const filteredDifferenceModels = computed(() => {
  const query = differenceQuery.value.trim().toLowerCase()
  const probeFilter = differenceProbeFilter.value
  return differenceSummary.value.models.filter((model) => {
    if (probeFilter
      && !model.unregistered_probes.some(probe => probe.probe_model === probeFilter)) {
      return false
    }
    if (query && !model.model_name.toLowerCase().includes(query)) return false
    return true
  })
})
// 每行 6 个机型、合并成一个块：原表截图是一块 3 个机型，页面再把两块并排，
// 结果一行出现两套"型号/差异"行标签、还多一条块间距。合并后行标签只留一套，
// 同样的页宽下每个机型反而更宽（少的那个标签列宽度直接还给机型列）。
const DIFFERENCE_MODELS_PER_ROW = 6
const differenceTableGroups = computed(() => {
  const groups = []
  for (let index = 0; index < filteredDifferenceModels.value.length; index += DIFFERENCE_MODELS_PER_ROW) {
    groups.push(filteredDifferenceModels.value.slice(index, index + DIFFERENCE_MODELS_PER_ROW))
  }
  return groups
})
// 全部适用/存在差异以差异对象（探头）为准：所有机型必然有差异，按机型统计没有信息量。
const allApplicableProbeCount = computed(() => differenceSummary.value.all_applicable_probes)
const differenceProbeCount = computed(() => differenceSummary.value.different_probes)

// 原件在线预览：浏览器无法内嵌渲染 xlsx，改为应用内读取工作表后自行画表；下载地址保持不变。
const ARTIFACT_PREVIEW_LABEL = { certificate: '注册证', difference: '差异表' }
const artifactPreviewVisible = ref(false)
const artifactPreviewLoading = ref(false)
const artifactPreviewTitle = ref('原件预览')
const artifactPreviewDownloadUrl = ref('')
const artifactPreviewSheet = ref('')
const artifactPreview = ref({ file_name: '', sheets: [] })
const artifactPreviewTarget = ref(null)
const artifactPreviewLocation = ref(null)
const artifactPreviewContent = ref(null)
let artifactPreviewRequest = 0

const isArtifactReferenceRow = (sheet, rowIndex) => artifactPreviewLocation.value?.sheet === sheet.name
  && artifactPreviewLocation.value.row === (sheet.row_start || 1) + rowIndex

const scrollToArtifactReference = async () => {
  await nextTick()
  const location = artifactPreviewLocation.value
  if (location?.sheet !== artifactPreviewSheet.value) return
  artifactPreviewContent.value?.querySelector('.artifact-preview-reference-row')
    ?.scrollIntoView({ block: 'center', inline: 'nearest' })
}

const openWorkbookPreview = async ({ title, target, location, load, downloadUrl }) => {
  const request = ++artifactPreviewRequest
  artifactPreviewTitle.value = title
  artifactPreviewDownloadUrl.value = ''
  artifactPreviewTarget.value = target
  artifactPreviewLocation.value = location
  artifactPreviewVisible.value = true
  artifactPreviewLoading.value = true
  artifactPreview.value = { file_name: '', sheets: [] }
  artifactPreviewSheet.value = ''
  try {
    const result = await load()
    if (request !== artifactPreviewRequest) return
    artifactPreview.value = result
    artifactPreviewSheet.value = result.sheets.find(sheet => sheet.name === location?.sheet)?.name
      || result.sheets[0]?.name || ''
    artifactPreviewDownloadUrl.value = downloadUrl(result)
    await scrollToArtifactReference()
  } catch (error) {
    if (request !== artifactPreviewRequest) return
    artifactPreviewVisible.value = false
    ElMessage.error(error?.response?.data?.detail || '原件在线预览失败，请下载原件查看')
  } finally {
    if (request === artifactPreviewRequest) artifactPreviewLoading.value = false
  }
}

const openArtifactPreview = (version, artifactType) => {
  const artifact = artifactType === 'certificate' ? version?.certificate : version?.difference
  if (!artifact) return
  return openWorkbookPreview({
    title: `${ARTIFACT_PREVIEW_LABEL[artifactType] || '原件'}预览`,
    target: { versionId: version.id, artifactType },
    location: null,
    load: () => getRegistrationArtifactSheets(version.id, artifactType),
    downloadUrl: () => artifact.preview_url
  })
}

const openOverseasWorkbook = ({ snapshot_id: snapshotId, source_document_id: documentId, source_ref, source_refs }) => {
  const ref = (source_refs?.[0] || source_ref || '').split('|', 1)[0]
  const match = ref.match(/^(.+)!\$?[A-Z]+\$?(\d+)(?::\$?[A-Z]+\$?\d+)?$/i)
  const location = match ? { sheet: match[1], row: Number(match[2]), ref } : null
  return openWorkbookPreview({
    title: '海外注册原表',
    target: null,
    location,
    load: () => getOverseasRegistrationWorkbook(snapshotId, location ? { sheet: location.sheet, row: location.row } : {}),
    downloadUrl: result => `${getKnowledgeDocumentPreviewUrl(documentId)}?version_id=${result.source_sha256}`
  })
}

// 后端就跑在本机，因此可直接调用系统默认程序打开原件（仅本机请求有效）。
const openArtifactLocally = async (mode) => {
  const { versionId, artifactType } = artifactPreviewTarget.value
  if (!versionId || !artifactType) return
  try {
    const result = await openRegistrationArtifactLocally(versionId, artifactType, mode)
    ElMessage.success(
      mode === 'reveal'
        ? `已在访达中定位 ${result.file_name}`
        : `已在本机打开 ${result.file_name}`
    )
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '本机打开失败')
  }
}
const reviewBatchKey = batch => `${batch.data_type}:${batch.batch_id}`
const isChunkReviewRow = row => row?.data_type === 'knowledge_document_chunk'
const reviewBatchUnit = batch => isChunkReviewRow(batch) ? '段' : '行'
const reviewRecordLabel = batch => isChunkReviewRow(batch) ? '原文段落' : '原表行'
const selectedReviewBatch = computed(() => dataReviewBatches.value.find(
  batch => reviewBatchKey(batch) === selectedReviewBatchKey.value
))
// 已发布的快照是冻结的正式版本，后端会拒绝修改（"已发布数据需先创建新修订草稿"），
// 所以界面必须先把这件事说清楚，而不是让用户点了才报错。
const reviewBatchEditable = computed(() => {
  const status = selectedReviewBatch.value?.batch_status
  return !status || status === 'draft'
})
const reviewStatusLabel = status => ({
  auto_ready: '自动可用',
  needs_review: '待修正',
  corrected: '已修正',
  confirmed: '已确认',
  excluded: '已排除'
}[status] || status)
const reviewStatusType = status => ({
  auto_ready: 'success',
  needs_review: 'warning',
  corrected: 'primary',
  confirmed: 'success',
  excluded: 'info'
}[status] || 'info')
const issueLabel = issue => ({
  jurisdiction_requires_mapping: '国家待匹配',
  non_final_status: '尚未拿证（进行中/新地址）',
  // 作者已经写下的结论：只留记录，不是待办事项
  registration_not_required: '该国无需注册',
  registration_failed: '注册未成功',
  registration_suspended: '注册已暂停/停止',
  narrative_rule_requires_review: '含说明性文字',
  model_scope_requires_expansion: '机型范围待展开',
  model_name_requires_review: '机型名称待修正',
  probe_scope_not_explicit: '探头范围不明确',
  complex_probe_mapping: '探头表述需拆分',
  probe_name_requires_review: '探头名称待修正'
}[issue] || issue)

const primaryCertificateLabel = title => title?.includes('变更') ? '查看变更文件' : '查看注册证'
const supportingDocumentLabel = role => role === 'original_certificate' ? '查看原注册证' : '查看关联变更文件'

// 海外快照有「草稿 / 生效 / 历史」三态；关系查询只认生效快照，
// 所以界面必须把草稿暴露出来，否则导入完就查不到东西、也不知道为什么。
const overseasSnapshots = ref([])
const overseasDraftSnapshot = computed(
  () => overseasSnapshots.value.find(snapshot => snapshot.status === 'draft') || null
)
const overseasActiveSnapshot = computed(
  () => overseasSnapshots.value.find(snapshot => snapshot.status === 'active') || null
)
// 同一份原件已经有一版待发布草稿时，不再重复重建，避免同时挂着两份草稿。
const overseasRebuildAvailable = computed(
  () =>
    Boolean(overseasActiveSnapshot.value) &&
    !(
      overseasDraftSnapshot.value &&
      overseasDraftSnapshot.value.source_document_id ===
        overseasActiveSnapshot.value.source_document_id
    )
)
const overseasRebuilding = ref(false)

const loadOverseasSnapshots = async () => {
  try {
    const result = await getOverseasRegistrationSnapshots()
    overseasSnapshots.value = result.items || []
  } catch {
    overseasSnapshots.value = []
  }
}

// 名称映射：原表写法 → 系统名称。登记一次，后续导入自动套用，不再重复问人。
const nameMappingVisible = ref(false)
const nameMappingSaving = ref(false)
const nameMappings = ref([])
const nameMappingForm = ref({
  entity_type: 'probe',
  source_name: '',
  target_name: '',
  confirmed_by: ''
})

const loadNameMappings = async () => {
  try {
    const result = await getOverseasNameMappings()
    nameMappings.value = result.items || []
  } catch {
    nameMappings.value = []
  }
}

const openNameMappings = async () => {
  nameMappingVisible.value = true
  await loadNameMappings()
}

const saveNameMapping = async () => {
  const form = nameMappingForm.value
  if (!form.source_name.trim() || !form.target_name.trim()) {
    ElMessage.warning('原表写法与系统名称都不能为空')
    return
  }
  if (!form.confirmed_by.trim()) {
    ElMessage.warning('请填写确认人')
    return
  }
  nameMappingSaving.value = true
  try {
    await saveOverseasNameMapping({ ...form })
    ElMessage.success('已登记，后续导入会自动沿用这条映射')
    nameMappingForm.value = {
      entity_type: form.entity_type,
      source_name: '',
      target_name: '',
      confirmed_by: form.confirmed_by
    }
    await loadNameMappings()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '登记失败')
  } finally {
    nameMappingSaving.value = false
  }
}

const removeNameMapping = async (mapping) => {
  try {
    await ElMessageBox.confirm(
      `删除后「${mapping.source_name}」不再自动映射为「${mapping.target_name}」，下次导入会重新询问。`,
      '删除名称映射',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await deleteOverseasNameMapping({
      entity_type: mapping.entity_type,
      source_name: mapping.source_name
    })
    ElMessage.success('已删除')
    await loadNameMappings()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '删除失败')
  }
}

const rebuildOverseasDraft = async () => {
  const active = overseasActiveSnapshot.value
  if (!active) return
  const nextRevision = (active.revision || 0) + 1
  try {
    await ElMessageBox.confirm(
      `将用当前的解析规则和已确认的名称映射，重新解析这份原件并生成新草稿（第 ${nextRevision + 1} 版），人工确认后再发布。` +
        `已发布快照 #${active.id} 在发布前继续生效，海外注册查询不受影响。`,
      '基于当前快照重建草稿',
      { confirmButtonText: '重建', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }
  overseasRebuilding.value = true
  try {
    const result = await rebuildOverseasRegistrationDraft(active.id)
    ElMessage.success(
      `已生成草稿快照 #${result.snapshot_id}（第 ${(result.revision || 0) + 1} 版 · ${result.relation_count} 条关系），确认后发布`
    )
    await loadOverseasSnapshots()
    nameMappingVisible.value = false
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '重建草稿失败')
  } finally {
    overseasRebuilding.value = false
  }
}

const discardOverseasDraft = async () => {
  const draft = overseasDraftSnapshot.value
  if (!draft) return
  try {
    await ElMessageBox.confirm(
      `将删除草稿快照 #${draft.id}（第 ${(draft.revision || 0) + 1} 版 · ${draft.relation_count} 条关系）、` +
        '这批关系、以及它的审核条目和修订记录，且不可撤销。' +
        '已发布快照与当前查询不受影响；需要时可以从已发布快照重新重建。',
      '放弃这份草稿',
      { confirmButtonText: '放弃草稿', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }
  try {
    const result = await discardOverseasRegistrationDraft(draft.id)
    ElMessage.success(
      `已放弃草稿快照 #${result.snapshot_id}（${result.relation_count} 条关系），当前查询仍是已发布那一版`
    )
    await loadOverseasSnapshots()
    await loadOverseasCountries()
    await loadOverseasRelations()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '放弃草稿失败')
  }
}

const publishOverseasDraft = async () => {
  const draft = overseasDraftSnapshot.value
  if (!draft) return
  let confirmedBy = ''
  try {
    const { value } = await ElMessageBox.prompt(
      `发布后该快照（${draft.relation_count} 条关系）才可被海外注册查询使用；原先生效的快照会转为历史。请填写发布人。`,
      '发布海外注册快照',
      { confirmButtonText: '发布', cancelButtonText: '取消', inputPlaceholder: '姓名或工号' }
    )
    confirmedBy = (value || '').trim()
  } catch {
    return
  }
  if (!confirmedBy) {
    ElMessage.warning('请填写发布人')
    return
  }
  try {
    await publishOverseasRegistrationSnapshot(draft.id, confirmedBy)
    ElMessage.success('已发布，海外注册查询现在可以查到这批数据')
    await loadOverseasSnapshots()
    await loadOverseasCountries()
    await loadOverseasRelations()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '发布失败')
  }
}

const loadOverseasRelations = async () => {
  const sequence = ++overseasQuerySequence
  const page = overseasPage.value
  overseasLoading.value = true
  overseasError.value = ''
  try {
    const result = await getOverseasRegistrationRelations({
      country_code: overseasCountryCode.value || undefined,
      model_key: overseasModelKeys.value,
      q: overseasAppliedQuery.value || undefined,
      skip: (page - 1) * overseasPageSize,
      limit: overseasPageSize
    })
    if (sequence !== overseasQuerySequence) return
    overseasTotal.value = result.total || 0
    const lastPage = Math.max(1, Math.ceil(overseasTotal.value / overseasPageSize))
    if (page > lastPage) {
      overseasPage.value = lastPage
      return loadOverseasRelations()
    }
    overseasRows.value = result.items || []
  } catch (error) {
    if (sequence !== overseasQuerySequence) return
    overseasRows.value = []
    overseasTotal.value = 0
    overseasError.value = error.response?.data?.detail || '海外注册数据加载失败'
  } finally {
    if (sequence === overseasQuerySequence) overseasLoading.value = false
  }
}

const changeOverseasPage = page => {
  if (page === overseasPage.value) return
  overseasPage.value = page
  return loadOverseasRelations()
}

const runOverseasQuery = () => {
  overseasAppliedQuery.value = overseasQuery.value.trim()
  overseasPage.value = 1
  return loadOverseasRelations()
}

const changeOverseasCountry = () => {
  const available = new Set(overseasModelOptions.value.map(model => model.key))
  overseasModelKeys.value = overseasModelKeys.value.filter(key => available.has(key))
  return runOverseasQuery()
}

const loadOverseasCountries = async () => {
  try {
    const [result, models] = await Promise.all([
      getOverseasRegistrationCountries(),
      getOverseasRegistrationModels(true).catch(() => getOverseasRegistrationModels())
    ])
    overseasCountries.value = (result.items || []).filter(country => country.country_code !== 'CE')
    overseasModels.value = models || []
  } catch {
    overseasCountries.value = []
    ElMessage.error('海外注册国家列表加载失败')
  }
}

const loadDataReviewBatches = async () => {
  try {
    const result = await getDataReviewBatches()
    dataReviewBatches.value = result.items || []
    if (!dataReviewBatches.value.some(batch => reviewBatchKey(batch) === selectedReviewBatchKey.value)) {
      const preferred = dataReviewBatches.value.find(batch => batch.batch_status === 'draft') || dataReviewBatches.value[0]
      selectedReviewBatchKey.value = preferred ? reviewBatchKey(preferred) : ''
    }
    await loadDataReviewItems()
  } catch {
    dataReviewBatches.value = []
    dataReviewRows.value = []
    ElMessage.error('待审核数据加载失败')
  }
}

const loadDataReviewItems = async () => {
  if (!selectedReviewBatch.value) {
    dataReviewRows.value = []
    dataReviewTotal.value = 0
    reviewIssueSummary.value = null
    return
  }
  dataReviewLoading.value = true
  try {
    const result = await getDataReviewItems({
      data_type: selectedReviewBatch.value.data_type,
      batch_id: selectedReviewBatch.value.batch_id,
      review_status: dataReviewStatus.value || undefined,
      q: dataReviewQuery.value || undefined,
      skip: (dataReviewPage.value - 1) * dataReviewPageSize,
      limit: dataReviewPageSize
    })
    dataReviewRows.value = result.items || []
    dataReviewTotal.value = result.total || 0
  } catch {
    dataReviewRows.value = []
    dataReviewTotal.value = 0
    ElMessage.error('审核明细加载失败')
  } finally {
    dataReviewLoading.value = false
  }
  await loadReviewIssueSummary()
}

// 只有海外注册行支持按问题类型批量处理：段落类批次不会产生待修正行。
const isBatchableReviewBatch = batch =>
  batch?.data_type === 'overseas_registration_row' && batch?.batch_id

const loadReviewIssueSummary = async () => {
  const batch = selectedReviewBatch.value
  if (!batch || !isBatchableReviewBatch(batch)) {
    reviewIssueSummary.value = null
    return
  }
  try {
    reviewIssueSummary.value = await getDataReviewIssueSummary({
      data_type: batch.data_type,
      batch_id: batch.batch_id
    })
  } catch {
    // 摘要失败不该拖垮审核列表：这里静默降级，批量入口整体不显示。
    reviewIssueSummary.value = null
  }
}

const issueBatchTitle = computed(() => {
  const action = issueBatchStatus.value === 'confirmed' ? '批量确认' : '批量排除'
  const name = issueBatchIssueCode.value ? issueLabel(issueBatchIssueCode.value) : ''
  return name ? `${action}：${name}` : action
})

const openIssueBatch = async (issue, reviewStatus) => {
  const batch = selectedReviewBatch.value
  if (!batch || !isBatchableReviewBatch(batch)) return
  if (!reviewBatchEditable.value) {
    ElMessage.warning('这一批已发布，正式版本不可修改；如需修订请更新源表后重新导入并发布新版本')
    return
  }
  issueBatchStatus.value = reviewStatus
  issueBatchIssueCode.value = issue.issue_code
  issueBatchConfirmCount.value = ''
  issueBatchChangeNote.value = ''
  issueBatchLoading.value = true
  try {
    // 先预览：预览阶段不要求填修改人，也不会写库。
    issueBatchPreview.value = await batchConfirmDataReviewItems({
      data_type: batch.data_type,
      batch_id: batch.batch_id,
      review_status: reviewStatus,
      issue_codes: [issue.issue_code],
      dry_run: true
    })
    issueBatchDialogVisible.value = true
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '批量预览失败')
  } finally {
    issueBatchLoading.value = false
  }
}

const applyIssueBatch = async () => {
  const batch = selectedReviewBatch.value
  const preview = issueBatchPreview.value
  if (!batch || !preview) return
  if (!issueBatchChangedBy.value.trim()) {
    ElMessage.warning('请填写修改人')
    return
  }
  const body = {
    data_type: batch.data_type,
    batch_id: batch.batch_id,
    review_status: issueBatchStatus.value,
    changed_by: issueBatchChangedBy.value.trim(),
    issue_codes: [issueBatchIssueCode.value],
    dry_run: false
  }
  if (issueBatchChangeNote.value.trim()) {
    body.change_note = issueBatchChangeNote.value.trim()
  }
  if (preview.requires_confirm_count) {
    const confirmed = Number(issueBatchConfirmCount.value)
    if (!Number.isInteger(confirmed) || confirmed !== preview.matched) {
      ElMessage.warning(`本次将处理 ${preview.matched} 条，请在「确认条数」里输入这个数字`)
      return
    }
    body.confirm_count = confirmed
  }
  issueBatchLoading.value = true
  try {
    const result = await batchConfirmDataReviewItems(body)
    const label = issueBatchStatus.value === 'confirmed' ? '确认' : '排除'
    ElMessage.success(`已${label} ${result.matched} 条，每行各留一条审核记录`)
    issueBatchDialogVisible.value = false
    await loadDataReviewBatches()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '批量处理失败')
  } finally {
    issueBatchLoading.value = false
  }
}

const handleReviewBatchChange = async () => {
  dataReviewPage.value = 1
  await loadDataReviewItems()
}

const openDataReviewEditor = (item) => {
  if (!reviewBatchEditable.value) {
    ElMessage.warning('这一批已发布，正式版本不可修改；如需修订请更新源表后重新导入并发布新版本')
    return
  }
  editingReviewItem.value = item
  dataReviewForm.value = { ...item.effective_payload }
  dataReviewChangeNote.value = item.change_note || ''
  dataReviewDialogVisible.value = true
}

const saveDataReview = async (reviewStatus) => {
  if (!editingReviewItem.value) return
  if (!dataReviewChangedBy.value.trim()) {
    ElMessage.warning('请填写修改人')
    return
  }
  dataReviewSaving.value = true
  try {
    await updateDataReviewItem(editingReviewItem.value.id, {
      effective_payload: dataReviewForm.value,
      review_status: reviewStatus,
      changed_by: dataReviewChangedBy.value.trim(),
      change_note: dataReviewChangeNote.value.trim() || undefined
    })
    ElMessage.success(reviewStatus === 'excluded' ? '已排除该行' : '修正已保存')
    dataReviewDialogVisible.value = false
    await loadDataReviewBatches()
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '保存修正失败')
  } finally {
    dataReviewSaving.value = false
  }
}

const loadMappings = async () => {
  const result = await getConfiguredRegistrationModels({
    country_code: DOMESTIC_COUNTRY_CODE,
    include_disabled: true
  })
  productMappings.value = result.items || []
}

const loadModels = async () => {
  const request = ++modelRequest
  const query = modelQuery.value.trim()
  modelLoading.value = true
  try {
    const result = await getRegistrationModelCatalog({
      country_code: DOMESTIC_COUNTRY_CODE,
      q: query || undefined,
      limit: 200
    })
    if (request !== modelRequest) return
    models.value = result.items || []
    if (!selectedScope.value) selectModel(selectedModel.value || models.value[0])
    if (query !== appliedModelQuery.value) closedSearchSeries.value = new Set()
    if (!query && appliedModelQuery.value && selectedSeriesKey.value) openBrowseSeries.value?.add(selectedSeriesKey.value)
    appliedModelQuery.value = query
  } catch {
    if (request === modelRequest) ElMessage.error('注册型号加载失败')
  } finally {
    if (request === modelRequest) modelLoading.value = false
  }
}

const selectModel = model => {
  if (selectedScope.value && selectedModelKey.value === model?.model_key) return
  selectedModelKey.value = model?.model_key || ''
  selectedScopeVersionId.value = model?.scopes[0]?.version_id ?? null
}

watch(selectedRegistrationRowId, async (scopeId, _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  probeRows.value = []
  probeError.value = ''
  if (!scopeId) {
    probeLoading.value = false
    return
  }
  probeLoading.value = true
  try {
    const result = await getRegistrationModelProbes(scopeId, { includeHistory: true, signal: controller.signal })
    if (!controller.signal.aborted) probeRows.value = result.items || []
  } catch {
    if (!controller.signal.aborted) probeError.value = '所选证书版本的探头资料加载失败'
  } finally {
    if (!controller.signal.aborted) probeLoading.value = false
  }
})

const loadDifferenceSummary = async () => {
  differenceProbeFilter.value = ''
  if (!selectedPackageVersionId.value) {
    differenceSummary.value = { total_models: 0, total_probes: 0, all_applicable_probes: 0, different_probes: 0, models: [] }
    return
  }
  differenceLoading.value = true
  try {
    differenceSummary.value = await getRegistrationDifferenceSummary(selectedPackageVersionId.value)
  } catch {
    differenceSummary.value = { total_models: 0, total_probes: 0, all_applicable_probes: 0, different_probes: 0, models: [] }
    ElMessage.error('注册差异汇总加载失败')
  } finally {
    differenceLoading.value = false
  }
}

const loadPackageHistory = async () => {
  packageLoading.value = true
  try {
    const result = await getRegistrationPackages({ country_code: DOMESTIC_COUNTRY_CODE })
    packageGroups.value = await Promise.all((result.items || []).map(async (item) => {
      const history = await getRegistrationPackageVersions(item.id)
      return { ...item, versions: history.items || [] }
    }))
    const selectedVersionStillExists = currentPackageGroups.value.some(
      group => group.current_version.id === selectedPackageVersionId.value
    )
    if (!selectedVersionStillExists) {
      const preferred = currentPackageGroups.value.find(
        group => group.is_enabled && group.unit_code?.toUpperCase().startsWith('V10')
      ) || currentPackageGroups.value.find(group => group.is_enabled) || currentPackageGroups.value[0]
      selectedPackageVersionId.value = preferred?.current_version.id || null
    }
    await loadDifferenceSummary()
  } catch {
    packageGroups.value = []
    selectedPackageVersionId.value = null
    differenceSummary.value = { total_models: 0, total_probes: 0, all_applicable_probes: 0, different_probes: 0, models: [] }
    ElMessage.error('注册资料版本加载失败')
  } finally {
    packageLoading.value = false
  }
}

const handleTogglePackageEnabled = async (group) => {
  const nextEnabled = !group.is_enabled
  const action = nextEnabled ? '启用' : '停用'
  try {
    await ElMessageBox.confirm(
      `${action}后，${group.display_name}将${nextEnabled ? '参与' : '不参与'}默认产品注册查询。正式版本和历史资料不会改变。`,
      `${action}注册证`,
      { type: 'warning', confirmButtonText: `确认${action}`, cancelButtonText: '取消' }
    )
    await setRegistrationPackageEnabled(group.id, {
      is_enabled: nextEnabled,
      updated_by: group.confirmed_by || 'product_owner'
    })
    ElMessage.success(`注册证已${action}`)
    await Promise.all([loadPackageHistory(), loadMappings()])
  } catch (error) {
    if (error === 'cancel' || error === 'close') return
    ElMessage.error(error.response?.data?.detail || `${action}失败`)
  }
}

const openPackageDialog = () => {
  certificatePreviewSequence++
  differencePreviewSequence++
  certificateAutofill = {}
  certificatePreviewMessage.value = ''
  differencePreviewMessage.value = ''
  packageForm.value = newPackageForm()
  certificateFile.value = null
  differenceFile.value = null
  draftReview.value = null
  packageDialogVisible.value = true
}

const clearCertificateAutofill = () => {
  for (const [key, value] of Object.entries(certificateAutofill)) {
    if (packageForm.value[key] === value) packageForm.value[key] = ''
  }
  certificateAutofill = {}
}

const previewFile = async (kind, file) => {
  const certificate = kind === 'certificate'
  const sequence = certificate ? ++certificatePreviewSequence : ++differencePreviewSequence
  const message = certificate ? certificatePreviewMessage : differencePreviewMessage
  message.value = '正在解析文件…'
  const data = new FormData()
  data.append('kind', kind)
  data.append('file', file)
  try {
    const result = await previewRegistrationPackageFile(data)
    if (sequence !== (certificate ? certificatePreviewSequence : differencePreviewSequence)) return
    if (certificate) {
      const labels = { registration_number: '注册证号', effective_date: '生效日期' }
      const filled = []
      for (const [key, value] of Object.entries(result.fields)) {
        if (!packageForm.value[key]) {
          packageForm.value[key] = value
          certificateAutofill[key] = value
          filled.push(`${labels[key]}（${result.evidence[key]}）`)
        }
      }
      message.value = [filled.length ? `已识别${filled.join('、')}，请核对原件。` : '未自动回填字段，请核对填写。', ...result.warnings].join(' ')
    } else {
      message.value = `差异表已识别 ${result.model_count} 个型号、${result.probe_count} 个探头；生成草稿后请确认机型映射。`
    }
  } catch (error) {
    if (sequence !== (certificate ? certificatePreviewSequence : differencePreviewSequence)) return
    message.value = error.response?.data?.detail || '文件解析失败，请检查文件或手动填写。'
  }
}

const handleCertificateChange = (file) => {
  clearCertificateAutofill()
  certificateFile.value = file.raw
  if (file.raw) previewFile('certificate', file.raw)
}

const handleCertificateRemove = () => {
  certificatePreviewSequence++
  clearCertificateAutofill()
  certificateFile.value = null
  certificatePreviewMessage.value = ''
}

const handleDifferenceChange = (file) => {
  differenceFile.value = file.raw
  if (file.raw) previewFile('difference', file.raw)
}

const handleDifferenceRemove = () => {
  differencePreviewSequence++
  differenceFile.value = null
  differencePreviewMessage.value = ''
}

const openDraftReview = async (group, version) => {
  certificatePreviewSequence++
  differencePreviewSequence++
  try {
    draftReview.value = await getRegistrationPackageMappings(version.id)
    packageForm.value.confirmed_by = group.confirmed_by || ''
    packageDialogVisible.value = true
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '草稿映射加载失败')
  }
}

const handleStagePackage = async () => {
  const required = ['unit_code', 'display_name', 'registration_number', 'confirmed_by']
  if (required.some(key => !packageForm.value[key]?.trim())) {
    ElMessage.warning('请填写注册单元、资料包名称、注册证号和确认人')
    return
  }
  if (!certificateFile.value || !differenceFile.value) {
    ElMessage.warning('请同时选择注册证文件和注册差异表')
    return
  }
  staging.value = true
  try {
    const formData = new FormData()
    Object.entries(packageForm.value).forEach(([key, value]) => {
      if (value) formData.append(key, value)
    })
    formData.append('certificate', certificateFile.value)
    formData.append('difference', differenceFile.value)
    draftReview.value = await stageRegistrationPackageDraft(formData)
    ElMessage.success('已生成待确认草稿，请核对机型映射')
    await loadPackageHistory()
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '注册资料解析失败')
  } finally {
    staging.value = false
  }
}

const handlePublishPackage = async () => {
  try {
    await ElMessageBox.confirm(
      '发布后该注册证将成为绑定机型的当前注册红线，历史版本仍会保留。确认发布？',
      '发布注册资料包',
      { type: 'warning', confirmButtonText: '确认发布', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  publishing.value = true
  try {
    const mappings = Object.fromEntries(
      draftReview.value.mappings.map(item => [item.product_model_id, item.registration_model_name])
    )
    await updateRegistrationPackageMappings(draftReview.value.id, mappings)
    await publishRegistrationPackageVersion(
      draftReview.value.id,
      packageForm.value.confirmed_by
    )
    ElMessage.success('注册资料包已发布为正式版本')
    packageDialogVisible.value = false
    draftReview.value = null
    await Promise.all([loadPackageHistory(), loadMappings(), loadModels()])
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || '发布失败')
  } finally {
    publishing.value = false
  }
}

onMounted(async () => {
  try {
    await Promise.all([
      loadMappings(),
      loadModels(),
      loadPackageHistory(),
      loadOverseasCountries(),
      loadOverseasSnapshots(),
      loadOverseasRelations(),
      loadDataReviewBatches()
    ])
  } catch {
    ElMessage.error('注册主数据加载失败')
  }
})
</script>

<style scoped>
.registration-manage-page { display: grid; grid-template-columns: minmax(0, 1fr) auto; row-gap: 10px; max-width: 1180px; margin: 0 auto; }
.registration-market-tabs { display: contents; }
.registration-market-tabs > :deep(.el-tabs__header) { grid-area: 1 / 1; position: sticky; top: 0; z-index: 10; margin: 0; background: var(--workspace-background, #eef3f9); }
.registration-market-tabs > :deep(.el-tabs__content) { grid-column: 1 / -1; }
.registration-review-entry { grid-area: 1 / 2; position: sticky; top: 0; z-index: 10; display: flex; align-items: center; padding-inline-start: 12px; border-bottom: 2px solid var(--el-border-color-light); background: var(--workspace-background, #eef3f9); }
.file-preview-messages { margin: 0 0 12px 120px; color: #52657e; font-size: 12px; }
.file-preview-messages p { margin: 4px 0; }
.registration-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.registration-model-search { display: flex; align-items: center; gap: 8px; width: 240px; max-width: 100%; }
.registration-model-search .el-input { flex: 1; min-width: 0; }
.registration-package-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.registration-package-actions .el-button + .el-button { margin-left: 0; }
.registration-source-note { color: #64748b; font-size: 12px; }
.source-alert { margin-bottom: 14px; }
.package-history { max-height: 65vh; overflow: auto; padding: 14px 16px; border: 1px solid #dbeafe; border-radius: 10px; background: #f8fbff; }
.package-heading, .package-title, .version-title, .change-summary { display: flex; align-items: center; gap: 10px; }
.package-heading { justify-content: space-between; }
.package-heading-actions { display: flex; align-items: center; gap: 6px; }
.package-list { margin-top: 10px; }
.package-heading h3 { margin: 0 0 4px; color: #1f2937; font-size: 16px; }
.package-heading p { margin: 0; color: #64748b; font-size: 12px; }
.package-card { padding: 11px 13px; border: 1px solid #e2e8f0; border-radius: 8px; background: #fff; }
.package-card + .package-card { margin-top: 10px; }
.package-title { justify-content: space-between; margin-bottom: 6px; color: #334155; font-size: 13px; }
.package-identity { display: grid; gap: 3px; }
.package-state { display: flex; align-items: center; gap: 8px; }
.package-title span, .version-counts, .material-versions, .change-note { color: #64748b; font-size: 12px; }
.version-title { min-width: 0; }
.version-counts { margin-left: auto; padding-right: 12px; }
.version-body { padding: 4px 8px 10px; }
.material-actions { display: flex; gap: 8px; }
.baseline-note, .change-summary { margin-top: 10px; padding: 9px 11px; border-radius: 7px; background: #f8fafc; color: #475569; font-size: 12px; }
.change-summary { flex-wrap: wrap; }
.change-table { margin-top: 10px; }
.difference-panel { padding: 16px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.artifact-preview-scroll { max-height: 62vh; overflow: auto; }
.artifact-preview-table { border-collapse: collapse; color: #334155; font-size: 12px; }
.artifact-preview-table th, .artifact-preview-table td { padding: 5px 8px; border: 1px solid #e2e8f0; text-align: left; white-space: nowrap; }
.artifact-preview-table th { position: sticky; left: 0; background: #f8fafc; color: #94a3b8; font-weight: 400; text-align: right; }
.artifact-preview-table .artifact-preview-reference-row > * { background: var(--el-color-primary-light-9); color: var(--el-color-primary-dark-2); }
.artifact-preview-location { margin: 0 0 8px; color: var(--el-text-color-secondary); font-size: 13px; }
.artifact-preview-name { float: left; color: #94a3b8; font-size: 12px; line-height: 32px; }
.difference-toolbar { display: grid; grid-template-columns: minmax(240px, 0.8fr) minmax(220px, 1fr) auto; gap: 10px; align-items: center; }
.difference-actions { display: flex; gap: 8px; }
.difference-metrics { align-items: center; margin-bottom: 12px; }
.difference-probe-filter { flex: 0 0 240px; width: 240px; }
.difference-section-title { display: flex; align-items: center; gap: 10px; margin: 2px 0 10px; color: #475569; font-size: 13px; font-weight: 600; }
/* 一块 6 个机型占满整行：行标签只出现一次，机型列拿到全部剩余宽度 */
.difference-original-grid { display: grid; grid-template-columns: 1fr; gap: 12px; }
.difference-original-table { width: 100%; table-layout: fixed; border-collapse: collapse; color: #334155; font-size: 13px; }
.difference-original-table th, .difference-original-table td { padding: 10px 8px; border: 1px solid #cbd5e1; text-align: center; vertical-align: middle; }
.difference-original-table th { width: 54px; background: #f8fafc; color: #475569; font-weight: 600; }
.difference-original-table td { background: #fff; }
.difference-original-table td strong, .difference-original-table td small { display: block; }
.difference-original-table td small { margin-top: 3px; color: #94a3b8; font-weight: 400; }
.all-applicable { color: #15803d; }
.not-applicable { color: #b91c1c; }
.not-applicable .probe-hit { padding: 0 4px; border-radius: 4px; background: #fee2e2; font-weight: 700; }
.content-grid { display: grid; grid-template-columns: 245px minmax(0, 1fr); gap: 14px; min-height: 0; }
.model-panel, .probe-panel { display: flex; flex-direction: column; min-height: 0; background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; }
.model-panel { padding: 10px; }
.model-list { min-height: 0; overflow: auto; }
.panel-title { padding: 4px 8px 10px; color: #475569; font-size: 12px; font-weight: 600; }
.model-series + .model-series { margin-top: 4px; }
.model-series-toggle { width: 100%; display: flex; align-items: center; gap: 6px; padding: 8px; border: 0; border-radius: 6px; background: #f5f8fc; color: #334155; cursor: pointer; text-align: left; font-weight: 600; }
.model-series-toggle:hover { background: #eaf2fc; }
.model-series-toggle.contains-selection { color: #1d4ed8; }
.model-series-toggle[aria-expanded="true"] .el-icon { transform: rotate(90deg); }
.model-series-toggle small { margin-left: auto; color: #64748b; font-weight: 400; white-space: nowrap; }
.model-item { width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 8px 8px 24px; border: 0; border-radius: 7px; background: transparent; color: #334155; cursor: pointer; text-align: left; }
.model-item:hover { background: #f8fafc; }
.model-item.active { background: #eff6ff; color: #1d4ed8; font-weight: 600; }
.model-item small { color: #94a3b8; font-weight: 400; }
.probe-panel { padding: 16px; }
.probe-header { display: flex; flex-wrap: wrap; gap: 8px; justify-content: space-between; align-items: flex-start; min-height: 48px; }
.probe-header, .probe-panel .summary-row { flex: none; }
.registration-scope-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.registration-scope-controls .el-select { width: 360px; max-width: 100%; }
.registration-scope-controls .el-button + .el-button { margin-left: 0; }
.probe-header h3 { margin: 0; color: #1f2937; font-size: 16px; }
.probe-header p { margin: 5px 0 0; color: #64748b; font-size: 12px; }
.summary-row { display: flex; flex-wrap: wrap; gap: 18px; margin: 14px 0 12px; padding: 10px 12px; border-radius: 7px; background: #f8fafc; color: #64748b; font-size: 12px; }
.summary-row strong { margin-left: 4px; color: #1f2937; font-size: 16px; }
.summary-row .danger strong { color: #b91c1c; }
.unlinked { color: #b45309; }
.probe-table { width: 100%; flex: 1; min-height: 0; }
.overseas-panel { padding: 16px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.overseas-panel :deep(.registration-paged-table) { min-height: var(--registration-table-height); }
.overseas-toolbar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.overseas-toolbar .el-select { width: 180px; }
.overseas-toolbar .el-input { flex: 1 1 230px; width: auto; }
.overseas-publish-button { margin-top: 6px; }
.overseas-discard-button { margin-top: 6px; margin-left: 8px; }
.mapping-form { display: grid; grid-template-columns: 110px 1fr 1fr 150px auto; gap: 8px; margin-bottom: 12px; }
.master-link-note { display: block; margin-top: 4px; color: #64748b; }
.review-center { padding: 16px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.review-toolbar { display: grid; grid-template-columns: minmax(240px, 1fr) 150px minmax(260px, 1.3fr) auto; gap: 10px; }
.review-summary { align-items: center; }
.review-locked { color: #94a3b8; font-size: 12px; }
.review-summary .el-button { margin-left: auto; }
.issue-batch-panel { margin: 12px 0; padding: 12px; border: 1px solid #fde68a; border-radius: 10px; background: #fffbeb; }
.issue-batch-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px; margin-bottom: 8px; }
.issue-batch-title { font-weight: 600; color: #92400e; font-size: 13px; }
.issue-batch-hint { color: #a16207; font-size: 12px; }
.issue-batch-locked { color: #b91c1c; font-size: 12px; }
.issue-batch-list { display: flex; flex-wrap: wrap; gap: 8px; }
.issue-batch-item { display: flex; align-items: center; gap: 8px; padding: 6px 10px; border: 1px solid #fcd34d; border-radius: 8px; background: #fff; }
.issue-batch-name { color: #334155; font-size: 13px; }
.issue-batch-count { min-width: 24px; text-align: center; font-weight: 600; color: #b45309; }
.issue-batch-summary { margin: 12px 0; color: #475569; font-size: 13px; }
.issue-batch-form { margin-top: 12px; }
.review-table { width: 100%; }
.source-values { display: grid; gap: 3px; color: #64748b; font-size: 12px; }
.source-values strong { color: #334155; font-size: 13px; }
.effective-values strong { color: #1d4ed8; }
.review-type-label { color: #94a3b8; font-size: 11px; }
.chunk-content { white-space: pre-wrap; word-break: break-word; line-height: 1.5; }
.issue-list { margin-top: 5px; color: #b45309; font-size: 11px; line-height: 1.45; }
.review-pagination { justify-content: flex-end; margin-top: 14px; }
.dialog-alert { margin-bottom: 16px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; column-gap: 12px; }
.upload-grid { display: grid; grid-template-columns: 1fr 1fr; column-gap: 12px; }
.review-heading { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 14px; }
.review-heading h3 { margin: 0 0 5px; color: #1f2937; }
.review-heading p { margin: 0; color: #64748b; font-size: 13px; }
.mapping-alert { margin-top: 12px; }
.registration-detail-active .registration-market-tabs > :deep(.el-tabs__content) { overflow: visible; }
.registration-detail-active .registration-actions {
  position: sticky;
  top: 40px;
  z-index: 9;
  padding: 4px 0;
  background: var(--workspace-background, #eef3f9);
}
.model-list { max-height: 180px; }
.probe-panel { height: clamp(320px, 65vh, 580px); }
@media (min-width: 851px) and (min-height: 500px) {
  .registration-detail-active { height: 100%; min-height: 0; grid-template-rows: auto minmax(0, 1fr); }
  .registration-detail-active .registration-market-tabs > :deep(.el-tabs__content) { min-height: 0; }
  .registration-detail-active .domestic-registration-pane { display: flex; flex-direction: column; height: 100%; }
  .content-grid { flex: 1; grid-template-rows: minmax(0, 1fr); }
  .model-list { max-height: none; }
  .probe-panel { height: auto; }
}
@media (max-width: 455px) {
  .registration-market-tabs > :deep(.el-tabs__header) { grid-column: 1 / -1; }
  .registration-market-tabs > :deep(.el-tabs__content) { grid-row: 3; }
  .registration-market-tabs :deep(.el-tabs__item) { padding-inline: 3px; }
  .registration-review-entry {
    grid-area: 2 / 1 / 3 / -1;
    position: static;
    padding: 0;
    border: 0;
  }
}
@media (max-width: 850px) {
  .difference-toolbar, .form-grid, .upload-grid, .review-toolbar { grid-template-columns: 1fr; }
  .content-grid { grid-template-columns: minmax(0, 1fr); }
  .difference-actions { flex-wrap: wrap; }
}
</style>
