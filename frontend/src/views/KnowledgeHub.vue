<template>
  <div class="knowledge-page">
    <el-tabs v-model="activeTab" class="knowledge-tabs" @tab-change="onKnowledgeTabChange">
      <el-tab-pane label="问答查询" name="qa">
        <section class="qa-ask-panel">
          <div class="qa-ask-heading">
            <div>
              <h3>直接提问</h3>
              <p>直接输入问题。系统按识别范围查询配置、参数或原始资料，缺少条件时会提示。</p>
            </div>
            <el-tag type="success" effect="plain">受控知识</el-tag>
          </div>
          <div class="qa-scope-controls" data-testid="knowledge-query-scope">
            <el-select v-model="qaScope.market" size="small" aria-label="查询市场" placeholder="国内/海外" clearable @change="onQaMarketChange">
              <el-option label="国内" value="domestic" />
              <el-option label="海外" value="overseas" />
            </el-select>
            <el-select v-model="qaScope.product_model_id" size="small" aria-label="查询完整机型" placeholder="完整机型" filterable clearable :loading="qaModelsLoading" @change="onQaScopeChange">
              <el-option v-for="model in qaAvailableModels" :key="model.id" :label="`${model.name} · ${model.series_name}`" :value="model.id" />
            </el-select>
            <el-input v-model="qaScope.software_version" size="small" aria-label="查询软件版本" placeholder="软件版本，如 1.14.80" maxlength="80" @input="onQaScopeInput" @change="loadQaQuestions" />
          </div>
          <p class="qa-scope-note">{{ knowledgeScopePayload(qaScope) ? knowledgeScopeLabel({ ...knowledgeScopePayload(qaScope), model_name: qaModels.find(model => model.id === qaScope.product_model_id)?.name }) : '市场、机型和版本可留空。填写的条件用于缩小检索范围。' }}</p>
          <el-alert v-if="qaModelsError" type="error" :closable="false" title="机型目录加载失败，请重试后查询">
            <el-button link @click="loadQaModels">重新加载</el-button>
          </el-alert>
          <el-input
            v-model="qaQuestion"
            data-testid="knowledge-question-input"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="例如：针增益调节这个功能是招标功能吗？"
            @keyup.ctrl.enter="askQuestion"
          />
          <div class="qa-ask-actions">
            <span>Ctrl + Enter 快速提问</span>
            <div class="qa-query-buttons">
            <el-button
              data-testid="ask-knowledge-question"
              type="primary"
              :icon="Search"
              :loading="qaAsking"
              @click="askQuestion"
            >
              查询答案
            </el-button>
            </div>
          </div>
        </section>

        <article v-if="qaResult" class="qa-result" :class="qaResult.status">
          <div class="qa-result-heading">
            <div>
              <el-tag :type="['answered', 'configuration'].includes(qaResult.status) ? 'success' : 'warning'" effect="dark">
                {{ qaResult.status === 'answered' ? '已有确认答案' : qaResult.status === 'configuration' ? '配置、参数及实测' : '资料查询' }}
              </el-tag>
              <span v-if="qaResult.match_type === 'similar'" class="similarity-note">
                相似问法匹配 {{ Math.round(qaResult.similarity * 100) }}%
              </span>
            </div>
            <span class="qa-question-text">{{ questionDisplayText(qaResult) }}</span>
          </div>
          <p v-if="qaResult.scope && knowledgeScopeLabel(qaResult.scope)" class="qa-scope-note">筛选范围 {{ knowledgeScopeLabel(qaResult.scope) }}</p>
          <p v-if="qaResult.matched_scope?.applicability === 'general' && !qaResult.answer?.condition_label && !qaResult.answer_condition_notice" class="qa-scope-note">答案适用范围 {{ knowledgeScopeLabel(qaResult.matched_scope) }}</p>
          <template v-if="qaResult.configuration_answers?.length">
            <KnowledgeConfigurationAnswer v-for="(result, index) in qaResult.configuration_answers"
              :key="result.revision_id || index" :result="result" />
          </template>
          <template v-else-if="qaResult.answer">
            <el-alert v-if="qaResult.answer.basis_changed" title="依据已有更新，当前显示上次发布的答案。"
              type="warning" :closable="false" show-icon />
            <KnowledgeAnswerBody class="qa-answer-text" :text="answerDisplayText(qaResult.answer)" />
            <div class="answer-meta">
              <span v-if="qaResult.answer.condition_label">本次答案 {{ qaResult.answer.condition_label }}</span>
              <span>版本 v{{ qaResult.answer.version }}</span>
              <span v-if="qaResult.matched_scope?.country">答案来源国家 {{ qaResult.matched_scope.country }}</span>
              <span v-if="qaResult.answer.change_note">{{ qaResult.answer.change_note }}</span>
            </div>
            <details class="citation-section">
              <summary class="section-label">展开答案依据</summary>
              <div v-if="qaResult.answer.citations.length" class="citation-list">
                <div
                  v-for="citation in qaResult.answer.citations"
                  :key="citation.id"
                >
                <button type="button" class="citation-link" @click="openCitation(citation)">
                  <strong>{{ citation.document_title }}</strong>
                  <span v-if="citation.source_ref">{{ citation.source_ref }}</span>
                  <small v-if="citation.excerpt">{{ citation.excerpt }}</small>
                </button>
                <a v-if="canViewUnverifiedOriginal(citation)" :href="citation.preview_url" target="_blank" rel="noopener noreferrer" class="unverified-original">普通原件查看（未核验版本及位置）</a>
                </div>
              </div>
              <span v-else class="empty-text">本答案由产品负责人确认，暂未绑定原文位置</span>
            </details>
          </template>
          <p v-else-if="qaResult.answer_condition_notice" class="qa-pending-text">{{ qaResult.answer_condition_notice }}</p>
          <template v-else-if="qaResult.status === 'needs_clarification'">
            <p class="qa-pending-text">暂无可直接返回的结果。查询具体配置时可补充 {{ (qaResult.missing_fields || []).map(field => scopeFieldLabels[field]).filter(Boolean).join("、") || "查询范围" }}。</p>
          </template>
          <p v-else-if="qaResult.status === 'outside_scope'" class="qa-pending-text">这条问题属于 A 系列，超出当前维护范围。</p>
          <template v-else>
            <p v-if="qaResult.status !== 'search'" class="qa-pending-text">可查阅下列原始资料，需要保留时选择编辑草稿。</p>
            <p v-else-if="!qaResult.candidates.length && !qaResult.related_answers?.length" class="qa-pending-text">当前筛选范围内暂无相关原文或已发布答案。</p>
            <details v-for="item in qaResult.related_answers" :key="item.id" class="citation-section">
              <summary>{{ questionDisplayText(item) }} · {{ knowledgeScopeLabel(item.scope) }}<template v-if="item.answer.basis_changed"> · 依据已更新</template></summary>
              <KnowledgeAnswerBody :text="answerDisplayText(item.answer)" />
              <el-button v-for="citation in item.answer.citations" :key="citation.id" link type="primary" @click="openCitation(citation)">
                {{ citation.document_title }} {{ citation.source_ref }}
              </el-button>
            </details>
            <details v-if="qaResult.candidates?.length" class="candidate-evidence" :open="qaResult.status === 'search'">
              <summary>相关原文（{{ qaResult.status === 'search' ? qaSourceGroups.length : qaResult.candidates.length }}）</summary>
              <template v-if="qaResult.status === 'search'">
                <section v-for="group in qaSourceGroups.slice(0, qaCandidateLimit)" :key="group.key" class="search-source-card" data-testid="qa-search-source-group">
                  <div class="search-source-heading">
                    <strong>{{ searchSourceTitle(group.visibleSources[0]) }}</strong>
                    <div class="search-source-links">
                      <el-button v-for="{ language, citation } in group.sources" :key="citation.chunk_id" size="small" link type="primary" @click="openCitation(citation)">
                        {{ language === '原文' ? language : `${language}原文` }} · {{ citation.source_ref }}
                      </el-button>
                    </div>
                  </div>
                  <p v-for="citation in group.visibleSources" :key="citation.chunk_id" class="search-source-excerpt">{{ citation.excerpt }}</p>
                  <details v-if="group.otherSources.length" class="search-source-translations">
                    <summary>{{ group.otherSources.every(item => item.language === '英文') ? '英文摘录' : '其他语言摘录' }}</summary>
                    <p v-for="{ citation } in group.otherSources" :key="citation.chunk_id" class="search-source-excerpt">{{ citation.excerpt }}</p>
                  </details>
                </section>
                <el-button v-if="qaSourceGroups.length > qaCandidateLimit" size="small" @click="qaCandidateLimit += 20">显示更多</el-button>
              </template>
              <template v-else>
              <div class="candidate-heading">
                <div>
                  <h4>材料候选依据</h4>
                  <p>以下内容来自已提取的原始资料；候选内容不能直接作为正式结论，需由你确认。</p>
                </div>
              </div>
              <button
                v-for="candidate in qaResult.candidates.slice(0, qaCandidateLimit)"
                :key="candidate.chunk_id"
                type="button"
                class="candidate-card"
                @click="openCitation(candidate)"
              >
                <span>
                  <strong>{{ candidate.document_title }}</strong>
                  <small>{{ candidate.source_ref }} · 匹配 {{ Math.round(candidate.score * 100) }}%</small>
                </span>
                <p>{{ candidate.excerpt }}</p>
              </button>
              <el-button v-if="qaResult.candidates.length > qaCandidateLimit" size="small" @click="qaCandidateLimit += 20">显示更多</el-button>
              </template>
            </details>
          </template>
          <el-button v-if="knowledgeScopePayload(qaResult.scope || {})" size="small" type="primary" plain @click="editQueryDraft">
            {{ qaResult.answer ? '修订为草稿' : '编辑草稿' }}
          </el-button>
        </article>
        <KnowledgeEvidenceAnswer v-show="qaResult?.status === 'pending'" ref="evidenceAnswer"
          :question="qaResult?.question || qaQuestion" :scope="evidenceQueryScope" />

        <section v-if="qaResult?.parameter_topics?.length" class="qa-parameter-topics" data-testid="qa-parameter-topics">
          <strong>可按配置查询的参数主题</strong>
          <span>尚未匹配配置；选择主题后，明确配置快照和型号，再查看对应参数。</span>
          <el-button v-for="topic in qaResult.parameter_topics" :key="topic.id" size="small" type="primary" plain @click="openParameterTopic(topic.id)">{{ topic.name }} · 按配置查询</el-button>
        </section>
        <details v-if="qaResult?.history_trace?.events?.length" class="qa-result">
          <summary>展开历史资料与版本记录</summary>
          <KnowledgeHistoryTrace :trace="qaResult.history_trace" />
        </details>

      </el-tab-pane>

      <el-tab-pane label="问答维护" name="maintenance">
        <section class="qa-queue" aria-label="问答维护">

          <div class="qa-table-toolbar">
            <el-button size="small" type="primary" :icon="Plus" @click="openNewQuestion()">新增问答</el-button>
            <el-radio-group v-model="qaStatus" size="small" aria-label="问答发布状态" @change="searchQaQuestions">
              <el-radio-button value="draft">草稿</el-radio-button>
              <el-radio-button value="unanswered">待补答案</el-radio-button>
              <el-radio-button value="answered">已发布</el-radio-button>
              <el-radio-button value="judgement">需要我判断</el-radio-button>
            </el-radio-group>
            <el-select v-if="qaStatus !== 'judgement'" v-model="qaQueueMode" size="small" aria-label="维护范围" style="width: 136px" @change="searchQaQuestions">
              <el-option label="全部范围" value="all" />
              <el-option :label="queueScope ? '当前查询范围' : '当前查询范围（未设定）'" value="selected" :disabled="!queueScope && qaQueueMode !== 'selected'" />
              <el-option label="历史范围待核实" value="legacy" />
            </el-select>
            <el-input v-model="qaSearch" size="small" clearable placeholder="搜索问题" aria-label="搜索问答问题" @keyup.enter="searchQaQuestions" @clear="searchQaQuestions" />
            <el-button size="small" @click="searchQaQuestions">查询</el-button>
            <el-button v-if="qaSearch" size="small" @click="clearQaFilters">清除筛选</el-button>
            <KnowledgeQuestionWorkbook v-if="qaStatus !== 'judgement'" :filters="qaWorkbookFilters" @saved="onWorkbookSaved" />
            <span class="qa-total">共 {{ qaStatus === 'judgement' ? visibleDecisions.length : qaTotal }} 条</span>
            <TableColumnSettings v-if="qaStatus !== 'judgement'" :model-value="qaColumnLayout" :defaults="QA_COLUMNS" @update:model-value="applyQaColumnLayout" />
          </div>
          <p v-if="qaStatus !== 'judgement' && qaQueueMode === 'selected'" class="qa-scope-note">
            {{ queueScope ? knowledgeScopeLabel({ ...queueScope, model_name: qaModels.find(model => model.id === queueScope.product_model_id)?.name }) : '请在问答查询中设定完整范围，或切换为全部范围。' }}
          </p>
          <div v-if="qaStatus === 'judgement'" v-loading="qaListLoading">
            <el-table :data="visibleDecisions" size="small" border row-key="root_key" empty-text="当前没有需要你判断的事项">
              <el-table-column label="待决事项" prop="detail" min-width="330" />
              <el-table-column label="影响的答案及 Cart 页面" min-width="380">
                <template #default="{ row }">
                  <div v-for="impact in row.answer_impacts" :key="JSON.stringify(impact)">{{ impact.model }} · {{ impact.configuration_version?.version_number }}</div>
                  <div v-for="impact in row.cart_impacts" :key="impact.archive_key">{{ impact.market === 'domestic' ? '国内' : '海外' }} Cart 第 {{ impact.pages.join('、') }} 页</div>
                  <span v-if="!row.answer_impacts.length && !row.cart_impacts.length">{{ row.fact_keys.join('、') }}</span>
                </template>
              </el-table-column>
            </el-table>
            <details v-if="qaSourceGaps.length" class="qa-scope-note"><summary>资料缺口（{{ qaSourceGaps.length }}）</summary>
              <ul><li v-for="gap in qaSourceGaps" :key="gap.root_key">{{ gap.detail }}</li></ul>
            </details>
          </div>
          <div v-else ref="qaTableArea" class="qa-table-area">
          <el-table ref="qaTable" :key="qaColumnStructureKey" :data="qaQuestions" :height="qaTableHeight" @header-dragend="resizeQaColumn" v-loading="qaListLoading" row-key="id" border stripe size="small" data-table-id="knowledge-questions" empty-text="当前条件下暂无问题">
            <el-table-column type="expand" width="36">
              <template #default="{ row }">
                <div class="qa-expanded-answer" data-testid="qa-answer-full">
                  <KnowledgeAnswerBody :text="answerDisplayText(queueAnswer(row)) || '此问题尚未填写答案。'" compact>
                    <template v-if="row.scope || row.intake || row.draft?.source_versions?.length || row.answer?.citations?.length || queueAnswer(row)?.change_note || row.evidence_review?.latest" #sources>
                      <div v-if="row.scope" class="qa-expanded-note">{{ knowledgeScopeLabel(row.scope) }}</div>
                      <div v-else-if="row.intake?.scope" class="qa-expanded-note">{{ knowledgeScopeLabel(row.intake.scope) }}</div>
                      <div v-if="row.intake?.missing_material" class="qa-expanded-note">缺件 {{ row.intake.missing_material }}</div>
                      <KnowledgeDraftCitations v-if="queueAnswer(row) === row.draft && row.draft?.source_versions?.length"
                        :question-id="row.id" :draft-revision="row.draft.revision" :citations="draftSourceCitations(row.draft)" />
                      <KnowledgeDraftCitations v-else-if="row.answer?.citations?.length && row.answer.review_status === 'draft'"
                        :question-id="row.id" :version="row.answer.version" :citations="row.answer.citations" />
                      <el-button v-for="citation in queueAnswer(row) === row.answer && row.answer?.review_status !== 'draft' ? row.answer?.citations : []"
                        :key="citation.id" size="small" link type="primary" @click="openCitation(citation)">
                        {{ citation.document_title }} {{ citation.source_ref }}
                      </el-button>
                      <div v-if="queueAnswer(row)?.change_note" class="qa-expanded-note">{{ queueAnswer(row).change_note }}</div>
                      <div v-if="row.evidence_review?.latest" class="qa-expanded-note">{{ row.evidence_review.latest.confirmed_by }} · {{ row.evidence_review.latest.reviewed_at }}<br />{{ row.evidence_review.latest.evidence_reference }}<br />{{ row.evidence_review.latest.note }}</div>
                    </template>
                  </KnowledgeAnswerBody>
                </div>
              </template>
            </el-table-column>
            <el-table-column v-for="column in qaVisibleColumns" :key="column.key" :prop="column.key" :label="column.label" :width="column.width" :min-width="30" :fixed="column.fixed ? 'left' : false">
              <template #default="{ row }">
                <div v-if="column.key === 'answer'" class="qa-answer-cell"><p data-testid="qa-answer-preview" class="qa-answer-preview">{{ answerPreviewText(queueAnswer(row)) || row.intake?.missing_material || '尚无答案' }}</p><el-button v-if="row.answer || row.draft || row.intake" size="small" link type="primary" @click="qaTable?.toggleRowExpansion(row)">全文</el-button></div>
                <el-tag v-else-if="column.key === 'evidence_review'" size="small" :type="row.evidence_review?.status === 'needs_review' ? 'warning' : 'info'" effect="plain">{{ answerReviewLabel(row) }}</el-tag>
                <span v-else-if="column.key === 'version'">{{ row.answer && row.answer.review_status !== 'draft' ? `v${row.answer.version}` : '—' }}<span v-if="row.draft || row.answer?.review_status === 'draft'"> · 草稿</span></span>
                <span v-else>{{ column.key === 'question_text' ? queueQuestionText(row) : row[column.key] }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="160" fixed="right" align="center">
              <template #default="{ row }">
                <el-button v-if="row.answer && row.answer.review_status !== 'draft'" size="small" type="primary" link @click="openAnswerReview(row)">核对</el-button>
                <el-button v-if="row.scope || !row.answer || row.answer.review_status === 'draft'" size="small" type="primary" link @click="openAnswerDialog(row)">{{ row.answer || row.draft ? '修订' : '回答' }}</el-button>
                <el-button v-if="row.answer || row.draft" size="small" link @click="showHistory(row)">记录</el-button>
                <el-button v-if="canDeletePendingQuestion(row)" data-testid="knowledge-delete-pending" size="small" link type="danger"
                  :loading="deletingQuestionId === row.id" :disabled="deletingQuestionId !== null" @click="removePendingQuestion(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
          </div>
          <el-pagination v-if="qaStatus !== 'judgement' && qaTotal" v-model:current-page="qaPage" v-model:page-size="qaPageSize" :total="qaTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" size="small" class="qa-pagination" @current-change="loadQaQuestions" @size-change="searchQaQuestions" />
        </section>
      </el-tab-pane>

      <el-tab-pane v-if="route.query.tab === 'history'" label="历史版本追溯" name="history"><KnowledgeReleaseHistoryWorkspace :models="qaModels" :current-scope="knowledgeScopePayload(qaScope)" :query="qaQuestion" /></el-tab-pane>
      <el-tab-pane label="功能详情" name="feature-detail" lazy><KnowledgeFeatureDetail :models="qaModels" :models-loading="qaModelsLoading" :models-error="qaModelsError" @retry-models="loadQaModels" @citation="openCitation" /></el-tab-pane>
      <el-tab-pane label="参数型答案" name="parameters"><KnowledgeParameterWorkspace ref="parameterWorkspace" /></el-tab-pane>
    </el-tabs>

    <el-dialog
      v-model="answerDialogVisible"
      :title="answerForm.manual_entry ? '新增问答' : '修订答案草稿'"
      :before-close="requestAnswerClose"
      class="knowledge-draft-dialog" top="4vh" width="min(900px, 94vw)"
      destroy-on-close
      @opened="focusNewQuestion"
    >
      <el-alert
        v-if="qaReviewNotice(answerForm.review_status) || answerForm.source_changed"
        :title="answerForm.source_changed ? '草稿引用的原件已变化，请核对最新原文并重新保存。' : qaReviewNotice(answerForm.review_status)"
        type="warning"
        :closable="false"
        show-icon
        data-testid="knowledge-answer-evidence-review"
      />
      <p v-if="answerForm.previous_change_note" class="answer-previous-change">上次变更说明：{{ answerForm.previous_change_note }}</p>
      <el-form label-position="top" :disabled="answerSaving">
        <el-form-item label="问题" required>
          <el-input ref="answerQuestionInput" v-model="answerForm.question_text" maxlength="500" show-word-limit aria-label="问题" />
          <span v-if="answerForm.display_question_text && answerForm.display_question_text !== answerForm.question_text">{{ questionDisplayText(answerForm) }}</span>
        </el-form-item>
        <el-form-item v-if="answerForm.manual_entry" label="适用范围">
          <div class="qa-entry-scope" aria-live="polite">
            <span>需要限定时直接写进问题，例如「国内 VINNO 10 1.14.80 支持某功能吗？」</span>
            <strong v-if="entryScopeForQuestion">{{ knowledgeScopeLabel(entryScopeForQuestion.scope) }}</strong>
            <span v-else-if="entryScopeError" class="qa-entry-scope-error">{{ entryScopeError }}</span>
            <span v-else-if="answerForm.question_text.trim().length >= 2">正在识别适用范围…</span>
            <span v-else>省略市场、机型或版本，表示该维度不区分。</span>
          </div>
        </el-form-item>
        <el-form-item v-else label="适用范围">
          <span>{{ knowledgeScopeLabel(answerForm.scope || answerForm.intake?.scope) || '范围待核实' }}</span>
          <p v-if="answerForm.intake?.missing_material">缺件 {{ answerForm.intake.missing_material }}</p>
        </el-form-item>
        <el-form-item label="草稿答案" required>
          <el-input v-model="answerForm.answer_text" aria-label="草稿答案" type="textarea" :rows="5" maxlength="20000" show-word-limit />
          <div class="answer-edit-tools">
            <el-button size="small" @click="insertAnswerTable">插入表格模板</el-button>
            <el-button size="small" :aria-expanded="answerPreviewVisible" @click="answerPreviewVisible = !answerPreviewVisible">
              {{ answerPreviewVisible ? '收起预览' : '预览答案' }}
            </el-button>
            <span>分市场时可写「国内支持，海外不支持」。分版本时可按版本分别写结论。</span>
          </div>
          <KnowledgeAnswerBody v-if="answerPreviewVisible" class="answer-editor-preview" :text="answerForm.answer_text" />
        </el-form-item>
        <el-form-item v-if="answerForm.scope || answerForm.manual_entry" label="相似问法 / 曾用问题">
          <el-input
            v-model="answerForm.alias_text"
            type="textarea"
            :rows="3"
            placeholder="每行一个问法；材料或同事使用任意一种问法都可以命中"
          />
        </el-form-item>
        <el-form-item v-if="answerCandidates.length || candidateLoading" label="材料候选依据">
          <div class="dialog-candidates" v-loading="candidateLoading">
            <p class="candidate-warning">候选内容不能直接作为正式结论；选择后仍需核对原文并确认答案。</p>
            <div v-for="candidate in answerCandidates" :key="candidate.chunk_id" class="dialog-candidate-card">
              <div>
                <strong>{{ candidate.document_title }}</strong>
                <span>{{ candidate.source_ref }} · 匹配 {{ Math.round(candidate.score * 100) }}%</span>
              </div>
              <p>{{ candidate.excerpt }}</p>
              <div>
                <el-button link @click="openCitation(candidate)">查看原文</el-button>
                <el-button type="primary" link @click="useCandidate(candidate)">作为答案草稿</el-button>
              </div>
            </div>
          </div>
        </el-form-item>
        <el-form-item v-if="answerForm.saved_citations.length" label="草稿引用">
          <KnowledgeDraftCitations :question-id="answerForm.question_id" :draft-revision="answerForm.draft_revision" :citations="answerForm.saved_citations" />
        </el-form-item>
        <el-form-item v-else-if="answerForm.review_status === 'draft' && answerForm.original_citations.length" label="原有引用">
          <KnowledgeDraftCitations :question-id="answerForm.question_id" :version="answerForm.version" :citations="answerForm.original_citations" />
        </el-form-item>
        <el-form-item v-if="answerForm.scope || answerForm.manual_entry" label="答案依据">
          <div class="citation-editor">
            <div v-for="(citation, index) in answerForm.citations" :key="index" class="citation-editor-row">
              <el-select v-model="citation.document_id" filterable placeholder="选择原始资料">
                <el-option v-for="document in documents" :key="document.id" :label="document.title" :value="document.id" />
              </el-select>
              <el-input v-model="citation.source_ref" placeholder="页码、章节或表格位置" />
              <el-input v-model="citation.excerpt" placeholder="相关原文摘录（可选）" />
              <el-button :icon="Delete" circle plain type="danger" @click="removeCitation(index)" />
            </div>
            <el-button :icon="Plus" plain @click="addCitation">增加资料依据</el-button>
          </div>
        </el-form-item>
        <el-form-item label="变更说明" required>
          <el-input
            v-model="answerForm.change_note"
            placeholder="例如：产品经理首次确认；依据 1.14.80 版本修订"
            maxlength="1000"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="answerSaving" @click="requestAnswerClose()">取消</el-button>
        <el-button v-if="answerForm.manual_entry" :disabled="answerSaving || !entryScopeForQuestion" @click="saveAnswer(true)">保存并继续录入</el-button>
        <el-button :type="answerForm.manual_entry ? 'primary' : 'default'" :loading="answerSaving" :disabled="answerForm.manual_entry && !entryScopeForQuestion" @click="saveAnswer()">保存草稿</el-button>
        <el-button v-if="!answerForm.manual_entry" type="primary" :loading="answerSaving"
          :disabled="!answerForm.scope || !answerForm.draft_revision || answerDirty" @click="publishSavedAnswer">发布草稿</el-button>
      </template>
    </el-dialog>

    <KnowledgeAnswerReviewDialog ref="answerReviewDialog" :models="qaModels" :current-scope="knowledgeScopePayload(qaScope)" @saved="onAnswerReviewSaved" />
    <el-dialog v-model="historyVisible" title="答案变更记录" width="650px">
      <el-timeline v-if="answerHistory.length">
        <el-timeline-item v-for="revision in answerHistory" :key="revision.draft_revision ? `draft-${revision.draft_revision}` : `version-${revision.version}`" :timestamp="revision.created_at">
          <strong class="revision-note">{{ revision.review_status === 'draft' ? '草稿编辑' : `v${revision.version}` }} · {{ revision.change_note || '未填写变更说明' }}</strong>
          <KnowledgeAnswerBody :text="revision.answer_text" />
        </el-timeline-item>
      </el-timeline>
      <el-empty v-else description="暂无变更记录" />
    </el-dialog>
  </div>
  <KnowledgeCitationViewer ref="citationViewer" />
</template>

<script setup>
import KnowledgeHistoryTrace from '../components/KnowledgeHistoryTrace.vue'
import KnowledgeReleaseHistoryWorkspace from '../components/KnowledgeReleaseHistoryWorkspace.vue'
import KnowledgeFeatureDetail from '../components/KnowledgeFeatureDetail.vue'
import KnowledgeParameterWorkspace from '../components/KnowledgeParameterWorkspace.vue' 
import KnowledgeCitationViewer from '../components/KnowledgeCitationViewer.vue'
import KnowledgeAnswerBody from '../components/KnowledgeAnswerBody.vue'
import KnowledgeConfigurationAnswer from '../components/KnowledgeConfigurationAnswer.vue'
import KnowledgeDraftCitations from '../components/KnowledgeDraftCitations.vue'
import { canViewUnverifiedOriginal } from '../utils/knowledgeCitation'
import KnowledgeEvidenceAnswer from '../components/KnowledgeEvidenceAnswer.vue'
import { questionDisplayText, answerDisplayText, answerPreviewText } from '../utils/knowledgeNames'
import { computed, onMounted, onBeforeUnmount, nextTick, reactive, ref, watch } from 'vue'
import { useWorkspaceRefresh } from '../utils/useWorkspaceRefresh'
import { knowledgeScopePayload, knowledgeScopeLabel, knowledgeScopeFingerprint } from '../utils/knowledgeQueryScope'
import { groupKnowledgeSearchSources } from '../utils/knowledgeSearchSources'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Plus, Search } from '@element-plus/icons-vue'
import TableColumnSettings from '../components/TableColumnSettings.vue'
import KnowledgeAnswerReviewDialog from '../components/KnowledgeAnswerReviewDialog.vue'
import KnowledgeQuestionWorkbook from '../components/KnowledgeQuestionWorkbook.vue'
import { QA_COLUMNS, answerReviewLabel, canDeletePendingQuestion } from '../utils/knowledgeAnswerReview'
import { loadColumnLayout, saveColumnLayout, normalizeColumnLayout } from '../utils/tableColumnLayout'
import {
  askKnowledgeQuestion,
  createKnowledgeDraft,
  previewKnowledgeDraftScope,
  getKnowledgeQuestion,
  getKnowledgeConfigurationIssues,
  getKnowledgeAnswerHistory,
  getKnowledgeDocuments,
  getKnowledgeQuestions,
  deleteKnowledgePendingQuestion,
  getKnowledgeQuestionCandidates,
  publishKnowledgeAnswer,
  reviseKnowledgeDraft,
  getModels,
  getSeriesList
} from '../api/data'

const route = useRoute()
const router = useRouter()
const activeTab = ref('qa')
const evidenceAnswer = ref(null)
const citationViewer = ref(null)
const parameterWorkspace = ref(null)
const openParameterTopic = async id => {
  const sourceTab = activeTab.value
  if (await parameterWorkspace.value?.openFromQuestion(id) && activeTab.value === sourceTab) activeTab.value = 'parameters'
}
watch(() => route.query.tab, (tab) => {
  if (tab === 'features') {
    router.replace({ path: '/template-features' })
  } else if (tab === 'registration') {
    router.replace({ path: '/registration-manage' })
  } else if (tab === 'documents') {
    router.replace({ path: '/release', query: { tab: 'documents' } })
  } else {
    activeTab.value = ['qa', 'maintenance', 'history', 'parameters', 'feature-detail'].includes(tab) ? tab : 'qa'
  }
}, { immediate: true })
const onKnowledgeTabChange = tab => {
  if (route.query.tab === 'maintenance' || tab === 'maintenance') {
    router.replace({ query: { ...route.query, tab: tab === 'qa' ? undefined : tab } })
  }
}
const documents = ref([])

const qaQuestion = ref('')
const qaScope = reactive({ market: '', product_model_id: null, software_version: '' })
const qaModels = ref([])
const qaModelsLoading = ref(false)
const qaModelsError = ref(false)
const qaQueueMode = ref('all')
const modelsForMarket = market => qaModels.value.filter(model => (
  !market || model.series_name.endsWith(market === 'domestic' ? '-China' : '-Oversea')
))
const qaAvailableModels = computed(() => modelsForMarket(qaScope.market))
const loadQaModels = async () => {
  qaModelsLoading.value = true
  qaModelsError.value = false
  try {
    const [models, series] = await Promise.all([getModels(null, { limit: 1000, include_disabled: true }), getSeriesList({ limit: 1000 })])
    const names = new Map((series.items || series).map(row => [row.id, row.name]))
    qaModels.value = (models.items || []).map(model => ({ ...model, series_name: names.get(model.series_id) || '' }))
  } catch {
    qaModels.value = []
    qaModelsError.value = true
  } finally {
    qaModelsLoading.value = false
  }
}
const qaAsking = ref(false)
const qaResult = ref(null)
const qaCandidateLimit = ref(20)
const qaSourceGroups = computed(() => groupKnowledgeSearchSources(qaResult.value?.candidates || []))
const searchSourceTitle = source => {
  const scope = knowledgeScopeLabel({ ...source, model_name: source.product_series })
  if (source.document_type !== 'release_note' || !source.product_series || !source.software_version) {
    return [source.document_title, scope].filter(Boolean).join(' · ')
  }
  return [scope, !['domestic', 'overseas'].includes(source.market) ? '市场未标注' : ''].filter(Boolean).join(' · ')
}
const evidenceQueryScope = computed(() => {
  const scope = qaResult.value?.scope
  const selected = knowledgeScopePayload(scope || {})
  return selected ? { ...selected, country: scope.country || null } : null
})
const qaStatus = ref('draft')
const qaQuestions = ref([])
const qaListLoading = ref(false)
const qaSearch = ref(''), qaTotal = ref(0), qaPage = ref(1), qaPageSize = ref(20)
const qaDecisions = ref([]), qaSourceGaps = ref([])
const visibleDecisions = computed(() => qaDecisions.value.filter(row => JSON.stringify(row).toLowerCase().includes(qaSearch.value.trim().toLowerCase())))
const scopeFieldLabels = { market: '市场', product_model_id: '完整机型', software_version: '软件版本' }
const qaTable = ref(null), qaTableArea = ref(null), qaTableHeight = ref(360), answerReviewDialog = ref(null)
const qaColumnStorageKey = 'knowledge-questions-column-layout-v1'
const qaColumnStorage = { getItem: key => localStorage.getItem(key), setItem: (key, value) => localStorage.setItem(key, value) }
const qaColumnLayout = ref(loadColumnLayout(qaColumnStorage, qaColumnStorageKey, QA_COLUMNS, message => ElMessage.warning(message)))
const qaVisibleColumns = computed(() => qaColumnLayout.value.filter(column => column.visible))
const qaColumnStructureKey = computed(() => qaVisibleColumns.value.map(column => `${column.key}:${column.fixed}`).join('|'))
const applyQaColumnLayout = value => { qaColumnLayout.value = normalizeColumnLayout(QA_COLUMNS, value); saveColumnLayout(qaColumnStorage, qaColumnStorageKey, qaColumnLayout.value, message => ElMessage.warning(message)) }
const resizeQaColumn = (width, _old, column) => applyQaColumnLayout(qaColumnLayout.value.map(item => item.key === column.property ? { ...item, width } : item))
const openAnswerReview = row => answerReviewDialog.value?.open(row)
const deletingQuestionId = ref(null)
const removePendingQuestion = async row => {
  if (!canDeletePendingQuestion(row) || deletingQuestionId.value !== null) return
  deletingQuestionId.value = row.id
  try {
    try {
      await ElMessageBox.confirm(
        `确定删除「${questionDisplayText(row)}」？问题及其草稿将被删除。`,
        '删除待确认问题',
        { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
      )
    } catch {
      return
    }
    await deleteKnowledgePendingQuestion(row)
    ElMessage.success('待确认问题已删除')
    qaPage.value = 1
    await loadQaQuestions()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '删除待确认问题失败')
  } finally {
    deletingQuestionId.value = null
  }
}
const onAnswerReviewSaved = async () => { qaPage.value = 1; await loadQaQuestions() }
const searchQaQuestions = () => { qaPage.value = 1; loadQaQuestions() }
const onWorkbookSaved = () => searchQaQuestions()
const clearQaFilters = () => { qaSearch.value = ''; searchQaQuestions() }
const updateQaTableHeight = () => { if (qaTableArea.value) qaTableHeight.value = Math.max(260, window.innerHeight - Math.max(0, qaTableArea.value.getBoundingClientRect().top) - 80) }
let qaResizeObserver
const answerDialogVisible = ref(false)
const answerSaving = ref(false)
const answerQuestionInput = ref(null)
const focusNewQuestion = () => { if (answerForm.value.manual_entry) answerQuestionInput.value?.focus() }
const answerHistory = ref([])
const answerCandidates = ref([])
const candidateLoading = ref(false)
const historyVisible = ref(false)
const answerForm = ref({
  question_id: null,
  question_text: '',
  version: 0,
  review_status: '',
  previous_change_note: '',
  answer_text: '',
  alias_text: '',
  citations: [],
  original_citations: [],
  saved_citations: [],
  change_note: ''
})

const entryScopePreview = ref(null)
const entryScopeError = ref('')
const entryScopeForQuestion = computed(() =>
  entryScopePreview.value?.question === answerForm.value.question_text.trim() ? entryScopePreview.value : null)
watch(() => answerDialogVisible.value && answerForm.value.manual_entry ? answerForm.value.question_text.trim() : '', (question, _, onCleanup) => {
  entryScopePreview.value = null
  entryScopeError.value = ''
  if (question.length < 2) return
  let cancelled = false
  const timer = setTimeout(async () => {
    try {
      const scope = await previewKnowledgeDraftScope(question)
      if (!cancelled) entryScopePreview.value = { question, scope }
    } catch (error) {
      if (!cancelled) entryScopeError.value = error?.response?.data?.detail || '范围识别暂不可用，请重试'
    }
  }, 250)
  onCleanup(() => { cancelled = true; clearTimeout(timer) })
})

const loadDocuments = async () => {
  try {
    const result = await getKnowledgeDocuments({ limit: 200 })
    documents.value = result.items || []
  } catch {
    ElMessage.error('引用资料加载失败')
  }
}

let qaAskRequestId = 0
let qaQueueRequestId = 0
const onQaScopeInput = () => {
  qaAskRequestId += 1
  qaQueueRequestId += 1
  qaResult.value = null
  qaQuestions.value = []
  qaAsking.value = false
  qaListLoading.value = false
  qaTotal.value = 0
  qaPage.value = 1
}
const onQaScopeChange = () => {
  onQaScopeInput()
  loadQaQuestions()
}
const onQaMarketChange = () => {
  qaScope.product_model_id = null
  onQaScopeChange()
}
const askQuestion = async () => {
  const question = qaQuestion.value.trim()
  if (!question) {
    ElMessage.warning('请输入问题')
    return
  }
  const scope = {
    market: qaScope.market || null, product_model_id: qaScope.product_model_id || null,
    software_version: String(qaScope.software_version || '').trim() || null
  }
  const requestId = ++qaAskRequestId
  const fingerprint = knowledgeScopeFingerprint(qaScope)
  qaAsking.value = true
  qaResult.value = null
  try {
    const result = await askKnowledgeQuestion({ question, scope, unified: true })
    if (requestId !== qaAskRequestId || fingerprint !== knowledgeScopeFingerprint(qaScope)) return
    qaCandidateLimit.value = 20
    qaResult.value = result
    if (result.status === 'pending' && result.scope && !result.history_trace?.events?.length) {
      await nextTick()
      if (requestId === qaAskRequestId && evidenceAnswer.value) await evidenceAnswer.value.run()
    }
  } catch (error) {
    if (requestId === qaAskRequestId && fingerprint === knowledgeScopeFingerprint(qaScope)) {
      ElMessage.error(error?.response?.data?.detail || '问题查询失败')
    }
  } finally {
    if (requestId === qaAskRequestId) qaAsking.value = false
  }
}

const queueScope = computed(() => knowledgeScopePayload(qaScope))
const qaWorkbookFilters = computed(() => {
  const scope = queueScope.value
  const mode = qaQueueMode.value
  if (mode === 'selected' && !scope) return null
  return {
    managed: true,
    ...(qaStatus.value === 'answered' ? { status: 'answered' } : { workflow: qaStatus.value }),
    ...(qaSearch.value.trim() ? { q: qaSearch.value.trim() } : {}),
    ...(mode === 'selected' ? scope : mode === 'all' ? { all_scopes: true } : {})
  }
})

const loadQaQuestions = async () => {
  const requestId = ++qaQueueRequestId
  const mode = qaQueueMode.value
  const status = qaStatus.value
  const fingerprint = knowledgeScopeFingerprint(qaScope)
  qaListLoading.value = true
  qaQuestions.value = []
  qaTotal.value = 0
  try {
    if (status === 'judgement') {
      const result = await getKnowledgeConfigurationIssues()
      if (requestId === qaQueueRequestId) {
        qaDecisions.value = result.items || []
        qaSourceGaps.value = result.source_gaps || []
      }
      return
    }
    if (!qaWorkbookFilters.value) return
    const result = await getKnowledgeQuestions({
      ...qaWorkbookFilters.value, limit: qaPageSize.value, skip: (qaPage.value - 1) * qaPageSize.value,
    })
    if (requestId !== qaQueueRequestId || mode !== qaQueueMode.value || fingerprint !== knowledgeScopeFingerprint(qaScope)) return
    qaQuestions.value = result.items || []
    qaTotal.value = result.total || 0
    nextTick(updateQaTableHeight)
  } catch {
    if (requestId === qaQueueRequestId) ElMessage.error('问答队列加载失败')
  } finally {
    if (requestId === qaQueueRequestId) qaListLoading.value = false
  }
}

const qaReviewNotice = (status) => ({
  source_changed: '引用资料原文已变化，请核对依据后重新确认答案。',
  scope_changed: '引用资料的适用范围已变化，请核对范围后重新确认答案。',
  evidence_changed: '引用原文和适用范围均已变化，请核对依据后重新确认答案。'
}[status] || '')

const answerPreviewVisible = ref(false)
const answerTableTemplate = '| 项目 | 数值 |\n| --- | --- |\n| 测试条件 | 结果 |'
const insertAnswerTable = () => {
  const body = answerForm.value.answer_text.trimEnd()
  const updated = body ? `${body}\n\n${answerTableTemplate}` : answerTableTemplate
  if (updated.length > 20000) {
    ElMessage.warning('已达到答案长度上限')
    return
  }
  answerForm.value.answer_text = updated
  answerPreviewVisible.value = true
}
let answerDialogSessionId = 0
const queueQuestionText = row => qaStatus.value === 'draft' && row.draft ? row.draft.question_text : questionDisplayText(row)
const queueAnswer = row => qaStatus.value === 'draft' && row.draft ? row.draft : row.answer
const draftSourceCitations = draft => (draft?.source_versions || []).map((source, index) => ({
  id: index + 1,
  document_id: source.document_id,
  document_title: source.file_name,
  version_id: source.sha256,
  document_version: source.version,
  source_ref: source.source_ref
}))
const citationInput = citation => ({
  document_id: citation.document_id,
  source_ref: citation.source_ref || '',
  excerpt: citation.excerpt || ''
})
const answerFormState = form => JSON.stringify([
  form.question_text, form.answer_text, form.alias_text, form.citations, form.change_note, form.scope
])
const savedAnswerFormState = ref('')
const answerDirty = computed(() => answerFormState(answerForm.value) !== savedAnswerFormState.value)

const openAnswerDialog = async (question, { manualEntry = false } = {}) => {
  const dialogSession = ++answerDialogSessionId
  answerSaving.value = false
  answerPreviewVisible.value = false
  const draft = question.draft
  answerForm.value = {
    question_id: question.id,
    manual_entry: manualEntry,
    question_text: draft?.question_text ?? question.question_text,
    display_question_text: question.display_question_text,
    scope: question.scope || null,
    intake: question.intake || null,
    version: question.answer?.version || 0,
    draft_revision: draft?.revision || 0,
    source_changed: draft?.source_changed || false,
    review_status: question.answer?.review_status || '',
    previous_change_note: draft?.change_note || question.answer?.change_note || '',
    answer_text: draft?.answer_text ?? question.answer?.answer_text ?? '',
    alias_text: (draft?.alias_questions ?? question.alias_questions ?? []).join('\n'),
    citations: (draft?.citations ?? question.answer?.citations ?? []).map(citationInput),
    original_citations: question.answer?.citations || [],
    saved_citations: draftSourceCitations(draft),
    change_note: draft?.change_note || (manualEntry ? '首次录入问答' : '')
  }
  savedAnswerFormState.value = answerFormState(answerForm.value)
  answerDialogVisible.value = true
  answerCandidates.value = []
  candidateLoading.value = false
  if (!question.scope || !question.id) return
  candidateLoading.value = true
  try {
    const result = await getKnowledgeQuestionCandidates(question.id)
    if (dialogSession !== answerDialogSessionId || !answerDialogVisible.value) return
    answerCandidates.value = result.items || []
  } catch {
    if (dialogSession === answerDialogSessionId) ElMessage.error('材料候选依据加载失败')
  } finally {
    if (dialogSession === answerDialogSessionId) candidateLoading.value = false
  }
}

const openNewQuestion = () => openAnswerDialog({ question_text: '' }, { manualEntry: true })

const addCitation = () => answerForm.value.citations.push({ document_id: null, source_ref: '', excerpt: '' })
const removeCitation = (index) => answerForm.value.citations.splice(index, 1)
const parseQuestionAliases = (value) => value.split(/\r?\n/).map(item => item.trim()).filter(Boolean)

const editQueryDraft = async () => {
  const result = qaResult.value
  try {
    if (result.question_id) {
      const existing = await getKnowledgeQuestion(result.question_id)
      if (qaResult.value !== result) return
      await openAnswerDialog(existing)
      if (existing.draft || existing.answer) return
    } else {
      await openAnswerDialog({ question_text: result.question, scope: result.scope })
    }
    const claims = evidenceAnswer.value?.state.result?.claims || []
    const configured = result.configuration_answers || []
    const runtime = configured.flatMap(item => item.rows.filter(row => row.duration))
    const cell = value => String(value || '—').replaceAll('|', '\\|').replaceAll('\n', ' ')
    const runtimeTable = runtime.length ? [
      '| 电池 | 探头 | 模式 | 实测时长 | 测试条件 |', '| --- | --- | --- | --- | --- |',
      ...runtime.map(row => `| ${[row.battery, row.probe, row.mode, row.duration, row.conditions].map(cell).join(' | ')} |`)
    ].join('\n') : ''
    const summary = configured.flatMap(item => item.answer_text ? [item.answer_text] : []).join('\n')
    const sources = [
      ...claims.flatMap(claim => claim.citations.map(citation => ({
        document_id: citation.document_id, source_ref: citation.source_ref || (citation.page ? `第 ${citation.page} 页` : ''),
        excerpt: citation.quote
      }))),
      ...runtime.map(row => ({ document_id: row.document_id, source_ref: `工作表 ${row.sheet} · 第 ${row.row_number} 行`, excerpt: row.duration }))
    ]
    answerForm.value.answer_text = claims.map(claim => claim.text).join('\n\n') || [summary, runtimeTable].filter(Boolean).join('\n\n')
    answerForm.value.citations = [...new Map(sources.map(source => [JSON.stringify([source.document_id, source.source_ref]), source])).values()]
  } catch {
    ElMessage.error('草稿编辑器暂时无法打开，请重试')
  }
}

const requestAnswerClose = async (done = () => { answerDialogVisible.value = false }) => {
  if (answerSaving.value) return
  const session = answerDialogSessionId
  if (answerDirty.value) {
    try {
      await ElMessageBox.confirm('放弃本次草稿修改？', '未保存修改', { type: 'warning' })
    } catch {
      return
    }
  }
  if (session === answerDialogSessionId && !answerSaving.value) done()
}

const saveAnswer = async (continueEntering = false) => {
  if (answerSaving.value) return
  const form = answerForm.value
  if (form.question_text.trim().length < 2 || !form.answer_text.trim() || !form.change_note.trim()) {
    ElMessage.warning('请填写问题、答案和变更说明')
    return
  }
  const scope = form.question_id || form.manual_entry ? null : knowledgeScopePayload(form.scope || {})
  if (!form.question_id && !form.manual_entry && !scope) {
    ElMessage.warning('请为新问答选择市场和完整机型，并填写软件版本')
    return
  }
  if (form.citations.some(citation => !citation.document_id)) {
    ElMessage.warning('请选择答案依据对应的原始资料')
    return
  }
  answerSaving.value = true
  const dialogSession = answerDialogSessionId
  try {
    const payload = {
      question_text: form.question_text.trim(),
      answer_text: form.answer_text.trim(),
      change_note: form.change_note.trim(),
      expected_version: form.version,
      expected_draft_revision: form.draft_revision,
      alias_questions: parseQuestionAliases(form.alias_text),
      citations: form.citations.map(citationInput)
    }
    const saved = form.question_id
      ? await reviseKnowledgeDraft(form.question_id, payload)
      : await createKnowledgeDraft({ ...payload, ...(form.manual_entry
        ? { infer_scope: true } : { scope: { ...scope, country: form.scope?.country } }) })
    if (dialogSession === answerDialogSessionId) {
      form.question_id = saved.id ?? form.question_id
      form.draft_revision = saved.draft.revision
      form.source_changed = saved.draft.source_changed
      form.saved_citations = draftSourceCitations(saved.draft)
      savedAnswerFormState.value = answerFormState(form)
      qaStatus.value = 'draft'
      if (form.manual_entry) {
        qaQueueMode.value = 'all'
        qaSearch.value = ''
        qaPage.value = 1
      }
      ElMessage.success('草稿已保存')
    }
    await loadQaQuestions()
    if (dialogSession === answerDialogSessionId && form.manual_entry) {
      if (continueEntering) {
        await openNewQuestion()
        await nextTick()
        focusNewQuestion()
      } else {
        answerDialogVisible.value = false
      }
    }
  } catch (error) {
    if (dialogSession === answerDialogSessionId) ElMessage.error(error?.response?.data?.detail || '草稿保存失败')
  } finally {
    if (dialogSession === answerDialogSessionId) answerSaving.value = false
  }
}

const publishSavedAnswer = async () => {
  const form = answerForm.value
  if (answerSaving.value || !form.scope || !form.draft_revision || answerDirty.value) return
  answerSaving.value = true
  const dialogSession = answerDialogSessionId
  try {
    const savedScope = knowledgeScopeFingerprint(form.scope)
    const saved = await publishKnowledgeAnswer(form.question_id, { draft_revision: form.draft_revision })
    if (dialogSession === answerDialogSessionId) answerDialogVisible.value = false
    if (dialogSession === answerDialogSessionId && knowledgeScopePayload(qaScope) && savedScope === knowledgeScopeFingerprint(knowledgeScopePayload(qaScope))) {
      qaStatus.value = 'answered'
      qaResult.value = {
        status: 'answered', question_id: saved.id, question: saved.question_text, display_question_text: saved.display_question_text,
        match_type: 'exact', similarity: 1, answer: saved.answer, scope: saved.scope
      }
    }
    ElMessage.success('答案已发布')
    await loadQaQuestions()
  } catch (error) {
    if (dialogSession === answerDialogSessionId) ElMessage.error(error?.response?.data?.detail || '答案发布失败')
  } finally {
    if (dialogSession === answerDialogSessionId) answerSaving.value = false
  }
}

const showHistory = async (question) => {
  try {
    const result = await getKnowledgeAnswerHistory(question.id)
    answerHistory.value = result.items || []
    historyVisible.value = true
  } catch {
    ElMessage.error('变更记录加载失败')
  }
}

const openCitation = (citation) => citationViewer.value?.open(citation)
watch(() => JSON.stringify([qaQuestion.value, qaScope]), () => citationViewer.value?.close(), { flush: 'sync' })
watch(() => qaResult.value, () => citationViewer.value?.close(), { flush: 'sync' })
watch(() => answerCandidates.value, () => citationViewer.value?.close(), { flush: 'sync' })
watch(activeTab, () => {
  citationViewer.value?.close()
  evidenceAnswer.value?.closeCitation()
  if (activeTab.value === 'maintenance') nextTick(updateQaTableHeight)
}, { flush: 'sync' })

const useCandidate = (candidate) => {
  if (!answerForm.value.answer_text.trim()) answerForm.value.answer_text = candidate.excerpt
  const exists = answerForm.value.citations.some(citation => (
    citation.document_id === candidate.document_id
    && citation.source_ref === candidate.source_ref
  ))
  if (!exists) {
    answerForm.value.citations.push({
      document_id: candidate.document_id,
      source_ref: candidate.source_ref,
      excerpt: candidate.excerpt
    })
  }
  ElMessage.success('已加入答案草稿，请核对并完善表述')
}

useWorkspaceRefresh(() => Promise.all([
  loadQaModels(), loadQaQuestions(), loadDocuments()
]), { canRefresh: () => !answerDialogVisible.value && !answerSaving.value })
onMounted(() => {
  window.addEventListener('resize', updateQaTableHeight)
  nextTick(() => { updateQaTableHeight(); qaResizeObserver = new ResizeObserver(updateQaTableHeight); if (qaTableArea.value) qaResizeObserver.observe(qaTableArea.value.parentElement) })
})
onBeforeUnmount(() => { window.removeEventListener('resize', updateQaTableHeight); qaResizeObserver?.disconnect() })
</script>

<style scoped>
:global(.knowledge-draft-dialog) { display:flex; flex-direction:column; max-height:92vh; }
:global(.knowledge-draft-dialog .el-dialog__body) { min-height:0; overflow:auto; }
.revision-note { white-space:pre-wrap; overflow-wrap:anywhere; }
.answer-edit-tools { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-top:6px; width:100%; }
.answer-edit-tools .el-button + .el-button { margin-left:0; }
.answer-edit-tools span { font-size:12px; color:var(--el-text-color-secondary); }
.answer-editor-preview { margin-top:8px; padding:8px; border:1px solid var(--el-border-color-light); box-sizing:border-box; }
.qa-entry-scope { display: grid; gap: 2px; color: var(--el-text-color-secondary); line-height: 1.5; }
.qa-entry-scope strong { color: var(--el-text-color-primary); }
.qa-entry-scope-error { color: var(--el-color-danger); }
.qa-table-toolbar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin: 10px 0; }
.qa-table-toolbar > .el-input { max-width: 300px; min-width: 160px; flex: 1; }
.qa-table-toolbar > .el-button + .el-button { margin-left: 0; }
.qa-table-toolbar .qa-total { margin-left: auto; white-space: nowrap; }
.qa-table-area { width: 100%; min-width: 0; overflow: hidden; }
.qa-answer-preview { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; white-space: pre-line; overflow-wrap: anywhere; margin: 0; line-height: 1.55; }
.qa-answer-cell { display: flex; align-items: baseline; gap: 8px; }
.qa-answer-cell .el-button { flex: none; }
.qa-expanded-answer { padding: 8px 14px 10px; }
.qa-expanded-note, .qa-total { color: #64748b; font-size: 12px; }
.qa-expanded-note { white-space: pre-wrap; }
.qa-filter-header { display: flex; align-items: center; justify-content: space-between; gap: 2px; }
.qa-filter-button { width: 24px; height: 24px; padding: 3px; color: #94a3b8; }
.qa-filter-button.active { color: #2563eb; }
.qa-filter-options { display: flex; flex-direction: column; gap: 6px; }
.qa-filter-options > span { color: #64748b; font-size: 12px; }
.qa-filter-options .el-radio-group { display: flex; flex-direction: column; align-items: flex-start; }
.qa-pagination { margin-top: 10px; justify-content: flex-end; }
.qa-scope-controls { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.qa-scope-controls > * { flex: 0 1 180px; min-width: 140px; max-width: 100%; }
.qa-scope-controls > :nth-child(2) { flex-basis: 300px; }
.qa-scope-note { font-size: 12px; color: #64748b; margin: 4px 0 10px; }
.qa-queue-scope { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.qa-queue-scope > span { color: #64748b; font-size: 12px; }
.knowledge-page { position: relative; max-width: 1180px; margin: 0 auto; }
.knowledge-tabs { background: #fff; border-radius: 12px; padding: 0 18px 18px; border: 1px solid #e5e7eb; }
.knowledge-tabs :deep(.el-tabs__item) { color: #475569; }
.knowledge-tabs :deep(.el-tabs__item.is-active) { color: #1d4ed8; }
.qa-ask-panel { margin: 12px 0 14px; padding: 18px; border: 1px solid #bfdbfe; border-radius: 10px; background: linear-gradient(135deg, #eff6ff, #fff); }
.qa-ask-heading, .qa-result-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.qa-ask-heading { margin-bottom: 12px; }
.qa-ask-heading h3 { margin: 0; color: #1f2937; font-size: 16px; }
.qa-ask-heading p { margin: 5px 0 0; color: #475569; font-size: 12px; }
.qa-ask-actions { display: flex; align-items: center; justify-content: space-between; margin-top: 10px; color: #64748b; font-size: 11px; }
.qa-query-buttons { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
.qa-query-buttons > .el-button + .el-button { margin-left: 0; }
.qa-ask-panel :deep(.el-tag--success.el-tag--plain) { color: #166534; border-color: #16a34a; background: #f0fdf4; }
.qa-ask-panel :deep(.el-button--primary) { background: #1d4ed8; border-color: #1d4ed8; }
.qa-result { margin-bottom: 16px; padding: 17px 18px; border: 1px solid #bbf7d0; border-radius: 10px; background: #f0fdf4; }
.qa-result.pending { border-color: #fde68a; background: #fffbeb; }
.qa-parameter-topics { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; padding: 10px 12px; margin-bottom: 12px; border: 1px solid var(--el-border-color-light); border-radius: 6px; }
.qa-parameter-topics > span { color: var(--el-text-color-secondary); font-size: 12px; }
.qa-parameter-topics > .el-button + .el-button { margin-left: 0; }
.qa-result-heading { align-items: center; }
.qa-result-heading > div { display: flex; align-items: center; gap: 9px; }
.similarity-note, .qa-question-text, .answer-meta { color: #64748b; font-size: 12px; }
.qa-question-text { text-align: right; }
.qa-answer-text { margin: 15px 0 8px; color: #172554; font-size: 15px; line-height: 1.8; white-space: pre-wrap; }
.qa-pending-text { margin: 14px 0 0; color: #92400e; font-size: 13px; }
.candidate-evidence { margin-top: 14px; padding-top: 12px; border-top: 1px solid #fde68a; }
.candidate-heading h4 { margin: 0; color: #78350f; font-size: 14px; }
.candidate-heading p, .candidate-warning { margin: 4px 0 9px; color: #854d0e; font-size: 11px; }
.candidate-card { display: block; width: 100%; margin-top: 8px; padding: 10px 12px; border: 1px solid #fde68a; border-radius: 7px; background: #fff; color: #334155; text-align: left; cursor: pointer; }
.candidate-card > span { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.candidate-card small { color: #92400e; }
.candidate-card p { margin: 7px 0 0; color: #475569; font-size: 12px; line-height: 1.6; white-space: pre-wrap; }
.search-source-card { margin-top: 8px; padding: 8px 12px; border: 1px solid var(--el-border-color-light); border-radius: 6px; background: var(--el-bg-color); }
.search-source-heading, .search-source-links { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; }
.search-source-heading { justify-content: space-between; }
.search-source-links .el-button + .el-button { margin-left: 0; }
.search-source-excerpt { margin: 4px 0 0; color: var(--el-text-color-regular); font-size: 13px; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere; }
.search-source-translations { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 12px; }
.search-source-translations summary { cursor: pointer; width: fit-content; }
.answer-meta { display: flex; gap: 14px; }
.citation-section { display: flex; align-items: flex-start; gap: 12px; margin-top: 14px; padding-top: 12px; border-top: 1px solid rgba(148, 163, 184, 0.25); }
.citation-list { display: flex; flex-direction: column; gap: 7px; flex: 1; }
.citation-link { display: grid; grid-template-columns: minmax(180px, 1fr) auto; gap: 4px 12px; width: 100%; padding: 9px 11px; border: 1px solid #dbeafe; border-radius: 7px; background: #fff; color: #1d4ed8; text-align: left; cursor: pointer; }
.citation-link small { grid-column: 1 / -1; color: #64748b; }
.unverified-original { display:inline-block;margin-top:3px;font-size:12px;color:var(--el-text-color-secondary); }
.qa-queue { margin-top: 16px; }
.qa-queue :deep(.el-radio-button__inner) { color: #475569; }
.qa-queue :deep(.el-radio-button__original-radio:checked + .el-radio-button__inner) { color: #fff; background: #1d4ed8; border-color: #1d4ed8; }
.qa-queue :deep(.el-table .cell), .qa-queue :deep(.el-table__empty-text) { color: #334155; }
.answer-previous-change { margin: 10px 0; color: #64748b; font-size: 12px; }
.dialog-question { width: 100%; padding: 10px 12px; border-radius: 7px; background: #f8fafc; color: #334155; }
.citation-editor { display: flex; flex-direction: column; gap: 9px; width: 100%; }
.citation-editor-row { display: grid; grid-template-columns: 1.1fr 0.8fr 1.2fr auto; gap: 8px; }
.dialog-candidates { width: 100%; min-height: 48px; }
.dialog-candidate-card { margin-top: 8px; padding: 10px 12px; border: 1px solid #fde68a; border-radius: 7px; background: #fffbeb; }
.dialog-candidate-card > div { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.dialog-candidate-card span { color: #92400e; font-size: 11px; }
.dialog-candidate-card p { max-height: 120px; margin: 7px 0; overflow: auto; color: #475569; font-size: 12px; line-height: 1.6; white-space: pre-wrap; }
.el-timeline p { margin: 6px 0 0; color: #475569; line-height: 1.6; white-space: pre-wrap; }
.section-label { min-width: 66px; padding-top: 3px; color: #6b7280; font-size: 12px; }
.el-pagination { justify-content: flex-end; margin-top: 16px; }
</style>
