<template>
  <el-config-provider size="small">
  <div ref="configPageRef" class="config-page compact-view">
    <!-- 工具栏 -->
    <el-card class="toolbar-card" shadow="never">
      <div class="toolbar" :inert="applyingModelGroup || applyingPicker || reviewInteractionLocked">
        <div class="left">
          <div class="select-all-wrapper" :class="{ 'hide-tags': seriesPickerValues.length === seriesList.length && seriesList.length > 0 }">
            <el-select v-model="seriesPickerValues" :disabled="applyingModelGroup" placeholder="选择产品系列（可多选）" popper-class="config-picker series-picker" @visible-change="onSeriesDropdownVisibleChange" multiple collapse-tags collapse-tags-tooltip style="width: 200px">
            <template #header>
              <div style="display: flex; justify-content: space-between; padding: 4px 12px; gap: 8px;">
                <el-button size="small" @click="selectAllSeries" :disabled="seriesPickerValues.length === seriesList.length && seriesList.length > 0">全选</el-button>
                <el-button size="small" @click="clearAllSeries" :disabled="seriesPickerValues.length === 0">清空</el-button>
              </div>
            </template>
            <el-option v-for="s in seriesList" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
          <span v-if="seriesPickerValues.length === seriesList.length && seriesList.length > 0" class="select-all-label">ALL</span>
          </div>

          <div class="select-all-wrapper" :class="{ 'hide-tags': tempSelectedModels.length === allModelsMap.size && allModelsMap.size > 0 }">
          <el-select
            v-model="tempSelectedModels"
            :disabled="applyingModelGroup || !configReady"
            multiple
            collapse-tags
            collapse-tags-tooltip
            placeholder="选择产品型号（可多选）"
            style="width: 170px"
            popper-class="model-select-dropdown config-picker"
            @visible-change="onModelDropdownVisibleChange"
            @change="applyModelSelection"
            @keydown.capture="expandModelGroupsForKeyboard"
          >
            <template #header>
              <div style="padding: 4px 12px 8px;">
                <div v-if="modelSubseriesProblems.length" role="status" style="font-size:12px;color:#b88230;white-space:normal">{{ modelSubseriesProblems.join('；') }}</div>
                <el-input
                  v-model="modelFilterText"
                  placeholder="输入搜索型号..."
                  size="small"
                  clearable
                  @keydown.stop
                />
              </div>
              <div style="display: flex; justify-content: space-between; padding: 4px 12px; gap: 8px;">
                <el-button size="small" @click="selectAllModels" :disabled="allModelsMap.size === 0">全选</el-button>
                <el-button size="small" @click="clearAllModels" :disabled="tempSelectedModels.length === 0">取消</el-button>
                <el-button size="small" @click="invertModelSelection" :disabled="allModelsMap.size === 0">反选</el-button>
                <el-button size="small" @click="selectMatchingModels" :disabled="!modelFilterText.trim() || !matchingSelectableModelIds.length">选中匹配</el-button>
              </div>
            </template>
            <div v-for="section in filteredModelTree" :key="section.key" class="model-tree-section">
              <div v-if="section.combination" class="model-tree-group-heading">
              <button type="button" class="model-tree-heading model-tree-combination"
                :aria-expanded="isModelGroupExpanded(section)" :title="isModelGroupExpanded(section) ? '收起' : '展开'" @click.stop="toggleModelGroup(section)">
                <span aria-hidden="true">{{ isModelGroupExpanded(section) ? '▾' : '▸' }}</span>
                <span>{{ section.label }}</span><small>组合 · {{ section.subseriesCount }} 个子系列</small>
              </button>
                <span v-if="modelTreeSelectionLabel(section)" class="model-tree-selection">{{ modelTreeSelectionLabel(section) }}</span>
                <el-button link type="primary" :aria-label="modelTreeSelectionAction(section) + '组合 ' + section.label"
                  :title="modelTreeSelectionAction(section) + '此组合在当前系列范围内的全部机型（不受搜索影响）'"
                  :disabled="applyingModelGroup || reviewInteractionLocked" @click.stop="toggleModelTreeSelection(section)">{{ modelTreeSelectionAction(section) }}</el-button>
              </div>
              <div v-show="!section.combination || isModelGroupExpanded(section)" :class="{ 'model-tree-children': section.combination }">
                <div v-for="group in section.groups" :key="group.key">
                  <div class="model-tree-group-heading">
                    <button type="button" class="model-tree-heading" :aria-expanded="isModelGroupExpanded(group)" :title="isModelGroupExpanded(group) ? '收起' : '展开'" @click.stop="toggleModelGroup(group)">
                      <span aria-hidden="true">{{ isModelGroupExpanded(group) ? '▾' : '▸' }}</span>
                      <span>{{ group.label }}</span><small>{{ group.models.length }}</small>
                    </button>
                    <span v-if="modelTreeSelectionLabel(group)" class="model-tree-selection">{{ modelTreeSelectionLabel(group) }}</span>
                    <el-button v-if="group.subseries && !group.unavailable" link type="primary" :aria-label="modelTreeSelectionAction(group) + '子系列 ' + group.label"
                      :title="modelTreeSelectionAction(group) + '此子系列在当前系列范围内的全部机型（不受搜索影响）'"
                      :disabled="applyingModelGroup || reviewInteractionLocked" @click.stop="toggleModelTreeSelection(group)">{{ modelTreeSelectionAction(group) }}</el-button>
                    <span v-else-if="group.unavailable" class="model-tree-unavailable">当前不可选</span>
                  </div>
                  <div v-show="isModelGroupExpanded(group)" class="subseries-model-options">
                    <template v-for="m in group.models" :key="m.id">
                      <li v-if="m.unavailable" role="option" aria-disabled="true" class="el-select-dropdown__item is-disabled">{{ m.name }}</li>
                      <el-option v-else-if="primaryModelGroups.get(m.id) === group.key" :label="m.name" :value="m.id" />
                      <li v-else role="option" :aria-selected="tempSelectedModels.includes(m.id)" class="el-select-dropdown__item model-tree-duplicate" :class="{ 'is-selected': tempSelectedModels.includes(m.id) }"
                        tabindex="0" @click.stop="toggleTreeModel(m.id)" @keydown.enter.stop.prevent="toggleTreeModel(m.id)" @keydown.space.stop.prevent="toggleTreeModel(m.id)">
                        <span>{{ m.name }}</span><span v-if="tempSelectedModels.includes(m.id)" aria-hidden="true">✓</span>
                      </li>
                    </template>
                  </div>
                </div>
              </div>
            </div>
          </el-select>
          <span v-if="tempSelectedModels.length === allModelsMap.size && allModelsMap.size > 0" class="select-all-label">ALL</span>
          </div>

          <el-button :disabled="!configReady || loading || applyingModelGroup || reviewInteractionLocked" @click="manageSharedGroups">管理子系列与组合</el-button>
          <SubseriesCombinations :selection-key="JSON.stringify([selectedSeries, selectedModels])" :disabled="!configReady || loading || applyingModelGroup || reviewInteractionLocked" @apply="applyModelGroup" @edit="manageSharedGroups" />
          <el-popover ref="modelGroupsPopover" placement="bottom-start" :width="420" trigger="click">
            <template #reference><el-button :loading="applyingModelGroup">机型分组</el-button></template>
            <div class="model-groups-panel">
              <div class="model-groups-heading"><strong>机型分组</strong><span>保存在当前浏览器</span></div>
              <el-empty v-if="!savedModelGroups.length" description="选好机型后，保存为常用分组" :image-size="48" />
              <div v-for="group in savedModelGroups" :key="group.id" class="model-group-row">
                <el-button text class="model-group-name" :disabled="applyingModelGroup" :title="group.name" @click="applyModelGroup(group)">{{ group.name }} · {{ group.models.length }} 个</el-button>
                <div class="model-group-actions">
                  <el-button text :aria-label="'重命名分组 ' + group.name" @click="renameModelGroup(group)">重命名</el-button>
                  <el-button text :disabled="!selectedModels.length" :aria-label="'更新分组 ' + group.name" @click="updateModelGroup(group)">更新</el-button>
                  <el-button text type="danger" :aria-label="'删除分组 ' + group.name" @click="deleteModelGroup(group)">删除</el-button>
                </div>
              </div>
              <el-button type="primary" :disabled="!selectedModels.length || applyingModelGroup" @click="saveCurrentModelGroup">保存当前选中机型</el-button>
            </div>
          </el-popover>

          <div class="select-all-wrapper" :class="{ 'hide-tags': categoryPickerValues.length === categoryOptions.length && categoryOptions.length > 0 }">
          <el-select
            v-model="categoryPickerValues"
            :disabled="applyingModelGroup"
            multiple
            collapse-tags
            collapse-tags-tooltip
            placeholder="选择分类（可多选）"
            style="width: 200px"
            popper-class="config-picker category-picker"
            @visible-change="onCategoryDropdownVisibleChange"
          >
            <el-option label="Optional Features" value="Optional Features" />
            <el-option label="Optional peripherals" value="Optional peripherals" />
            <el-option label="*Optional peripherals(Preassemble in Factory)" value="*Optional peripherals(Preassemble in Factory)" />
            <el-option label="Probes" value="Probes" />
            <el-option label="Biopsy guide" value="Biopsy guide" />
          </el-select>
          <span v-if="categoryPickerValues.length === categoryOptions.length && categoryOptions.length > 0" class="select-all-label">ALL</span>
          </div>

          <el-input
            v-model="searchText"
            :disabled="applyingModelGroup"
            placeholder="搜索功能/IPN（逗号分隔）"
            aria-label="搜索功能或 IPN"
            title="多个关键词用逗号、顿号或分号分隔，也可粘贴多行"
            style="width: 200px"
            clearable
            @input="queueSearch"
            @keyup.enter="flushSearch"
            @paste="pasteSearchTerms"
            @clear="flushSearch"
          />

          <el-button v-if="hasActiveFilters" link type="primary" @click="resetActiveFilters">清除筛选</el-button>

          <el-popover ref="popoverRef" placement="bottom" :width="320" trigger="click" @before-enter="initTempColumns" @before-leave="applyTempColumns">
            <template #reference>
              <el-button :icon="Setting">列筛选</el-button>
            </template>
            <div class="column-filter">
              <div class="filter-title">固定列（至少固定一列）</div>
              <div class="column-row">
                <el-checkbox v-model="tempVisibleColumns.rd_name">研发名称</el-checkbox>
                <el-checkbox v-model="tempFixedColumns.rd_name" :disabled="!tempVisibleColumns.rd_name">固定</el-checkbox>
              </div>
              <div class="column-row">
                <el-checkbox v-model="tempVisibleColumns.v_code">V代码</el-checkbox>
                <el-checkbox v-model="tempFixedColumns.v_code" :disabled="!tempVisibleColumns.v_code">固定</el-checkbox>
              </div>
              <div class="column-row">
                <el-checkbox v-model="tempVisibleColumns.ipn">IPN号</el-checkbox>
                <el-checkbox v-model="tempFixedColumns.ipn" :disabled="!tempVisibleColumns.ipn">固定</el-checkbox>
              </div>
              <div class="column-row">
                <el-checkbox v-model="tempVisibleColumns.zh_desc">中文描述</el-checkbox>
                <el-checkbox v-model="tempFixedColumns.zh_desc" :disabled="!tempVisibleColumns.zh_desc">固定</el-checkbox>
              </div>
              <div class="column-row">
                <el-checkbox v-model="tempVisibleColumns.en_desc">英文描述</el-checkbox>
                <el-checkbox v-model="tempFixedColumns.en_desc" :disabled="!tempVisibleColumns.en_desc">固定</el-checkbox>
              </div>
              <el-divider />
              <div class="filter-title">型号配置列</div>
              <el-checkbox v-model="tempVisibleColumns.final_config">最终配置</el-checkbox>
              <el-checkbox v-model="tempVisibleColumns.current_config">当前配置</el-checkbox>
              <el-checkbox v-model="tempVisibleColumns.selection_config">选型类别</el-checkbox>
              <el-checkbox v-model="tempVisibleColumns.rd_status">研发状态</el-checkbox>
              <el-divider />
              <el-button size="small" @click="resetTempColumns">重置</el-button>
              <el-button type="primary" size="small" @click="applyTempColumnsAndClose">应用</el-button>
            </div>
          </el-popover>
        </div>

        <div class="right">
          <el-upload
            :show-file-list="false"
            :http-request="handleMultiFileUpload"
            accept=".xlsx,.xls"
            multiple
            :disabled="previewLoading || importing"
          >
            <el-button type="primary" :icon="Upload" :loading="previewLoading" :disabled="importing">{{ previewLoading ? '正在分析Excel' : '导入Excel' }}</el-button>
          </el-upload>
          <el-dropdown trigger="click" :disabled="exporting || !configReady || loading || applyingModelGroup || reviewInteractionLocked" @command="handleExport">
            <el-button :icon="Download" :loading="exporting" :disabled="!configReady || loading || applyingModelGroup || reviewInteractionLocked">
              导出Excel<el-icon class="el-icon--right"><ArrowDown /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="original" title="仅导出所选机型中与最近导入原表匹配的机型，保留全部行及格式">按导入原表导出全部</el-dropdown-item>
                <el-dropdown-item command="filtered" title="导出所有符合当前筛选条件的行，包含其他页">导出当前筛选结果</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <!-- 批量操作 -->
          <el-dropdown v-if="selectedSeries.length > 0" @command="handleBatchOperation">
            <el-button type="warning" :loading="discardSubmitting">
              批量操作 ({{ selectedSeries.length }})<el-icon class="el-icon--right"><ArrowDown /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="batchDiscard">批量撤销草稿</el-dropdown-item>
                <el-dropdown-item command="batchSubmit">批量提交草稿</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <el-button type="success" :icon="DocumentChecked" @click="handleCreateVersion">创建版本</el-button>
          <el-button
            :type="showRdIncomplete ? 'primary' : 'default'"
            :icon="EditPen"
            @click="showRdIncomplete = !showRdIncomplete"
          >{{ showRdIncomplete ? '取消标记' : '标记未完成' }}</el-button>
          <el-button
            v-if="showRdIncomplete"
            type="danger"
            :icon="DocumentChecked"
            :loading="rdCompleteSubmitting"
            @click="handleBatchCompleteRdStatus"
          >
            一键完成
          </el-button>
          <el-button
            v-if="selectedModels.length >= 2"
            :type="showDiffOnly ? 'primary' : 'default'"
            :icon="Filter"
            @click="toggleDiffFilter"
          >仅差异项</el-button>
          <div class="select-item" v-if="selectedModels.length >= 2">
            <label>参考机型：</label>
            <el-select v-model="referenceModel" style="width: 120px" placeholder="选择参考机型" @change="onDiffFilterChange">
              <el-option-group
                v-for="group in modelGroups"
                :key="group.seriesId"
                :label="group.seriesName"
              >
                <el-option
                  v-for="m in group.models.filter(m => selectedModels.includes(m.id))"
                  :key="m.id"
                  :label="m.name"
                  :value="m.id"
                />
              </el-option-group>
            </el-select>
          </div>
        </div>
      </div>
    </el-card>

    <!-- 草稿状态栏 -->
    <transition name="el-zoom-in-top">
      <el-card v-if="draftItemSummary.total > 0 || draftFilterMode" class="draft-bar" shadow="never" :inert="configLoading || reviewInteractionLocked || !!configLoadError">
        <div class="draft-info">
          <el-icon><EditPen /></el-icon>
          <span>当前筛选内 <strong>{{ draftItemSummary.total }}</strong> 个配置项有变更：</span>
          <el-tag
            :type="getDraftTagType('all')"
            size="small"
            class="clickable-tag"
            @click="toggleDraftFilter('all')"
          >
            全部草稿 {{ draftItemSummary.total }}
          </el-tag>
          <el-tag
            v-if="draftItemSummary.create > 0"
            :type="getDraftTagType('create')"
            size="small"
            class="clickable-tag"
            @click="toggleDraftFilter('create')"
          >
            新增 {{ draftItemSummary.create }}
          </el-tag>
          <el-tag
            v-if="draftItemSummary.update > 0"
            :type="getDraftTagType('update')"
            size="small"
            class="clickable-tag"
            @click="toggleDraftFilter('update')"
          >
            修改 {{ draftItemSummary.update }}
          </el-tag>
          <el-tag
            v-if="draftItemSummary.delete > 0"
            :type="getDraftTagType('delete')"
            size="small"
            class="clickable-tag"
            @click="toggleDraftFilter('delete')"
          >
            删除 {{ draftItemSummary.delete }}
          </el-tag>
          <label v-if="selectedImportedCount || excludeImportedModels" class="draft-exclude-models">
            <input type="checkbox" :checked="excludeImportedModels" @change="toggleImportedModelFilter" />
            排除新增机型（{{ selectedImportedCount }}）
          </label>
          <el-button
            v-if="draftFilterMode"
            type="primary"
            link
            size="small"
            @click="clearDraftFilter()"
            style="color: white; margin-left: 10px;"
          >
            显示全部
          </el-button>
          <div class="draft-actions">
            <el-button type="primary" size="small" @click="handleSubmitDraft()">提交发布</el-button>
            <el-button size="small" :loading="discardSubmitting" @click="handleDiscardDraft">废弃全部</el-button>
            <el-button v-if="draftModels.length > 0" size="small" type="info" plain @click="showModelBar = !showModelBar">
              按机型提交
            </el-button>
            <el-button size="small" type="info" plain @click="draftExpanded = !draftExpanded">
              <el-icon :class="{ 'is-rotated': draftExpanded }"><ArrowDown /></el-icon>
              {{ draftExpanded ? '收起列表' : '查看列表' }}
            </el-button>
          </div>
        </div>

        <div class="draft-count-note">
          <span v-if="excludeImportedModels">仅统计原有机型的草稿。提交和废弃范围不受此筛选影响。</span>
          <span v-else>配置项按行去重，同一项可同时包含新增、修改或删除，分类数量不能直接相加。</span>
        </div>

        <!-- 机型筛选栏（默认隐藏） -->
        <div v-if="draftModels.length > 0 && showModelBar" class="draft-model-bar">
          <span class="model-bar-label">按机型提交：</span>
          <el-tag
            v-for="m in draftModels"
            :key="m.id"
            size="small"
            :type="selectedDraftModelIds.has(m.id) ? 'primary' : 'info'"
            class="clickable-tag"
            @click="toggleDraftModel(m.id)"
          >{{ m.name }}</el-tag>
          <el-button
            v-if="selectedDraftModelIds.size > 0"
            type="primary"
            size="small"
            @click="handleSubmitModel"
          >提交选中机型</el-button>
          <el-button
            v-if="selectedDraftModelIds.size > 0"
            link
            size="small"
            @click="selectedDraftModelIds = new Set()"
            style="color: rgba(255,255,255,0.7);"
          >清除</el-button>
        </div>

        <!-- 可展开的草稿项列表 -->
        <div v-show="draftExpanded" class="draft-items-panel">
          <div class="draft-items-header">
            <el-checkbox
              :checked="allDraftSelected"
              :indeterminate="someDraftSelected"
              @change="toggleSelectAll"
            >全选</el-checkbox>
            <span class="selected-count">已选 {{ selectedDraftItemIds.size }} 项</span>
            <el-button
              type="primary"
              size="small"
              :disabled="selectedDraftItemIds.size === 0"
              @click="handleSubmitDraft(selectedDraftItemIds)"
            >提交选中项</el-button>
          </div>
          <div class="draft-items-list">
            <div
              v-for="item in draftItems"
              :key="`${item.changeType}_${item.itemId}`"
              class="draft-item-row"
              :class="selectedDraftItemIds.has(item.itemId) ? 'is-selected' : ''"
            >
              <el-checkbox
                :checked="selectedDraftItemIds.has(item.itemId)"
                @change="(val) => toggleDraftItem(item.itemId, val)"
              />
              <el-tag size="small" :type="item.changeType === 'create' ? 'success' : (item.changeType === 'delete' ? 'danger' : 'warning')" class="change-badge">
                {{ item.changeType === 'create' ? '新增' : (item.changeType === 'delete' ? '删除' : '修改') }}
              </el-tag>
              <span class="item-name">{{ item.rdName }}</span>
              <span v-if="item.ipn" class="item-ipn">{{ item.ipn }}</span>
            </div>
          </div>
        </div>
      </el-card>
    </transition>

    <div v-if="draftSaveFeedback.pending || draftSaveFeedback.message" class="save-feedback" :inert="reviewInteractionLocked || !!configLoadError" role="status" aria-live="polite">
      <span>{{ draftSaveFeedback.pending ? `正在保存 ${draftSaveFeedback.pending} 处…` : draftSaveFeedback.message }}</span>
      <el-button v-if="draftSaveFeedback.lastCell && !draftSaveFeedback.pending" link type="primary" @click="undoLastCell">撤销该单元格草稿</el-button>
      <el-button v-if="draftSaveFeedback.failedCell && !draftSaveFeedback.pending" link type="primary" :title="`${draftSaveFeedback.failedCell.row.rd_name || '配置项 ' + draftSaveFeedback.failedCell.row.id} / ${getModelName(draftSaveFeedback.failedCell.modelId)} / ${fieldLabels[draftSaveFeedback.failedCell.field]}`" @click="retryFailedCell">{{ draftSaveFeedback.failedCell.action === 'undo' ? '重试撤销一处' : '重试保存一处' }}</el-button>
    </div>

    <!-- 批量操作栏 -->
    <transition name="el-zoom-in-top">
      <el-card v-if="selectedRows.length > 0" class="batch-bar" shadow="never" :inert="configLoading || reviewInteractionLocked || !!configLoadError">
        <div class="batch-info">
          <span v-if="selectedRows.length > 0">已选择 <strong>{{ selectedRows.length }}</strong> 行</span>
          <span v-if="false">已选择 <strong>{{ selectedCells.length }}</strong> 个单元格</span>
          <el-button v-if="selectedRows.length > 0" size="small" @click="handleBatchEdit">批量修改</el-button>
          <el-button v-if="false" type="primary" size="small" @click="pasteToSelectedCells">粘贴到选中单元格</el-button>
          <el-button size="small" @click="clearSelection">取消选择</el-button>
        </div>
      </el-card>
    </transition>

    <!-- 数据表格 -->
    <el-alert v-if="configLoadError" :title="configLoadError" type="error" show-icon :closable="false" class="config-load-error" role="alert">
      <el-button :loading="configRetrying" :disabled="loading || applyingModelGroup || reviewInteractionLocked" @click="retryConfiguration">重新加载</el-button>
    </el-alert>
    <el-card class="config-table-card" shadow="never" :inert="configLoading || reviewInteractionLocked || !!configLoadError">
      <el-table
        ref="tableRef"
        :data="paginatedTableData"
        border
        stripe
        :height="tableMaxHeight"
        v-loading="configLoading"
        :aria-busy="configLoading"
        :element-loading-text="pickerLoadingText"
        :class="{ 'updating-picker': applyingPicker }"
        @selection-change="handleSelectionChange"
        @header-dragend="onConfigDragEnd"
        @mouseup="onConfigMouseUp"
        row-key="id"
      >
        <el-table-column type="selection" width="40" fixed />

        <el-table-column v-if="visibleColumns.rd_name" :fixed="fixedColumns.rd_name ? 'left' : false" prop="rd_name" label="研发名称" width="220" show-overflow-tooltip />
        <el-table-column v-if="visibleColumns.v_code" :fixed="fixedColumns.v_code ? 'left' : false" prop="v_code" label="V代码" width="100" show-overflow-tooltip />
        <el-table-column v-if="visibleColumns.ipn" :fixed="fixedColumns.ipn ? 'left' : false" prop="ipn" label="IPN号" width="120" show-overflow-tooltip />
        <el-table-column v-if="visibleColumns.zh_desc" :fixed="fixedColumns.zh_desc ? 'left' : false" prop="zh_desc" label="中文描述" width="160" show-overflow-tooltip />
        <el-table-column v-if="visibleColumns.en_desc" :fixed="fixedColumns.en_desc ? 'left' : false" prop="en_desc" label="英文描述" width="160" show-overflow-tooltip />

        <template v-for="group in groupedSelectedModels" :key="group.seriesId">
          <el-table-column :label="group.seriesName">
            <el-table-column
              v-for="modelId in group.modelIds"
              :key="modelId"
              :label="getModelShortName(modelId)"
            >
          <el-table-column v-if="visibleColumns.final_config" label="最终配置" :width="fieldColWidths.final_config">
            <template #header>
              <div class="column-header-with-filter">
                <span>最终配置</span>
                <el-popover placement="bottom" :width="220" trigger="click" teleported popper-class="field-filter-popover" @before-enter="openFieldFilterPopover('final_config', modelId)" @before-leave="applyFieldFilterPopover('final_config', modelId)">
                  <template #reference>
                    <button type="button" class="filter-icon" :class="{ active: hasFieldFilter('final_config', modelId) }" :aria-label="`筛选 ${getModelName(modelId)} 的最终配置`" :title="`筛选最终配置`" @click.stop>
                      <el-icon><Filter /></el-icon>
                    </button>
                  </template>
                  <div class="filter-body">
                    <div class="filter-actions">
                      <el-button size="small" @click="selectAllFieldFilter('final_config', modelId)">全选</el-button>
                      <el-button size="small" @click="clearFieldFilter('final_config', modelId)">清空</el-button>
                    </div>
                    <el-checkbox-group v-model="pendingFieldFilters[getFilterKey('final_config', modelId)]" class="filter-checkboxes">
                      <el-checkbox v-for="v in (fieldFilterOptions[getFilterKey('final_config', modelId)] || [])" :key="v" :label="v" :value="v" />
                    </el-checkbox-group>
                  </div>
                </el-popover>
              </div>
            </template>
            <template #default="{ row }">
              <div
                v-if="row.model_values[modelId]"
                class="cell-value"
                :class="{
                  'cell-changed': (getCellState(row.id, modelId, 'final_config').isChanged) && !(showDiffOnly && row.model_values[modelId]?._hasDiff?.final_config),
                  'cell-created': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.final_config) && getCellState(row.id, modelId, 'final_config').changeType === 'create',
                  'cell-updated': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.final_config) && getCellState(row.id, modelId, 'final_config').changeType === 'update',
                  'cell-deleted': getCellState(row.id, modelId, 'final_config').changeType === 'delete',
                  'cell-selected': isCellSelected(row.id, modelId, 'final_config'),
                  'cell-focused': focusedCell?.rowId === row.id && focusedCell?.modelId === modelId && focusedCell?.field === 'final_config',
                  'cell-drag-target': isDragTarget(row.id, modelId, 'final_config'),
                  'cell-diff': row.model_values[modelId]?._hasDiff?.final_config
                }"
                :data-cell="`${row.id}-${modelId}-final_config`"
                @click="handleCellClick($event, row, modelId, 'final_config')"
                @contextmenu.prevent="showContextMenu($event, row, modelId, 'final_config')"
                @dragstart="handleDragStart($event, row, modelId, 'final_config')"
                @dragover="handleDragOver($event, row, modelId, 'final_config')"
                @drop="handleDrop($event, row, modelId, 'final_config')"
                @dragend="handleDragEnd"
                draggable="true"
              >
                <template v-if="editingCell?.rowId === row.id && editingCell?.modelId === modelId && editingCell?.field === 'final_config'">
                  <el-select
                    v-for="session in [editingCell]"
                    :key="session.id"
                    v-model="session.value"
                    size="small"
                    placeholder="-"
                    clearable
                    filterable
                    allow-create
                    @change="finishEdit(row, modelId, 'final_config', session.value, session)"
                    @blur="finishEdit(row, modelId, 'final_config', session.value, session)"
                    ref="editSelectRef"
                  >
                    <el-option v-for="v in enumValues.configValues" :key="v" :label="v" :value="v" />
                  </el-select>
                </template>
                <template v-else>
                  <span class="value-text">
                    {{ getCellState(row.id, modelId, 'final_config').changeType === 'delete'
                       ? (getDeleteOldValue(row.id, modelId, 'final_config') || '-')
                       : (row.model_values[modelId].final_config || '-') }}
                  </span>
                  <span v-if="getCellState(row.id, modelId, 'final_config').draftOldValue != null" class="original-hint">
                    ({{ getCellState(row.id, modelId, 'final_config').draftOldValue }})
                  </span>
                </template>
              </div>
            </template>
          </el-table-column>
          <el-table-column v-if="visibleColumns.current_config" label="当前配置" :width="fieldColWidths.current_config">
            <template #header>
              <div class="column-header-with-filter">
                <span>当前配置</span>
                <el-popover placement="bottom" :width="220" trigger="click" teleported popper-class="field-filter-popover" @before-enter="openFieldFilterPopover('current_config', modelId)" @before-leave="applyFieldFilterPopover('current_config', modelId)">
                  <template #reference>
                    <button type="button" class="filter-icon" :class="{ active: hasFieldFilter('current_config', modelId) }" :aria-label="`筛选 ${getModelName(modelId)} 的当前配置`" :title="`筛选当前配置`" @click.stop>
                      <el-icon><Filter /></el-icon>
                    </button>
                  </template>
                  <div class="filter-body">
                    <div class="filter-actions">
                      <el-button size="small" @click="selectAllFieldFilter('current_config', modelId)">全选</el-button>
                      <el-button size="small" @click="clearFieldFilter('current_config', modelId)">清空</el-button>
                    </div>
                    <el-checkbox-group v-model="pendingFieldFilters[getFilterKey('current_config', modelId)]" class="filter-checkboxes">
                      <el-checkbox v-for="v in (fieldFilterOptions[getFilterKey('current_config', modelId)] || [])" :key="v" :label="v" :value="v" />
                    </el-checkbox-group>
                  </div>
                </el-popover>
              </div>
            </template>
            <template #default="{ row }">
              <div
                v-if="row.model_values[modelId]"
                class="cell-value"
                :class="{
                  'cell-changed': (getCellState(row.id, modelId, 'current_config').isChanged) && !(showDiffOnly && row.model_values[modelId]?._hasDiff?.current_config),
                  'cell-created': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.current_config) && getCellState(row.id, modelId, 'current_config').changeType === 'create',
                  'cell-updated': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.current_config) && getCellState(row.id, modelId, 'current_config').changeType === 'update',
                  'cell-deleted': getCellState(row.id, modelId, 'current_config').changeType === 'delete',
                  'cell-selected': isCellSelected(row.id, modelId, 'current_config'),
                  'cell-focused': focusedCell?.rowId === row.id && focusedCell?.modelId === modelId && focusedCell?.field === 'current_config',
                  'cell-drag-target': isDragTarget(row.id, modelId, 'current_config'),
                  'cell-diff': row.model_values[modelId]?._hasDiff?.current_config
                }"
                :data-cell="`${row.id}-${modelId}-current_config`"
                @click="handleCellClick($event, row, modelId, 'current_config')"
                @contextmenu.prevent="showContextMenu($event, row, modelId, 'current_config')"
                @dragstart="handleDragStart($event, row, modelId, 'current_config')"
                @dragover="handleDragOver($event, row, modelId, 'current_config')"
                @drop="handleDrop($event, row, modelId, 'current_config')"
                @dragend="handleDragEnd"
                draggable="true"
              >
                <template v-if="editingCell?.rowId === row.id && editingCell?.modelId === modelId && editingCell?.field === 'current_config'">
                  <el-select
                    ref="editSelectRef"
                    v-for="session in [editingCell]"
                    :key="session.id"
                    v-model="session.value"
                    size="small"
                    placeholder="-"
                    clearable
                    filterable
                    allow-create
                    @change="finishEdit(row, modelId, 'current_config', session.value, session)"
                    @blur="finishEdit(row, modelId, 'current_config', session.value, session)"
                  >
                    <el-option v-for="v in enumValues.configValues" :key="v" :label="v" :value="v" />
                  </el-select>
                </template>
                <template v-else>
                  <span class="value-text">
                    {{ getCellState(row.id, modelId, 'current_config').changeType === 'delete'
                       ? (getDeleteOldValue(row.id, modelId, 'current_config') || '-')
                       : (row.model_values[modelId].current_config || '-') }}
                  </span>
                  <span v-if="getCellState(row.id, modelId, 'current_config').draftOldValue != null" class="original-hint">
                    ({{ getCellState(row.id, modelId, 'current_config').draftOldValue }})
                  </span>
                </template>
              </div>
            </template>
          </el-table-column>
          <el-table-column v-if="visibleColumns.selection_config" label="选型类别" :width="fieldColWidths.selection_config">
            <template #header>
              <div class="column-header-with-filter">
                <span>选型类别</span>
                <el-popover placement="bottom" :width="220" trigger="click" teleported popper-class="field-filter-popover" @before-enter="openFieldFilterPopover('selection_config', modelId)" @before-leave="applyFieldFilterPopover('selection_config', modelId)">
                  <template #reference>
                    <button type="button" class="filter-icon" :class="{ active: hasFieldFilter('selection_config', modelId) }" :aria-label="`筛选 ${getModelName(modelId)} 的选型类别`" :title="`筛选选型类别`" @click.stop>
                      <el-icon><Filter /></el-icon>
                    </button>
                  </template>
                  <div class="filter-body">
                    <div class="filter-actions">
                      <el-button size="small" @click="selectAllFieldFilter('selection_config', modelId)">全选</el-button>
                      <el-button size="small" @click="clearFieldFilter('selection_config', modelId)">清空</el-button>
                    </div>
                    <el-checkbox-group v-model="pendingFieldFilters[getFilterKey('selection_config', modelId)]" class="filter-checkboxes">
                      <el-checkbox v-for="v in (fieldFilterOptions[getFilterKey('selection_config', modelId)] || [])" :key="v" :label="v" :value="v" />
                    </el-checkbox-group>
                  </div>
                </el-popover>
              </div>
            </template>
            <template #default="{ row }">
              <div
                v-if="row.model_values[modelId]"
                class="cell-value"
                :class="{
                  'cell-changed': (getCellState(row.id, modelId, 'selection_config').isChanged) && !(showDiffOnly && row.model_values[modelId]?._hasDiff?.selection_config),
                  'cell-created': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.selection_config) && getCellState(row.id, modelId, 'selection_config').changeType === 'create',
                  'cell-updated': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.selection_config) && getCellState(row.id, modelId, 'selection_config').changeType === 'update',
                  'cell-deleted': getCellState(row.id, modelId, 'selection_config').changeType === 'delete',
                  'cell-selected': isCellSelected(row.id, modelId, 'selection_config'),
                  'cell-focused': focusedCell?.rowId === row.id && focusedCell?.modelId === modelId && focusedCell?.field === 'selection_config',
                  'cell-drag-target': isDragTarget(row.id, modelId, 'selection_config'),
                  'cell-diff': row.model_values[modelId]?._hasDiff?.selection_config
                }"
                :data-cell="`${row.id}-${modelId}-selection_config`"
                @click="handleCellClick($event, row, modelId, 'selection_config')"
                @contextmenu.prevent="showContextMenu($event, row, modelId, 'selection_config')"
                @dragstart="handleDragStart($event, row, modelId, 'selection_config')"
                @dragover="handleDragOver($event, row, modelId, 'selection_config')"
                @drop="handleDrop($event, row, modelId, 'selection_config')"
                @dragend="handleDragEnd"
                draggable="true"
              >
                <template v-if="editingCell?.rowId === row.id && editingCell?.modelId === modelId && editingCell?.field === 'selection_config'">
                  <el-select
                    ref="editSelectRef"
                    v-for="session in [editingCell]"
                    :key="session.id"
                    v-model="session.value"
                    size="small"
                    placeholder="-"
                    clearable
                    filterable
                    allow-create
                    @change="finishEdit(row, modelId, 'selection_config', session.value, session)"
                    @blur="finishEdit(row, modelId, 'selection_config', session.value, session)"
                  >
                    <el-option v-for="v in enumValues.selectionTypes" :key="v" :label="v" :value="v" />
                  </el-select>
                </template>
                <template v-else>
                  <span class="value-text">
                    {{ getCellState(row.id, modelId, 'selection_config').changeType === 'delete'
                       ? (getDeleteOldValue(row.id, modelId, 'selection_config') || '-')
                       : (row.model_values[modelId].selection_config || '-') }}
                  </span>
                  <span v-if="getCellState(row.id, modelId, 'selection_config').draftOldValue != null" class="original-hint">
                    ({{ getCellState(row.id, modelId, 'selection_config').draftOldValue }})
                  </span>
                </template>
              </div>
            </template>
          </el-table-column>
          <el-table-column v-if="visibleColumns.rd_status" label="研发状态" :width="fieldColWidths.rd_status">
            <template #header>
              <div class="column-header-with-filter">
                <span>研发状态</span>
                <el-popover placement="bottom" :width="220" trigger="click" teleported popper-class="field-filter-popover" @before-enter="openFieldFilterPopover('rd_status', modelId)" @before-leave="applyFieldFilterPopover('rd_status', modelId)">
                  <template #reference>
                    <button type="button" class="filter-icon" :class="{ active: hasFieldFilter('rd_status', modelId) }" :aria-label="`筛选 ${getModelName(modelId)} 的研发状态`" :title="`筛选研发状态`" @click.stop>
                      <el-icon><Filter /></el-icon>
                    </button>
                  </template>
                  <div class="filter-body">
                    <div class="filter-actions">
                      <el-button size="small" @click="selectAllFieldFilter('rd_status', modelId)">全选</el-button>
                      <el-button size="small" @click="clearFieldFilter('rd_status', modelId)">清空</el-button>
                    </div>
                    <el-checkbox-group v-model="pendingFieldFilters[getFilterKey('rd_status', modelId)]" class="filter-checkboxes">
                      <el-checkbox v-for="v in (fieldFilterOptions[getFilterKey('rd_status', modelId)] || [])" :key="v" :label="v" :value="v" />
                    </el-checkbox-group>
                  </div>
                </el-popover>
              </div>
            </template>
            <template #default="{ row }">
              <div
                v-if="row.model_values[modelId]"
                class="cell-value"
                :class="{
                  'cell-changed': (getCellState(row.id, modelId, 'rd_status').isChanged) && !(showDiffOnly && row.model_values[modelId]?._hasDiff?.rd_status),
                  'cell-created': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.rd_status) && getCellState(row.id, modelId, 'rd_status').changeType === 'create',
                  'cell-updated': !(showDiffOnly && row.model_values[modelId]?._hasDiff?.rd_status) && getCellState(row.id, modelId, 'rd_status').changeType === 'update',
                  'cell-deleted': getCellState(row.id, modelId, 'rd_status').changeType === 'delete',
                  'cell-selected': isCellSelected(row.id, modelId, 'rd_status'),
                  'cell-focused': focusedCell?.rowId === row.id && focusedCell?.modelId === modelId && focusedCell?.field === 'rd_status',
                  'cell-drag-target': isDragTarget(row.id, modelId, 'rd_status'),
                  'cell-diff': row.model_values[modelId]?._hasDiff?.rd_status,
                  'cell-rd-incomplete': showRdIncomplete && row.model_values[modelId].rd_status && row.model_values[modelId].rd_status !== '已完成' && row.model_values[modelId].rd_status !== 'N/A' && row.model_values[modelId].rd_status !== '-'
                }"
                :data-cell="`${row.id}-${modelId}-rd_status`"
                @click="handleCellClick($event, row, modelId, 'rd_status')"
                @contextmenu.prevent="showContextMenu($event, row, modelId, 'rd_status')"
                @dragstart="handleDragStart($event, row, modelId, 'rd_status')"
                @dragover="handleDragOver($event, row, modelId, 'rd_status')"
                @drop="handleDrop($event, row, modelId, 'rd_status')"
                @dragend="handleDragEnd"
                draggable="true"
              >
                <template v-if="editingCell?.rowId === row.id && editingCell?.modelId === modelId && editingCell?.field === 'rd_status'">
                  <el-select
                    ref="editSelectRef"
                    v-for="session in [editingCell]"
                    :key="session.id"
                    v-model="session.value"
                    size="small"
                    placeholder="-"
                    clearable
                    filterable
                    allow-create
                    @change="finishEdit(row, modelId, 'rd_status', session.value, session)"
                    @blur="finishEdit(row, modelId, 'rd_status', session.value, session)"
                  >
                    <el-option v-for="v in enumValues.rdStatuses" :key="v" :label="v" :value="v" />
                  </el-select>
                </template>
                <template v-else>
                  <span class="value-text">
                    {{ getCellState(row.id, modelId, 'rd_status').changeType === 'delete'
                       ? (getDeleteOldValue(row.id, modelId, 'rd_status') || '-')
                       : (row.model_values[modelId].rd_status || '-') }}
                  </span>
                  <span v-if="getCellState(row.id, modelId, 'rd_status').draftOldValue != null" class="original-hint">
                    ({{ getCellState(row.id, modelId, 'rd_status').draftOldValue }})
                  </span>
                </template>
              </div>
            </template>
          </el-table-column>
            </el-table-column>
          </el-table-column>
        </template>

        <template #empty>
          <el-empty :description="configEmptyState.description" :image-size="64">
            <el-button v-if="configEmptyState.action === 'models'" type="primary" @click="selectAllModels">选择该系列全部机型</el-button>
            <el-button v-else-if="configEmptyState.action === 'filters'" @click="resetActiveFilters">清除筛选</el-button>
          </el-empty>
        </template>
      </el-table>

      <!-- 分页（前端分页） -->
      <div class="pagination-wrapper" v-if="filteredTableData.length > 0">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :page-sizes="[50, 100, 200, 500]"
          :total="filteredTableData.length"
          layout="total, sizes, prev, pager, next, jumper"
        />
      </div>
    </el-card>

    <!-- 导入预览对话框 -->
    <el-dialog v-model="previewDialogVisible" title="导入影响预览" width="85%" top="5vh" :close-on-click-modal="!importing" :close-on-press-escape="!importing" :show-close="!importing">
      <div v-if="previewData" class="preview-content">
        <el-alert
          :title="`共选择 ${previewData.totalFiles} 个文件；文件内累计 ${previewData.totalModels} 个型号、${previewData.totalItems} 条配置行`"
          type="info"
          show-icon
          :closable="false"
          style="margin-bottom: 16px"
        />

        <el-table :data="previewData.files" border stripe size="small" style="margin-bottom: 16px">
          <el-table-column prop="filename" label="文件名" width="200" show-overflow-tooltip />
          <el-table-column prop="summary.totalModels" label="型号数" width="80" />
          <el-table-column prop="summary.totalItems" label="配置项数" width="100" />
          <el-table-column label="本文件影响（项×机型）" min-width="180"><template #default="{ row }">新增 {{ row.impact?.added || 0 }} / 修改 {{ row.impact?.modified || 0 }} / 删除 {{ row.impact?.deleted || 0 }}</template></el-table-column>
          <el-table-column label="系列" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">
              <el-tag v-for="s in row.series" :key="s.name" size="small" style="margin: 2px">{{ s.name }}</el-tag>
            </template>
          </el-table-column>
        </el-table>

        <div v-if="previewData.impact" class="import-impact">
          <el-alert type="warning" :closable="false" title="以下为相对当前工作配置的实际影响；文件按列表顺序导入，后面的文件可能覆盖前面的值。" />
          <p>配置项 × 机型：新增 <strong>{{ previewData.impact.added }}</strong>，修改 <strong>{{ previewData.impact.modified }}</strong>，删除 <strong>{{ previewData.impact.deleted }}</strong>，未变化 {{ previewData.impact.unchanged }}；共 {{ previewData.impact.changed_cells }} 处配置字段变更。</p>
          <p>共享基础信息：新增 {{ previewData.impact.item_counts?.added || 0 }} 项，修改 {{ previewData.impact.item_counts?.modified || 0 }} 项，删除 {{ previewData.impact.item_counts?.deleted || 0 }} 项；会影响这些配置项的相关机型。</p>
          <p class="scope-note"><strong>涉及 {{ impactModelGroups.length }} 个系列 / {{ previewData.impact.models.length }} 个机型</strong><span v-if="previewData.impact.changed_item_fields > 0">（含共享基础信息关联机型）</span>；涉及字段：{{ previewData.impact.fields.map(field => fieldLabels[field] || field).join('、') || '无' }}</p>
          <el-collapse>
            <el-collapse-item :title="`查看涉及机型（${previewData.impact.models.length} 个）`" name="models">
              <div class="impact-model-list" role="region" aria-label="按系列查看涉及机型">
                <div v-for="group in impactModelGroups" :key="group.seriesName" class="impact-model-group">
                  <strong>{{ group.seriesName }}（{{ group.models.length }} 个）</strong>
                  <div>
                    <el-tag v-for="model in group.models" :key="model.model_id || model.model_name" :title="model.model_name" size="small">{{ model.model_name }}</el-tag>
                  </div>
                </div>
              </div>
            </el-collapse-item>
            <el-collapse-item :title="`查看变更明细（${previewData.impact.total_changes} 条）`" name="impact">
              <el-alert v-if="previewData.impact.truncated" type="info" :closable="false" :title="`明细仅展示前 ${previewData.impact.detail_limit} 条，以上数量包含全部变更。`" />
              <el-table :data="previewData.impact.changes" max-height="300" size="small">
                <el-table-column prop="series_name" label="系列" min-width="110" />
                <el-table-column prop="model_name" label="机型" min-width="120" />
                <el-table-column prop="rd_name" label="研发名称" min-width="150" />
                <el-table-column prop="ipn" label="IPN号" width="100" />
                <el-table-column label="字段" min-width="100"><template #default="{ row }">{{ fieldLabels[row.field_name] || row.field_name }}</template></el-table-column>
                <el-table-column prop="old_value" label="当前工作值" min-width="100" />
                <el-table-column prop="new_value" label="导入值" min-width="100" />
                <el-table-column label="类型" width="75"><template #default="{ row }">{{ { create: '新增', added: '新增', update: '修改', modified: '修改', delete: '删除', deleted: '删除' }[row.change_type] || row.change_type }}</template></el-table-column>
              </el-table>
            </el-collapse-item>
          </el-collapse>
        </div>

        <el-tabs v-if="previewData.files.length === 1">
          <el-tab-pane label="型号列表">
            <el-tag v-for="m in previewData.files[0].series?.flatMap(s => s.models) || []" :key="m" style="margin: 4px">{{ m }}</el-tag>
          </el-tab-pane>
          <el-tab-pane label="分类统计">
            <el-tag v-for="c in previewData.allCategories" :key="c" style="margin: 4px">{{ c }}</el-tag>
          </el-tab-pane>
        </el-tabs>

        <!-- 导入进度 -->
        <div v-if="importing" style="margin-top: 16px">
          <el-progress :percentage="Math.round(importProgress.current / importProgress.total * 100)" />
          <p style="text-align: center; margin-top: 8px">正在导入第 {{ importProgress.current }} / {{ importProgress.total }} 个文件...</p>
        </div>
      </div>
      <template #footer>
        <el-button :disabled="importing" @click="previewDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmImport" :loading="importing">确认导入</el-button>
      </template>
    </el-dialog>

    <!-- 导入变更详情对话框 -->
    <!-- 批量修改对话框 -->
    <el-dialog v-model="batchEditDialogVisible" title="批量修改" width="540px" :close-on-click-modal="!batchEditSubmitting" :close-on-press-escape="!batchEditSubmitting" :show-close="!batchEditSubmitting">
      <el-form :model="batchEditForm" label-width="100px" :disabled="batchEditSubmitting || !!batchEditTargets">
        <el-form-item label="修改字段">
          <el-select v-model="batchEditForm.field" placeholder="选择要修改的字段">
            <el-option label="最终配置" value="final_config" />
            <el-option label="当前配置" value="current_config" />
            <el-option label="选型类别" value="selection_config" />
            <el-option label="研发状态" value="rd_status" />
          </el-select>
        </el-form-item>
        <el-form-item label="修改为">
          <el-select v-model="batchEditForm.value" placeholder="选择或输入值" filterable allow-create clearable>
            <el-option v-for="v in getBatchEditOptions()" :key="v" :label="v" :value="v" />
          </el-select>
        </el-form-item>
        <el-form-item label="应用范围">
          <el-radio-group v-model="batchEditForm.scope">
            <el-radio label="selected">仅选中行 ({{ selectedRows.length }}行)</el-radio>
            <el-radio label="filtered">当前筛选结果 ({{ filteredTableData.length }} 行，包含其他页)</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <el-alert :closable="false" type="info" :title="`${batchEditRowCount} 行 × ${batchEditModelCount} 个已选机型 × 1 个字段；仅修改这些目标，不包含筛选外行。`" />
      <p v-if="batchEditResult" role="status">保存成功 {{ batchEditResult.success }} 处，失败 {{ batchEditResult.failed }} 处，值未变 {{ batchEditResult.unchanged }} 处，无该机型配置 {{ batchEditResult.missing }} 处。</p>
      <template #footer>
        <el-button :disabled="batchEditSubmitting" @click="batchEditDialogVisible = false">关闭</el-button>
        <el-button type="primary" :loading="batchEditSubmitting" :disabled="batchEditSubmitting || !configReady || loading || !!configLoadError || applyingModelGroup || reviewInteractionLocked || !batchEditRowCount || !batchEditModelCount" @click="confirmBatchEdit">确认修改</el-button>
      </template>
    </el-dialog>

    <!-- 右键菜单 -->
    <div
      v-if="contextMenu.visible"
      ref="contextMenuRef"
      class="context-menu"
      :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px', visibility: contextMenu.positioned ? 'visible' : 'hidden' }"
      @click.stop
    >
      <div class="menu-item" @click="handleCopyCell">
        <el-icon><DocumentCopy /></el-icon>
        <span>复制</span>
      </div>
      <div class="menu-item" @click="handlePasteCell" :class="{ 'menu-disabled': !copiedCell }">
        <el-icon><CopyDocument /></el-icon>
        <span>粘贴</span>
      </div>
      <div class="menu-divider"></div>
      <div class="menu-item" @click="pasteToSelectedCells" :class="{ 'menu-disabled': !copiedCell || !contextMenu.scope?.selectedTargets.length }">
        <el-icon><CopyDocument /></el-icon>
        <span v-if="false">粘贴到所有选中单元格 ({{ selectedCells.length }}个)</span>
        <span v-else>粘贴到所有选中单元格</span>
      </div>
      <div class="menu-divider"></div>
      <div class="menu-item" @click="handleApplyToAllModels('field')">
        <el-icon><CopyDocument /></el-icon>
        <span>应用到已选机型（仅当前字段）</span>
      </div>
      <div class="menu-item" @click="handleApplyToAllModels('row')">
        <el-icon><CopyDocument /></el-icon>
        <span>应用到已选机型（整行4个字段）</span>
      </div>
      <div class="menu-item" @click="handleApplyValueToAllFields">
        <el-icon><DocumentCopy /></el-icon>
        <span>当前值应用到该行所有字段</span>
      </div>
      <div class="menu-divider"></div>
      <div class="menu-item" @click="handleClearCell">
        <el-icon><Delete /></el-icon>
        <span>清空</span>
      </div>
      <div class="menu-divider"></div>
      <div class="menu-item" @click="handleCopyRowConfig">
        <el-icon><DocumentCopy /></el-icon>
        <span>复制整行配置</span>
      </div>
      <div class="menu-divider"></div>
      <div class="menu-item" @click="handleViewRowDiff">
        <el-icon><View /></el-icon>
        <span>查看该行差异</span>
      </div>
    </div>

    <!-- 应用到所有机型确认对话框 -->
    <el-dialog v-model="applyToAllDialog.visible" title="应用到已选机型" width="500px" :close-on-click-modal="!applyToAllDialog.saving" :close-on-press-escape="!applyToAllDialog.saving" :show-close="!applyToAllDialog.saving">
      <p>将该行来源机型的<strong>{{ applyToAllDialog.fieldName }}</strong>复制到 <strong>{{ applyToAllDialog.modelIds.length }}</strong> 个已选目标机型；最多 {{ applyToAllDialog.targets.length }} 处配置。</p>
      <p v-if="applyToAllDialog.scope === 'field'">复制值：<strong>{{ applyToAllDialog.value || '-' }}</strong></p>
      <p v-else>字段：最终配置、当前配置、选型类别、研发状态。</p>
      <p v-if="applyToAllDialog.result" role="status">保存成功 {{ applyToAllDialog.result.success }} 处；失败 {{ applyToAllDialog.result.failed }} 处；未变化 {{ applyToAllDialog.result.unchanged }} 处。</p>
      <p v-if="applyToAllDialog.result?.stale" class="scope-note">配置加载状态或操作范围已变化，请重新加载并核对已保存结果，再选择目标。</p>
      <template #footer>
        <el-button :disabled="applyToAllDialog.saving" @click="applyToAllDialog.visible = false">关闭</el-button>
        <el-button type="primary" :loading="applyToAllDialog.saving" :disabled="applyToAllDialog.saving || !configReady || loading || !!configLoadError || applyingModelGroup || !!applyToAllDialog.result?.stale" @click="confirmApplyToAll">{{ applyToAllDialog.retryTargets?.length ? '仅重试失败项' : '确认应用' }}</el-button>
      </template>
    </el-dialog>

    <!-- 粘贴整行配置对话框 -->
    <el-dialog v-model="pasteRowDialog.visible" title="粘贴整行配置" width="520px" :close-on-click-modal="!pasteRowDialog.saving" :close-on-press-escape="!pasteRowDialog.saving" :show-close="!pasteRowDialog.saving">
      <p>来源行：{{ pasteRowDialog.sourceRow?.rd_name || pasteRowDialog.sourceRow?.ipn }}；已复制 {{ pasteRowDialog.modelIds.length }} 个机型的 4 个字段。</p>
      <p>选择目标行，确认后仅修改该行对应机型配置：</p>
      <el-select v-model="pasteRowDialog.targetRowId" :disabled="pasteRowDialog.saving || !!pasteRowDialog.retryTargets" placeholder="选择目标行" style="width: 100%; margin-top: 10px;" filterable>
        <el-option v-for="row in tableData" :key="row.id" :label="row.rd_name || row.ipn || 'ID:' + row.id" :value="row.id" />
      </el-select>
      <p v-if="pasteRowDialog.result" role="status">保存成功 {{ pasteRowDialog.result.success }} 处；失败 {{ pasteRowDialog.result.failed }} 处；未变化 {{ pasteRowDialog.result.unchanged }} 处。</p>
      <p v-if="pasteRowDialog.result?.stale" class="scope-note">配置加载状态或操作范围已变化，请重新加载并核对已保存结果，再选择目标。</p>
      <template #footer>
        <el-button :disabled="pasteRowDialog.saving" @click="pasteRowDialog.visible = false">关闭</el-button>
        <el-button type="primary" :loading="pasteRowDialog.saving" :disabled="pasteRowDialog.saving || !configReady || loading || !!configLoadError || applyingModelGroup || !pasteRowDialog.targetRowId || !!pasteRowDialog.result?.stale" @click="confirmPasteRowConfig">{{ pasteRowDialog.retryTargets?.length ? '仅重试失败项' : '确认粘贴' }}</el-button>
      </template>
    </el-dialog>

    <!-- 行差异查看对话框 -->
    <el-dialog v-model="rowDiffDialog.visible" title="该行配置差异对比" width="90%" top="5vh">
      <div v-if="rowDiffDialog.row" class="row-diff-content">
        <el-descriptions :column="1" border size="small" style="margin-bottom: 20px;">
          <el-descriptions-item label="研发名称">{{ rowDiffDialog.row.rd_name }}</el-descriptions-item>
          <el-descriptions-item label="中文名称">{{ rowDiffDialog.row.zh_desc || '-' }}</el-descriptions-item>
          <el-descriptions-item label="英文名称">{{ rowDiffDialog.row.en_desc || '-' }}</el-descriptions-item>
          <el-descriptions-item label="IPN号">{{ rowDiffDialog.row.ipn }}</el-descriptions-item>
          <el-descriptions-item label="V代码">{{ rowDiffDialog.row.v_code }}</el-descriptions-item>
          <el-descriptions-item label="分类">{{ rowDiffDialog.row.category }}</el-descriptions-item>
        </el-descriptions>

        <el-table :data="getRowDiffData(rowDiffDialog.row)" border stripe size="small">
          <el-table-column prop="modelName" label="机型" width="200" fixed />
          <el-table-column prop="final_config" label="最终配置">
            <template #default="{ row }">
              <span :class="{ 'diff-highlight': row.isDiffFinal }">{{ row.final_config || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="current_config" label="当前配置">
            <template #default="{ row }">
              <span :class="{ 'diff-highlight': row.isDiffCurrent }">{{ row.current_config || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="selection_config" label="选型类别">
            <template #default="{ row }">
              <span :class="{ 'diff-highlight': row.isDiffSelection }">{{ row.selection_config || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="rd_status" label="研发状态">
            <template #default="{ row }">
              <span :class="{ 'diff-highlight': row.isDiffRd }">{{ row.rd_status || '-' }}</span>
            </template>
          </el-table-column>
        </el-table>

        <div class="diff-legend" style="margin-top: 16px;">
          <el-tag type="danger" effect="plain">红色文字 = 存在差异的值</el-tag>
        </div>
      </div>
      <template #footer>
        <el-button @click="rowDiffDialog.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 创建版本对话框 -->
    <el-dialog v-model="versionDialogVisible" title="创建版本" width="560px" :close-on-click-modal="!versionSubmitting" :close-on-press-escape="!versionSubmitting" :show-close="!versionSubmitting">
      <p>创建范围：{{ versionCreateScope?.targets.map(target => target.seriesName).join('、') }}</p>
      <p class="scope-note">有未发布草稿的系列需要先提交发布，才能创建版本。</p>
      <el-form :model="versionForm" label-width="100px" :disabled="versionSubmitting || versionHasSuccess">
        <el-form-item label="版本号">
          <el-input v-model="versionForm.version_number" placeholder="留空则自动生成" />
        </el-form-item>
        <el-form-item label="版本名称">
          <el-input v-model="versionForm.version_name" placeholder="可选" />
        </el-form-item>
        <el-form-item label="版本说明">
          <el-input v-model="versionForm.description" type="textarea" :rows="3" placeholder="可选" />
        </el-form-item>
      </el-form>
      <div v-if="versionResults.length" role="status">
        <p v-for="result in versionResults" :key="result.seriesId">
          <el-tag :type="result.success ? 'success' : 'danger'" size="small">{{ result.success ? '成功' : '失败' }}</el-tag>
          {{ result.seriesName }}：{{ result.message }}
        </p>
        <p v-if="versionHasSuccess" class="scope-note">再次确认仅重试失败的系列，已成功的系列不会重复创建。</p>
      </div>
      <template #footer>
        <el-button :disabled="versionSubmitting" @click="versionDialogVisible = false">关闭</el-button>
        <el-button type="primary" :loading="versionSubmitting" @click="confirmCreateVersion">{{ versionHasSuccess ? '仅重试失败系列' : '确定' }}</el-button>
      </template>
    </el-dialog>

    <!-- 提交草稿对话框 -->
    <el-dialog v-model="submitDialogVisible" title="确认发布范围" width="760px" :close-on-click-modal="!submitSubmitting" :close-on-press-escape="!submitSubmitting" :show-close="!submitSubmitting">
      <div v-loading="submitPreviewLoading" class="submit-info">
        <p>{{ submitForm.model_ids ? `仅提交选中机型：${getModelNames(submitForm.model_ids)}` : submitForm.item_ids ? `仅提交选中的 ${submitForm.item_ids.size} 个配置项（所有有变更机型）` : '提交所选系列的全部草稿，包含当前筛选外的变更。' }}</p>
        <el-alert v-if="submitPreviewError" :title="submitPreviewError" type="error" :closable="false" />
        <el-table :data="submitPreviews" size="small" max-height="240">
          <el-table-column prop="series_name" label="系列" min-width="140" />
          <el-table-column prop="total_items" label="配置项数" width="85" />
          <el-table-column prop="total_changes" label="变更记录" width="85" />
          <el-table-column prop="total_models" label="机型数" width="75" />
          <el-table-column prop="hidden_changes" label="当前页不可见" width="110" />
          <el-table-column prop="remaining_changes" label="保留草稿" width="90" />
        </el-table>
        <p class="scope-note">“不可见”包含筛选外行、其他页、未选机型和隐藏字段。配置项数按行去重；变更记录数包含不同机型和字段。</p>
        <p v-for="review in submitPreviews" :key="review.batch_id" class="scope-note">{{ review.series_name }}：{{ review.models.map(model => model.name).join('、') || '无机型变更' }}；字段：{{ review.fields.map(field => fieldLabels[field] || field).join('、') || '无' }}</p>
        <el-collapse v-if="submitPreviews.some(review => review.total_changes)">
          <el-collapse-item title="查看将发布的变更明细" name="changes">
            <el-table :data="submitPreviews.flatMap(review => review.drafts.map(draft => ({ ...draft, series_name: review.series_name })))" max-height="240">
              <el-table-column prop="series_name" label="系列" min-width="110" />
              <el-table-column prop="rd_name" label="配置项" min-width="130" />
              <el-table-column prop="model_name" label="机型" min-width="110" />
              <el-table-column label="字段" width="90"><template #default="{ row }">{{ fieldLabels[row.field_name] || '整项配置' }}</template></el-table-column>
              <el-table-column label="原值" min-width="170"><template #default="{ row }">{{ formatSubmissionValue(row, 'old') }}</template></el-table-column>
              <el-table-column label="草稿值" min-width="170"><template #default="{ row }">{{ formatSubmissionValue(row, 'new') }}</template></el-table-column>
            </el-table>
          </el-collapse-item>
        </el-collapse>
      </div>
      <el-form :model="submitForm" label-width="100px" :disabled="submitSubmitting || submitPreviewLoading">
        <el-form-item label="版本号"><el-input v-model="submitForm.version_number" placeholder="留空则自动生成" /></el-form-item>
        <el-form-item label="版本说明"><el-input v-model="submitForm.description" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <el-table v-if="submitResults.length" :data="submitResults" max-height="180">
        <el-table-column prop="seriesName" label="系列" /><el-table-column prop="message" label="提交结果" />
      </el-table>
      <template #footer>
        <el-button :disabled="submitSubmitting" @click="submitDialogVisible = false">取消</el-button>
        <el-button :disabled="submitSubmitting || submitPreviewLoading" @click="refreshSubmitPreview">刷新范围</el-button>
        <el-button type="primary" :loading="submitSubmitting" :disabled="submitPreviewLoading || !!submitPreviewError || !submitPreviews.some(review => review.total_changes)" @click="confirmSubmitDraft">确认发布</el-button>
      </template>
    </el-dialog>

    <!-- 批量操作对话框 -->
    <el-dialog v-model="batchSubmitDialog.visible" title="确认批量发布范围" width="760px" :close-on-click-modal="!batchSubmitSubmitting" :close-on-press-escape="!batchSubmitSubmitting" :show-close="!batchSubmitSubmitting">
      <el-alert type="warning" :closable="false" title="提交下列系列的全部草稿，包含当前筛选外和未显示的变更。" />
      <el-alert v-if="batchSubmitDialog.error" type="error" :closable="false" :title="batchSubmitDialog.error" />
      <el-form label-width="80px" :disabled="batchSubmitSubmitting || batchSubmitDialog.loading">
        <el-form-item label="提交系列">
          <div v-loading="batchSubmitDialog.loading" style="max-height: 240px; overflow-y: auto; width: 100%;">
            <el-checkbox :indeterminate="batchSubmitDialog.selectedBatchIds.length > 0 && batchSubmitDialog.selectedBatchIds.length < batchSubmitDialog.availableBatches.length" :checked="batchSubmitDialog.availableBatches.length > 0 && batchSubmitDialog.selectedBatchIds.length === batchSubmitDialog.availableBatches.length" @change="toggleSubmitAllBatches">全选</el-checkbox>
            <div v-for="review in batchSubmitDialog.availableBatches" :key="review.batch_id" style="margin: 8px 0;">
              <el-checkbox :checked="batchSubmitDialog.selectedBatchIds.includes(review.batch_id)" @change="checked => toggleSubmitBatch(review.batch_id, checked)">{{ review.series_name }}：{{ review.total_items }} 个配置项 · {{ review.total_changes }} 条变更 · {{ review.total_models }} 个机型</el-checkbox>
              <div class="scope-note">当前页不可见 {{ review.hidden_changes }} 条；{{ review.models.map(model => model.name).join('、') }}；字段 {{ review.fields.map(field => fieldLabels[field] || field).join('、') }}</div>
            </div>
          </div>
        </el-form-item>
        <el-form-item label="版本号">
          <div style="width: 100%">
            <el-input v-model="batchSubmitDialog.versionNumber" placeholder="留空则各系列自动生成" />
            <div v-if="batchVersionCheck.error" class="version-validation-error" role="alert">{{ batchVersionCheck.error }}</div>
            <div v-if="batchVersionCheck.pending" role="status">正在校验版本号…</div>
            <el-button v-if="batchVersionCheck.error" link type="primary" @click="batchVersionCheck.recheck">重新校验</el-button>
          </div>
        </el-form-item>
        <el-form-item label="版本说明"><el-input v-model="batchSubmitDialog.description" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <p class="scope-note">指定版本号会用于全部选中系列；已有同名版本的系列会提交失败。每个系列的结果将单独显示。</p>
      <template #footer>
        <el-button :disabled="batchSubmitSubmitting" @click="batchSubmitDialog.visible = false">取消</el-button>
        <el-button :disabled="batchSubmitSubmitting || batchSubmitDialog.loading" @click="refreshBatchSubmitPreview">刷新范围</el-button>
        <el-button type="primary" :loading="batchSubmitSubmitting" :disabled="batchSubmitDialog.loading || !!batchSubmitDialog.error || !batchSubmitDialog.selectedBatchIds.length || batchVersionCheck.pending || !!batchVersionCheck.error" @click="confirmBatchSubmit">确认发布 ({{ batchSubmitDialog.selectedBatchIds.length }})</el-button>
      </template>
    </el-dialog>

    <!-- 批量提交结果 -->
    <el-dialog v-model="batchSubmitResultDialog.visible" :title="batchSubmitResultDialog.action === 'discard' ? '撤销草稿结果' : '批量提交结果'" width="min(960px, 95vw)"
      :close-on-click-modal="!discardSubmitting" :close-on-press-escape="!discardSubmitting" :show-close="!discardSubmitting">
      <el-alert v-if="batchSubmitResultDialog.error" :title="batchSubmitResultDialog.error" type="error" :closable="false" show-icon style="margin-bottom: 12px" />
      <el-table :data="batchSubmitResultDialog.results" max-height="400">
        <el-table-column prop="seriesName" label="系列" width="150" />
        <el-table-column v-if="batchSubmitResultDialog.action !== 'discard'" prop="versionNumber" label="版本号" width="120" />
        <el-table-column :label="batchSubmitResultDialog.action === 'discard' ? '核验草稿数' : '变更数'" width="100">
          <template #default="{ row }">{{ row.changes ?? '-' }}</template>
        </el-table-column>
        <el-table-column prop="success" label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.skipped ? 'info' : row.success ? 'success' : 'danger'" size="small">
              {{ row.skipped ? '跳过' : row.success ? '成功' : '失败' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="说明" min-width="300"><template #default="{ row }"><div class="submission-result-message">{{ row.message }}</div></template></el-table-column>
      </el-table>
      <template #footer>
        <el-button v-if="batchSubmitResultDialog.action === 'discard' && batchSubmitResultDialog.scope && (batchSubmitResultDialog.error || batchSubmitResultDialog.results.some(row => !row.success))"
          :loading="discardSubmitting" @click="retryDiscardDrafts">重新核验并重试</el-button>
        <el-button v-if="batchSubmitResultDialog.action === 'submit' && batchSubmitResultDialog.scope?.seriesIds.length" type="primary" :disabled="batchSubmitSubmitting" @click="returnToBatchSubmit">返回修改并重试</el-button>
        <el-button type="primary" :disabled="discardSubmitting" @click="batchSubmitResultDialog.visible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
  </el-config-provider>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { applySharedMemberships } from '../utils/modelManagementGroups'
import { buildModelSelectionTree, filterModelSelectionTree, primaryModelOccurrences } from '../utils/modelSelectionTree'
import SubseriesCombinations from '../components/SubseriesCombinations.vue'
import { draftBaseline, draftWorkingValue, updateDraftStats, createRowDraftWriter } from '../utils/configDraftHelpers'
import { ref, reactive, computed, onMounted, onActivated, onUnmounted, nextTick, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Upload, Download, DocumentChecked, EditPen, Setting, CopyDocument, Delete, DocumentCopy, InfoFilled, View, ArrowDown, Filter } from '@element-plus/icons-vue'
import { getModelShortName as _getModelShortName, groupModelsBySeries, findSeriesIdByModelId as _findSeriesIdByModelId, isValueChanged as _isValueChanged, isEmptyValue as _isEmptyValue, normalizeValue } from '../utils/modelHelpers'
import { useVersionPreflight } from '../utils/useVersionPreflight'
import { useDraftFilter } from '../utils/useDraftFilter'
import { buildModelSelectionGroup, resolveGroupSeries, resolveGroupModels, loadModelSelectionGroups, saveModelSelectionGroups } from '../utils/modelSelectionGroups'
import {
  getSeriesList, getModels, getConfigRows, getSubseries,
  getCurrentDraftBatch, createDraftBatch, createDraft, createDraftRow,
  submitDraftBatch, deleteDraftByKey,
  importExcel, exportExcel, exportOriginalExcel, createVersion,
  getEnumValues, previewImportBatch, previewDraftSubmission,
  batchDiscardDrafts, batchSubmitDrafts, checkSubmissionVersion
} from '../api/data'

const router = useRouter()
const manageSharedGroups = () => router.push({ path: '/models', query: { editSubseries: '1' } })
const tableRef = ref(null)
const configPageRef = ref(null)
let configResizeObserver

// 数据
const seriesList = ref([])
const allModelsMap = ref(new Map())  // modelId -> { id, name, seriesId, seriesName }
const tableData = ref([])
const originalData = ref([])  // 存储原始数据，用于比较变化
const loading = ref(false)
const exporting = ref(false)
const configLoadError = ref('')
const configRetrying = ref(false)
const configReady = ref(false)
const selectedRows = ref([])

// 按系列分组的型号列表（用于 optgroup 下拉）
const modelGroups = computed(() => {
  const seriesMap = new Map()
  for (const [id, m] of allModelsMap.value) {
    const key = m.seriesId
    if (!seriesMap.has(key)) {
      seriesMap.set(key, { seriesId: key, seriesName: m.seriesName, models: [] })
    }
    seriesMap.get(key).models.push({ ...m, name: m.displayName || m.name })
  }
  return Array.from(seriesMap.values())
})

// 机型搜索文本（下拉内搜索框）
const modelFilterText = ref('')

const modelSubseriesProblems = ref([])
const modelSubseriesDefinition = ref(null)
const modelSelectionGroups = computed(() => modelGroups.value.flatMap(series => {
  const names = [...new Set(series.models.flatMap(model => model.sub_series || []))]
  if (!names.length) return [{ ...series, key: `${series.seriesId}:all`, label: series.seriesName }]
  const groups = names.map(name => ({ key: JSON.stringify([series.seriesId, name]), label: `${series.seriesName} / ${name}`, subseries: true, subseriesName: name, models: series.models.filter(model => model.sub_series?.includes(name)) }))
  const other = series.models.filter(model => !model.sub_series?.length)
  if (other.length) groups.push({ key: `${series.seriesId}:other`, label: `${series.seriesName} / 其他机型`, otherModels: true, models: other })
  return groups
}))
const modelSelectionTree = computed(() => {
  const definition = modelSubseriesDefinition.value
  return buildModelSelectionTree(modelSelectionGroups.value, definition?.combinations, definition)
})
const filteredModelTree = computed(() => filterModelSelectionTree(modelSelectionTree.value, modelFilterText.value))
const isModelSearchActive = computed(() => Boolean(modelFilterText.value.trim()))
const expandedModelGroupKeys = ref(new Set())
const collapsedDefaultGroupKeys = ref(new Set())
const collapsedSearchModelGroupKeys = ref(new Set())

watch(() => modelFilterText.value.trim().toLowerCase(), () => {
  collapsedSearchModelGroupKeys.value = new Set()
}, { flush: 'sync' })

const expandedByDefault = group => group.combination || group.otherModels
const isModelGroupExpanded = group => {
  if (isModelSearchActive.value) return !collapsedSearchModelGroupKeys.value.has(group.key)
  return expandedByDefault(group)
    ? !collapsedDefaultGroupKeys.value.has(group.key)
    : expandedModelGroupKeys.value.has(group.key)
}
const toggleModelGroup = group => {
  const state = isModelSearchActive.value
    ? collapsedSearchModelGroupKeys
    : expandedByDefault(group) ? collapsedDefaultGroupKeys : expandedModelGroupKeys
  const keys = new Set(state.value)
  if (keys.has(group.key)) keys.delete(group.key)
  else keys.add(group.key)
  state.value = keys
}
const expandModelGroupsForKeyboard = event => {
  if (event.target.tagName !== 'INPUT' || !['ArrowDown', 'ArrowUp', 'Enter', 'Home', 'End', 'PageUp', 'PageDown'].includes(event.key)) return
  if (isModelSearchActive.value) {
    collapsedSearchModelGroupKeys.value = new Set()
    return
  }
  collapsedDefaultGroupKeys.value = new Set()
  expandedModelGroupKeys.value = new Set(modelSelectionTree.value.flatMap(section => [section.key, ...section.groups.map(group => group.key)]))
}
// Resolve the full visible-series scope, not just search matches.
const modelTreeSelectionModels = node => {
  const full = node.combination
    ? modelSelectionTree.value.find(section => section.key === node.key)
    : modelSelectionTree.value.flatMap(section => section.groups).find(group => group.key === node.key)
  const models = full?.combination ? full.groups.flatMap(group => group.models) : (full || node).models || []
  return [...new Map(models.map(model => [model.id, model])).values()]
}
const selectedTreeModelIds = computed(() => new Set(tempSelectedModels.value))
const modelTreeSelectionState = node => {
  const models = modelTreeSelectionModels(node)
  const ids = models.filter(model => !model.unavailable).map(model => model.id)
  const count = ids.filter(id => selectedTreeModelIds.value.has(id)).length
  return { ids, count, total: models.length, complete: count > 0 && count === ids.length }
}
const modelTreeSelectionLabel = node => {
  const { count, total } = modelTreeSelectionState(node)
  return !count ? '' : count === total ? '✓ 已全选' : `已选 ${count}/${total}`
}
const modelTreeSelectionAction = node => modelTreeSelectionState(node).complete ? '取消选中' : '选中'
const toggleModelTreeSelection = node => {
  if (applyingModelGroup.value || reviewInteractionLocked.value) return
  const { ids, complete } = modelTreeSelectionState(node)
  if (!ids.length) return

  const selected = new Set(selectedTreeModelIds.value)
  for (const id of ids) {
    if (complete) selected.delete(id)
    else selected.add(id)
  }
  tempSelectedModels.value = [...selected]
}

const primaryModelGroups = computed(() => primaryModelOccurrences(filteredModelTree.value, isModelGroupExpanded))
const filteredModelGroups = computed(() => filteredModelTree.value.flatMap(section => section.groups))
const matchingSelectableModelIds = computed(() => [...new Set(
  filteredModelGroups.value.flatMap(group => group.models.filter(model => !model.unavailable).map(model => model.id))
)])
const toggleTreeModel = id => {
  if (applyingModelGroup.value || reviewInteractionLocked.value) return
  tempSelectedModels.value = tempSelectedModels.value.includes(id)
    ? tempSelectedModels.value.filter(value => value !== id)
    : [...tempSelectedModels.value, id]
}

// Refresh shared combinations when opening; late responses cannot replace a newer request.
let modelTreeRequest = 0
const loadModelCombinations = async () => {
  const request = ++modelTreeRequest
  try {
    const data = await getSubseries()
    if (request === modelTreeRequest) {
      modelSubseriesDefinition.value = data
      // Group application uses map identity for rollback; refresh on the next open if it is busy.
      if (!applyingModelGroup.value) allModelsMap.value = applySharedMemberships(allModelsMap.value, data.groups)
    }
  } catch {
    if (request === modelTreeRequest) {
      modelSubseriesDefinition.value = null
      ElMessage.warning('子系列组合加载失败，暂按子系列显示，请重新打开重试')
    }
  }
}


// 根据 modelId 查找对应的 seriesId（使用共享方法）
const findSeriesIdByModelId = (modelId) => _findSeriesIdByModelId(allModelsMap.value, modelId)

// 草稿变更记录（用于UI高亮和撤销）
// key: `${rowId}_${modelId}_${field}`
// value: { oldValue, newValue, draftId }
const draftChanges = ref(new Map())
const { draftFilterMode, draftFilters, getDraftTagType, toggleDraftFilter: _toggleDraftFilter, clearDraftFilter: _clearDraftFilter, filterByDraftMode } = useDraftFilter()
const showDiffOnly = ref(false)  // 是否只显示有差异的配置
const referenceModel = ref(null)  // 参考机型 ID
const showRdIncomplete = ref(false)  // 是否高亮并筛选未完成的研发状态

// 机型列拖拽排序
const MODEL_ORDER_KEY = 'config_model_order'
const modelDragSource = ref(null)  // { modelId, sourceIndex }
const isModelDragging = ref(false)
const modelDragOverIndex = ref(-1)
const modelDragPosition = ref('')  // 'before' | 'after'

// 同类型字段列宽联动 + localStorage 持久化
const FW_KEY = "config_field_widths"
const fieldColWidths = reactive(
  (() => { try { const s = localStorage.getItem(FW_KEY); return s ? JSON.parse(s) : { final_config: 100, current_config: 100, selection_config: 100, rd_status: 100 } } catch { return { final_config: 100, current_config: 100, selection_config: 100, rd_status: 100 } } })()
)
const onConfigDragEnd = (newWidth, oldWidth, column) => {
  const m = { "最终配置": "final_config", "当前配置": "current_config", "选型类别": "selection_config", "研发状态": "rd_status" }
  const k = m[column?.label] || column?.columnKey || ""
  if (k in fieldColWidths && newWidth > 0) { fieldColWidths[k] = newWidth; localStorage.setItem(FW_KEY, JSON.stringify(fieldColWidths)) }
}

// 机型列拖拽事件处理器
const onModelDragStart = (e, modelId, sourceIndex) => {
  e.stopPropagation()
  modelDragSource.value = { modelId, sourceIndex }
  isModelDragging.value = true
  const th = e.target.closest('th')
  if (th) {
    th.classList.add('is-dragging-source')
    // 给所有其他机型 th 添加半透明效果
    const headerWrapper = th.closest('.el-table__header-wrapper')
    if (headerWrapper) {
      headerWrapper.querySelectorAll('th[data-model-id]').forEach(other => {
        if (other !== th) other.classList.add('is-drag-dimmed')
      })
    }
  }
}

const onModelDragOver = (e) => {
  e.preventDefault()
  e.stopPropagation()
  const th = e.target.closest('th[data-model-id]')
  if (!th || !modelDragSource.value) return
  const targetIndex = parseInt(th.dataset.modelIndex)
  // 清除所有 th 上的指示线
  th.closest('.el-table__header-wrapper')?.querySelectorAll('th[data-model-id]').forEach(other => {
    other.classList.remove('is-drag-over-before', 'is-drag-over-after')
  })
  if (targetIndex === modelDragSource.value.sourceIndex) {
    modelDragOverIndex.value = -1
    return
  }
  // 根据鼠标在 cell 水平方向的位置判定 before / after
  const rect = th.getBoundingClientRect()
  const midX = rect.left + rect.width / 2
  const pos = e.clientX < midX ? 'before' : 'after'
  modelDragOverIndex.value = targetIndex
  modelDragPosition.value = pos
  th.classList.remove('is-drag-over-before', 'is-drag-over-after')
  th.classList.add(pos === 'before' ? 'is-drag-over-before' : 'is-drag-over-after')
}

const onModelDrop = (e) => {
  e.preventDefault()
  e.stopPropagation()
  if (!modelDragSource.value) return
  const sourceIdx = modelDragSource.value.sourceIndex
  let targetIdx = modelDragOverIndex.value
  if (targetIdx < 0) { cleanupModelDrag(); return }
  if (sourceIdx === targetIdx) { cleanupModelDrag(); return }
  // 如果拖到目标之后且 source 在 target 之前，实际插入位置要减1（因为源元素移除后索引前移）
  const models = [...selectedModels.value]
  const [removed] = models.splice(sourceIdx, 1)
  const adjustedTarget = modelDragPosition.value === 'after'
    ? (sourceIdx < targetIdx ? targetIdx : targetIdx + 1)
    : (sourceIdx < targetIdx ? targetIdx - 1 : targetIdx)
  models.splice(adjustedTarget, 0, removed)
  selectedModels.value = models
  saveModelOrder()
  cleanupModelDrag()
}

const onModelDragEnd = () => {
  cleanupModelDrag()
}

const cleanupModelDrag = () => {
  modelDragSource.value = null
  isModelDragging.value = false
  modelDragOverIndex.value = -1
  modelDragPosition.value = ''
  document.querySelectorAll('.is-dragging-source, .is-drag-dimmed, .is-drag-over-before, .is-drag-over-after').forEach(el => {
    el.classList.remove('is-dragging-source', 'is-drag-dimmed', 'is-drag-over-before', 'is-drag-over-after')
  })
}
let _configMouseUpTs = 0
const onConfigMouseUp = () => {
  const now = Date.now()
  if (now - _configMouseUpTs < 500) return  // 500ms 节流
  _configMouseUpTs = now
  nextTick(() => {
    const el = tableRef.value?.$el
    const row = el?.querySelector(".el-table__header-wrapper tr:last-child")
    if (!row) return
    const m = { "最终配置": "final_config", "当前配置": "current_config", "选型类别": "selection_config", "研发状态": "rd_status" }
    const max = {}
    row.querySelectorAll("th").forEach(th => {
      const k = m[th.querySelector(".cell")?.textContent?.trim() || ""]
      if (k && th.offsetWidth > 0) max[k] = Math.max(max[k] || 0, th.offsetWidth)
    })
    let ch = false
    for (const [k, w] of Object.entries(max)) { if (fieldColWidths[k] !== w && w > 0) { fieldColWidths[k] = w; ch = true } }
    if (ch) localStorage.setItem(FW_KEY, JSON.stringify(fieldColWidths))
    syncHeaderTitles()
  })
}

// 同步表头和数据单元格的 title 属性
const syncHeaderTitles = () => {
  const el = tableRef.value?.$el
  if (!el) return
  // header cells
  el.querySelectorAll('.el-table__header-wrapper .cell').forEach(cell => {
    const text = cell.textContent?.trim() || ''
    cell.setAttribute('title', text)
  })
  // data cells（固定行高后内容溢出）
  el.querySelectorAll('.el-table__body-wrapper .cell .cell-value').forEach(cell => {
    const text = cell.textContent?.trim() || ''
    cell.setAttribute('title', text)
  })
}

// 同步表头机型列的 data-model-id 并注入拖拽手柄
const syncModelColumnHeaders = () => {
  const el = tableRef.value?.$el
  if (!el || selectedModels.value.length < 2) return
  // 重置重试计数（每次显式调用都重试）
  _modelSyncRetries = 0
  if (_modelSyncTimer) { clearTimeout(_modelSyncTimer); _modelSyncTimer = null }
  // Element Plus 的 fixed 列表头在 .el-table__fixed-header-wrapper 中
  // 但机型列不在 fixed 中，所以主区 .el-table__header-wrapper 就够了
  // 用 setTimeout 0 确保 Vue DOM 已更新完毕
  requestAnimationFrame(() => _doSyncModelColumnHeaders(el))
}

let _modelSyncRetries = 0
const _modelSyncMaxRetries = 5
let _modelSyncTimer = null
const _doSyncModelColumnHeaders = (el) => {
  if (_modelSyncRetries >= _modelSyncMaxRetries) { _modelSyncRetries = 0; return }
  _modelSyncRetries++
  // 收集所有 header-wrapper 中所有行所有 th 的 label → th 映射
  const headersWrappers = el.querySelectorAll('.el-table__header-wrapper, .el-table__fixed-header-wrapper, .el-table__fixed-right-header-wrapper')
  if (!headersWrappers.length) { _scheduleRetry(el); return }
  // 收集所有候选 th（在第二个 tr 中，label 匹配任一机型短名）
  const shortNameMap = {}
  selectedModels.value.forEach((mid, idx) => {
    shortNameMap[getModelShortName(mid)] = { modelId: mid, index: idx }
  })
  if (Object.keys(shortNameMap).length < 2) { _scheduleRetry(el); return }

  // 逐个 wrapper 查找匹配的 th
  let injectedCount = 0
  headersWrappers.forEach(wrapper => {
    const tables = wrapper.querySelectorAll('table')
    if (!tables.length) return
    // 多级表头：row[0]=系列组，row[1]=机型名，row[2]=配置字段
    tables.forEach(table => {
      const rows = table.querySelectorAll('thead tr, tr')
      if (rows.length < 2) return
      // 尝试 rows[1] 作为机型行
      const modelRow = rows[1]
      const ths = modelRow.querySelectorAll('th')
      ths.forEach(th => {
        const label = th.querySelector('.cell')?.textContent?.trim() || th.textContent?.trim() || ''
        const match = shortNameMap[label]
        if (!match) return
        _injectDragHandle(th, match.modelId, match.index, label)
        injectedCount++
      })
    })
  })

  if (injectedCount >= selectedModels.value.length) {
    // 成功
    _modelSyncRetries = 0
    if (_modelSyncTimer) { clearTimeout(_modelSyncTimer); _modelSyncTimer = null }
  } else if (injectedCount === 0) {
    // 完全没有匹配到，需要重试
    _scheduleRetry(el)
  }
}

const _injectDragHandle = (th, modelId, index, label) => {
  th.setAttribute('data-model-id', modelId)
  th.setAttribute('data-model-index', index)
  const cell = th.querySelector('.cell')
  if (!cell) return
  if (cell.querySelector('.model-drag-handle')) return  // 已注入
  const handle = document.createElement('span')
  handle.className = 'model-drag-handle'
  handle.textContent = '⠿'
  handle.draggable = true
  handle.setAttribute('aria-label', `拖拽调整 ${label} 顺序`)
  cell.insertBefore(handle, cell.firstChild)
}

const _scheduleRetry = (el) => {
  if (_modelSyncTimer) return
  _modelSyncTimer = setTimeout(() => {
    _modelSyncTimer = null
    _doSyncModelColumnHeaders(el)
  }, 300)
}

// 绑定机型列拖拽事件（事件委托）
const attachModelDragEvents = () => {
  const el = tableRef.value?.$el
  if (!el) return
  const headerWrapper = el.querySelector('.el-table__header-wrapper')
  if (!headerWrapper) return
  // 移除旧监听避免重复绑定（用标记避免多次绑定）
  if (headerWrapper._modelDragAttached) return
  headerWrapper._modelDragAttached = true

  headerWrapper.addEventListener('dragstart', (e) => {
    const handle = e.target.closest('.model-drag-handle')
    if (!handle) return  // 非拖拽手柄触发则忽略
    const th = handle.closest('th[data-model-id]')
    if (!th) return
    const modelId = parseInt(th.dataset.modelId)
    const sourceIndex = parseInt(th.dataset.modelIndex)
    onModelDragStart(e, modelId, sourceIndex)
  })

  headerWrapper.addEventListener('dragover', onModelDragOver)
  headerWrapper.addEventListener('drop', onModelDrop)
  headerWrapper.addEventListener('dragend', onModelDragEnd)
}

// localStorage 持久化机型列顺序
const saveModelOrder = () => {
  try {
    localStorage.setItem(MODEL_ORDER_KEY, JSON.stringify(selectedModels.value))
  } catch (e) {
    console.error('保存机型列顺序失败:', e)
  }
}

// 应用保存的机型列顺序
const applySavedOrder = (models) => {
  try {
    const saved = localStorage.getItem(MODEL_ORDER_KEY)
    if (!saved) return
    const savedOrder = JSON.parse(saved)
    if (!Array.isArray(savedOrder) || savedOrder.length === 0) return
    // 按保存顺序重排，仅保留当前仍选中的，新追加的放在末尾
    const savedSet = new Set(savedOrder)
    const ordered = savedOrder.filter(id => savedSet.has(id) && models.includes(id))
    const remaining = models.filter(id => !savedSet.has(id) || !ordered.includes(id))
    // 用 set 去重但保持顺序
    const result = []
    const seen = new Set()
    for (const id of [...ordered, ...remaining]) {
      if (!seen.has(id) && models.includes(id)) {
        seen.add(id)
        result.push(id)
      }
    }
    // 只有当顺序实际改变且长度一致时才应用
    if (result.length === models.length) {
      selectedModels.value = result
    }
  } catch (e) {
    console.error('恢复机型列顺序失败:', e)
  }
}


// 枚举值
const enumValues = reactive({
  selectionTypes: [],
  rdStatuses: [],
  configValues: []
})

// 筛选条件
const selectedSeries = ref([])
const selectedModels = ref([])

// 配置字段列值筛选（按 `field|modelId` 键控，空数组 = 不过滤当前列的该字段）
const fieldFilters = reactive({})
const pendingFieldFilters = reactive({})
const getFilterKey = (field, modelId) => `${field}|${modelId}`
const isCurrentFieldFilter = (field, modelId) => selectedModels.value.includes(modelId) && visibleConfigFields.value.includes(field)
const cleanupFieldFilters = () => {
  const validKeys = new Set(selectedModels.value.flatMap(modelId => visibleConfigFields.value.map(field => getFilterKey(field, modelId))))
  let changed = false
  for (const key of Object.keys(fieldFilters)) {
    if (!validKeys.has(key)) {
      if (fieldFilters[key]?.length) changed = true
      delete fieldFilters[key]
    }
  }
  for (const key of Object.keys(pendingFieldFilters)) if (!validKeys.has(key)) delete pendingFieldFilters[key]
  for (const key of validKeys) if (!(key in fieldFilters)) fieldFilters[key] = []
  if (changed) currentPage.value = 1
}
// 暂存仅属于当前可见列；迟到的关闭回调不能恢复失效列的条件。
const openFieldFilterPopover = (field, modelId) => {
  const key = getFilterKey(field, modelId)
  if (!isCurrentFieldFilter(field, modelId)) { delete pendingFieldFilters[key]; return }
  pendingFieldFilters[key] = [...(fieldFilters[key] || [])]
}
const applyFieldFilterPopover = (field, modelId) => {
  const key = getFilterKey(field, modelId)
  if (!isCurrentFieldFilter(field, modelId) || !(key in pendingFieldFilters)) { delete pendingFieldFilters[key]; return }
  const values = [...new Set(pendingFieldFilters[key] || [])]
  delete pendingFieldFilters[key]
  const current = fieldFilters[key] || []
  if (current.length !== values.length || current.some(value => !values.includes(value))) {
    fieldFilters[key] = values
    currentPage.value = 1
  }
}

const tempSelectedModels = ref([])  // 机型下拉临时选择，收起时才同步到 selectedModels
const savedModelGroups = ref([])
const modelGroupsPopover = ref(null)
const applyingModelGroup = ref(false)
const pickerLoadingText = ref('')
const applyingPicker = computed(() => Boolean(pickerLoadingText.value))
const configLoading = computed(() => (
  applyingPicker.value ||
  loading.value ||
  applyingModelGroup.value ||
  (selectedSeries.value.length > 0 && !configReady.value && !configLoadError.value)
))
try { savedModelGroups.value = loadModelSelectionGroups() } catch (error) { console.error('读取机型分组失败', error); ElMessage.warning('无法读取已保存的机型分组，请检查浏览器存储设置') }

const persistModelGroups = (groups) => {
  try {
    saveModelSelectionGroups(groups)
    savedModelGroups.value = groups
    return true
  } catch (error) {
    console.error('保存机型分组失败', error)
    ElMessage.error('分组未保存，请检查浏览器存储空间和权限')
    return false
  }
}
const askModelGroupName = (group) => ElMessageBox.prompt('请输入分组名称', group ? '重命名机型分组' : '保存机型分组', {
  inputValue: group?.name || '',
  inputPlaceholder: '例如：9E 科研版、常用对比机型',
  confirmButtonText: '保存', cancelButtonText: '取消',
  inputValidator: value => {
    const name = (value || '').trim()
    if (!name || name.length > 60) return '请输入 1–60 个字符的名称'
    if (savedModelGroups.value.some(item => item.id !== group?.id && item.name === name)) return '该名称已存在，请换一个名称'
    return true
  }
})
const saveCurrentModelGroup = async () => {
  modelGroupsPopover.value?.hide()
  const ids = [...selectedModels.value]
  const models = new Map(allModelsMap.value)
  try {
    const { value } = await askModelGroupName()
    const group = buildModelSelectionGroup(value, ids, models)
    if (persistModelGroups([...savedModelGroups.value, group])) ElMessage.success('机型分组已保存')
  } catch (error) { if (error !== 'cancel' && error !== 'close') ElMessage.error(error.message || '保存机型分组失败') }
}
const renameModelGroup = async (group) => {
  modelGroupsPopover.value?.hide()
  try {
    const { value } = await askModelGroupName(group)
    if (persistModelGroups(savedModelGroups.value.map(item => item.id === group.id ? { ...item, name: value.trim() } : item))) ElMessage.success('分组已重命名')
  } catch (error) { if (error !== 'cancel' && error !== 'close') ElMessage.error(error.message || '重命名失败') }
}
const updateModelGroup = (group) => {
  try {
    const updated = buildModelSelectionGroup(group.name, selectedModels.value, allModelsMap.value, group.id)
    if (persistModelGroups(savedModelGroups.value.map(item => item.id === group.id ? updated : item))) ElMessage.success('已用当前选中机型更新分组')
  } catch (error) { ElMessage.error(error.message) }
}
const deleteModelGroup = async (group) => {
  modelGroupsPopover.value?.hide()
  try {
    await ElMessageBox.confirm(`删除分组“${group.name}”？`, '删除机型分组', { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' })
    if (persistModelGroups(savedModelGroups.value.filter(item => item.id !== group.id))) ElMessage.success('分组已删除')
  } catch (error) { if (error !== 'cancel' && error !== 'close') ElMessage.error('删除分组失败') }
}
const applyModelGroup = async (group) => {
  if (applyingModelGroup.value) return
  const { ids } = resolveGroupSeries(group, seriesList.value)
  if (!ids.length) { ElMessage.warning('该分组的产品系列已不存在'); return }
  const previousSeries = [...selectedSeries.value]
  const previousModels = allModelsMap.value
  const previousReady = configReady.value
  applyingModelGroup.value = true
  modelGroupsPopover.value?.hide()
  selectedSeries.value = ids
  currentPage.value = 1
  modelFilterText.value = ''
  try {
    const success = await loadModels({ modelGroup: group })
    if (success) { saveSeriesSelection(); saveModelOrder() }
    else if (allModelsMap.value === previousModels && ids.length === selectedSeries.value.length && ids.every((id, i) => id === selectedSeries.value[i])) {
      selectedSeries.value = previousSeries
      configReady.value = previousReady
    }
  } finally { applyingModelGroup.value = false }
}

const categoryOptions = ['Optional Features', 'Optional peripherals', '*Optional peripherals(Preassemble in Factory)', 'Probes', 'Biopsy guide']
const selectedCategories = ref([...categoryOptions])
const searchText = ref('')

const tempSearchText = ref('')

// 分页
const currentPage = ref(1)
const pageSize = ref(100)

// 列筛选
const VISIBLE_COLUMNS_KEY = 'config_visible_columns'
const FIXED_COLUMNS_KEY = 'config_fixed_columns'
const SERIES_SELECTION_KEY = 'config_series_selection'

const defaultVisibleColumns = {
  rd_name: true,
  v_code: false,
  ipn: true,
  zh_desc: true,
  en_desc: false,
  final_config: true,
  current_config: false,
  selection_config: false,
  rd_status: false
}

const defaultFixedColumns = {
  rd_name: true,
  v_code: false,
  ipn: false,
  zh_desc: false,
  en_desc: false
}

// 从 localStorage 加载设置
const loadColumnSettings = () => {
  try {
    const savedVisible = localStorage.getItem(VISIBLE_COLUMNS_KEY)
    const savedFixed = localStorage.getItem(FIXED_COLUMNS_KEY)

    if (savedVisible) {
      const parsed = JSON.parse(savedVisible)
      Object.assign(visibleColumns, { ...defaultVisibleColumns, ...parsed })
    } else {
      Object.assign(visibleColumns, defaultVisibleColumns)
    }

    if (savedFixed) {
      const parsed = JSON.parse(savedFixed)
      Object.assign(fixedColumns, { ...defaultFixedColumns, ...parsed })
    } else {
      Object.assign(fixedColumns, defaultFixedColumns)
    }
  } catch (e) {
    console.error('加载列设置失败:', e)
    Object.assign(visibleColumns, defaultVisibleColumns)
    Object.assign(fixedColumns, defaultFixedColumns)
  }
}

// 保存系列选择到 localStorage
const saveSeriesSelection = () => {
  try {
    localStorage.setItem(SERIES_SELECTION_KEY, JSON.stringify({
      selected_ids: selectedSeries.value
    }))
  } catch (e) {
    console.error('保存系列选择失败:', e)
  }
}

// 保存设置到 localStorage
const saveColumnSettings = () => {
  try {
    localStorage.setItem(VISIBLE_COLUMNS_KEY, JSON.stringify(visibleColumns))
    localStorage.setItem(FIXED_COLUMNS_KEY, JSON.stringify(fixedColumns))
  } catch (e) {
    console.error('保存列设置失败:', e)
  }
}

const visibleColumns = reactive({ ...defaultVisibleColumns })

// 固定列设置（哪些列固定在左侧）
const fixedColumns = reactive({ ...defaultFixedColumns })

// 临时列筛选（用于弹窗编辑，避免频繁更新表格）
const tempVisibleColumns = reactive({})
const tempFixedColumns = reactive({})
const popoverRef = ref(null)

// 表格高度
const tableMaxHeight = ref(600)

// 单元格编辑状态（点击时才显示下拉框）
const editingCell = ref(null)
const editSelectRef = ref(null)  // 编辑时的select组件引用

// 草稿
const draftBatchMap = ref(new Map())  // seriesId -> batchId
const draftStats = reactive({
  total: 0,
  create: 0,
  update: 0,
  delete: 0
})
const newItemModelMap = ref(new Map())  // 新增: item_id → Set<model_id>
const deletedItemModelMap = ref(new Map())  // 删除: item_id → Set<model_id>
const newItemIds = ref(new Set())  // 由 newItemModelMap 的 keys 推导
const deletedItemIds = ref(new Set())  // 由 deletedItemModelMap 的 keys 推导
const draftItemInfo = ref(new Map())  // item_id -> { rdName, ipn } 草稿项名称信息
const draftDeleteValues = ref(new Map())  // 'itemId_modelId' -> { final_config, current_config, selection_config, rd_status } 删除项的旧值
const selectedDraftItemIds = ref(new Set())  // 选中的草稿项ID
const selectedDraftModelIds = ref(new Set())  // 选中的机型ID（按机型过滤提交）
const draftModelIdSet = ref(new Set())  // 后端返回的实际有变更的机型ID，用于避免从key解析
const draftExpanded = ref(false)  // 草稿项列表是否展开
const showModelBar = ref(false)  // 按机型提��栏是否展开
// 按导入批次记录的机型 ID 筛选，保留原有机型新增的配置项。
const importedDraftModelIds = ref(new Set())
const excludeImportedModels = ref(false)
const selectedImportedCount = computed(() =>
  selectedModels.value.filter(id => importedDraftModelIds.value.has(id)).length
)
const draftScopeModelIds = computed(() => new Set(selectedModels.value.filter(id =>
  !excludeImportedModels.value || !importedDraftModelIds.value.has(id)
)))
const draftItemSummary = computed(() => {
  const selectedSet = draftScopeModelIds.value
  // 没选机型时统计均为0
  if (selectedSet.size === 0) {
    return { total: 0, create: 0, update: 0, delete: 0 }
  }
  const createItems = new Set()
  const updateItems = new Set()
  const deleteItems = new Set()

  // 基于 baseFilteredData 统计可见项（排除草稿筛选，统计数字不随草稿标签变化）
  let visibleItemIds = new Set(baseFilteredData.value.map(r => r.id))

  // 新增项：仅当至少有一个变更机型在选中列表中，且在可见范围内
  for (const [itemId, modelSet] of newItemModelMap.value.entries()) {
    if (!visibleItemIds.has(itemId)) continue
    for (const mid of modelSet) {
      if (selectedSet.has(mid)) {
        createItems.add(itemId)
        break
      }
    }
  }

  // 单元格级新增（从未定义/空改为有值）：draftChanges 中 changeType 为 create
  for (const [key, change] of draftChanges.value.entries()) {
    if (change.changeType === 'create') {
      const parts = key.split('_')
      const rowId = parseInt(parts[0])
      if (!visibleItemIds.has(rowId)) continue
      const modelId = parseInt(parts[1])
      const field = parts.slice(2).join('_')
      if (selectedSet.has(modelId) && visibleConfigFields.value.includes(field)) {
        createItems.add(rowId)
      }
    }
  }

  // 修改项：仅当变更所在的机型在选中列表中，且在可见范围内，且匹配列筛选
  for (const [key, change] of draftChanges.value.entries()) {
    if (change.changeType === 'update') {
      const parts = key.split('_')
      const rowId = parseInt(parts[0])
      if (!visibleItemIds.has(rowId)) continue
      const modelId = parseInt(parts[1])
      const field = parts.slice(2).join('_')
      if (selectedSet.has(modelId)) {
        // 仅统计当前列筛选可见的字段变更
        if (!visibleConfigFields.value.includes(field)) continue
        updateItems.add(rowId)
      }
    }
  }

  // 删除项：仅当至少有一个变更机型在选中列表中，且在可见范围内
  for (const [itemId, modelSet] of deletedItemModelMap.value.entries()) {
    if (!visibleItemIds.has(itemId)) continue
    for (const mid of modelSet) {
      if (selectedSet.has(mid)) {
        deleteItems.add(itemId)
        break
      }
    }
  }

  return {
    total: new Set([...createItems, ...updateItems, ...deleteItems]).size,
    create: createItems.size,
    update: updateItems.size,
    delete: deleteItems.size
  }
})

// 各字段修改的草稿数（仅可见项中，按字段统计）
// 当前可见的配置列字段名列表
const visibleConfigFields = computed(() => {
  const fields = []
  if (visibleColumns.final_config) fields.push('final_config')
  if (visibleColumns.current_config) fields.push('current_config')
  if (visibleColumns.selection_config) fields.push('selection_config')
  if (visibleColumns.rd_status) fields.push('rd_status')
  return fields
})

// 草稿项列表（去重，每项一行，含名称信息）
const draftItems = computed(() => {
  const selectedSet = draftScopeModelIds.value
  if (selectedSet.size === 0) return []
  // 基于 baseFilteredData 统计可见项（排除草稿筛选，统计数字不随草稿标签变化）
  const visibleItemIds = new Set(baseFilteredData.value.map(r => r.id))
  const itemsMap = new Map()
  // 新增项 — 在可见范围内且至少有一个变更机型在选中列表中
  for (const [itemId, modelSet] of newItemModelMap.value.entries()) {
    if (!visibleItemIds.has(itemId)) continue
    let hasMatch = false
    for (const mid of modelSet) {
      if (selectedSet.has(mid)) { hasMatch = true; break }
    }
    if (!hasMatch) continue
    const info = draftItemInfo.value.get(itemId) || {}
    const row = tableData.value.find(r => r.id === itemId)
    itemsMap.set(`create_${itemId}`, {
      itemId,
      rdName: info.rdName || row?.rd_name || `ID: ${itemId}`,
      ipn: info.ipn || row?.ipn || '',
      changeType: 'create'
    })
  }
  // 单元格级新增（从未定义/空改为有值）— 来自 draftChanges
  const seenCreateIds = new Set()
  for (const [key, change] of draftChanges.value.entries()) {
    if (change.changeType === 'create') {
      const parts = key.split('_')
      const rowId = parseInt(parts[0])
      if (!visibleItemIds.has(rowId)) continue
      const modelId = parseInt(parts[1])
      const field = parts.slice(2).join('_')
      if (selectedSet.size > 0 && !selectedSet.has(modelId)) continue
      if (!visibleConfigFields.value.includes(field)) continue
      if (!seenCreateIds.has(rowId)) {
        seenCreateIds.add(rowId)
        const info = draftItemInfo.value.get(rowId) || {}
        const row = tableData.value.find(r => r.id === rowId)
        if (!itemsMap.has(`create_${rowId}`)) {
          itemsMap.set(`create_${rowId}`, {
            itemId: rowId,
            rdName: info.rdName || row?.rd_name || `ID: ${rowId}`,
            ipn: info.ipn || row?.ipn || '',
            changeType: 'create'
          })
        }
      }
    }
  }
  // 修改项（按 item_id 去重）— 仅当（有筛选时）在可见范围内、变更机型在选中列表中、且匹配列筛选
  const seenUpdateIds = new Set()
  for (const [key, change] of draftChanges.value.entries()) {
    if (change.changeType === 'update') {
      const parts = key.split('_')
      const rowId = parseInt(parts[0])
      if (!visibleItemIds.has(rowId)) continue
      const modelId = parseInt(parts[1])
      const field = parts.slice(2).join('_')
      if (selectedSet.size > 0 && !selectedSet.has(modelId)) continue
      // 仅当该字段的列可见时才计入
      if (!visibleConfigFields.value.includes(field)) continue
      if (!seenUpdateIds.has(rowId)) {
        seenUpdateIds.add(rowId)
        const info = draftItemInfo.value.get(rowId) || {}
        const row = tableData.value.find(r => r.id === rowId)
        itemsMap.set(`update_${rowId}`, {
          itemId: rowId,
          rdName: info.rdName || row?.rd_name || `ID: ${rowId}`,
          ipn: info.ipn || row?.ipn || '',
          changeType: 'update'
        })
      }
    }
  }
  // 删除项 — 在可见范围内且至少有一个变更机型在选中列表中
  for (const [itemId, modelSet] of deletedItemModelMap.value.entries()) {
    if (!visibleItemIds.has(itemId)) continue
    let hasMatch = false
    for (const mid of modelSet) {
      if (selectedSet.has(mid)) { hasMatch = true; break }
    }
    if (!hasMatch) continue
    const info = draftItemInfo.value.get(itemId) || {}
    itemsMap.set(`delete_${itemId}`, {
      itemId,
      rdName: info.rdName || `ID: ${itemId}`,
      ipn: info.ipn || '',
      changeType: 'delete'
    })
  }
  return Array.from(itemsMap.values())
})

// 全选/部分选状态
const allDraftSelected = computed(() => {
  return draftItems.value.length > 0 && draftItems.value.every(i => selectedDraftItemIds.value.has(i.itemId))
})
const someDraftSelected = computed(() => {
  return selectedDraftItemIds.value.size > 0 && !allDraftSelected.value
})

// 有机型变更的机型列表（用于按机型过滤提交）
const draftModels = computed(() => {
  return Array.from(draftModelIdSet.value).map(id => ({
    id,
    name: allModelsMap.value.get(id)?.displayName || allModelsMap.value.get(id)?.name || `型号 ${id}`
  }))
})

// 配置字段列值筛选辅助函数（按 modelId 隔离，操作 pending 暂存）
const hasFieldFilter = (field, modelId) => {
  const arr = fieldFilters[getFilterKey(field, modelId)]
  return arr && arr.length > 0
}
const clearFieldFilter = (field, modelId) => {
  const key = getFilterKey(field, modelId)
  pendingFieldFilters[key] = []
}
const selectAllFieldFilter = (field, modelId) => {
  const key = getFilterKey(field, modelId)
  pendingFieldFilters[key] = [...(fieldFilterOptions.value[key] || [])]
}

const isEmptyValue = (v) => _isEmptyValue(v)

// 根据草稿筛选过滤表格数据
function _computeFilteredData(skipDraftFilter = false) {
  let data = tableData.value

  // 隐藏全空行：所有选中机型的当前可见配置字段都为空
  const visibleFields = visibleConfigFields.value
  data = data.filter(row => {
    if (!row.model_values || visibleFields.length === 0) return false
    return selectedModels.value.some(modelId => {
      const mv = row.model_values[modelId]
      if (!mv) return false
      return visibleFields.some(f => !isEmptyValue(mv[f]))
    })
  })

  // 草稿筛选（统计场景跳过此阶段）
  if (!skipDraftFilter && draftFilterMode.value) {
    const selectedSet = draftScopeModelIds.value
    const visibleFields = visibleConfigFields.value
    data = filterByDraftMode(data, (row) => {
      const types = new Set()
      const rowId = row.id
      // 新增：newItemModelMap 或 draftChanges 中有 create 类型（仅可见字段）
      if (newItemModelMap.value.has(rowId)) {
        const modelSet = newItemModelMap.value.get(rowId)
        for (const mid of modelSet) {
          if (selectedSet.has(mid)) { types.add('create'); break }
        }
      }
      if (!types.has('create')) {
        for (const [k, c] of draftChanges.value.entries()) {
          if (c.changeType !== 'create') continue
          const parts = k.split('_')
          if (parseInt(parts[0]) !== rowId) continue
          if (!selectedSet.has(parseInt(parts[1]))) continue
          const field = parts.slice(2).join('_')
          if (visibleFields.includes(field)) { types.add('create'); break }
        }
      }
      // 修改：draftChanges 中有 update 类型（仅可见字段）
      for (const [k, c] of draftChanges.value.entries()) {
        if (c.changeType !== 'update') continue
        const parts = k.split('_')
        if (parseInt(parts[0]) !== rowId) continue
        if (!selectedSet.has(parseInt(parts[1]))) continue
        const field = parts.slice(2).join('_')
        if (visibleFields.includes(field)) { types.add('update'); break }
      }
      // 删除
      if (deletedItemModelMap.value.has(rowId)) {
        const modelSet = deletedItemModelMap.value.get(rowId)
        for (const mid of modelSet) {
          if (selectedSet.has(mid)) { types.add('delete'); break }
        }
      }
      return types
    })
  }

  // 差异筛选
  if (showDiffOnly.value && selectedModels.value.length >= 2) {
    data = data.filter(row =>
      selectedModels.value.some(mid =>
        row.model_values[mid] && Object.values(row.model_values[mid]._hasDiff || {}).some(Boolean)
      )
    )
  }

  // 研发状态未完成筛选
  if (showRdIncomplete.value) {
    data = data.filter(row => {
      const modelValues = row.model_values
      if (!modelValues) return false
      return selectedModels.value.some(modelId => {
        const v = modelValues[modelId]?.rd_status
        return v && v !== '已完成' && v !== 'N/A' && v !== '-'
      })
    })
  }

  // 配置字段列值筛选：按 `field|modelId` 逐列检查，多列 AND
  const activeFieldFilters = Object.entries(fieldFilters).filter(([, v]) => v.length > 0)
  if (activeFieldFilters.length > 0) {
    data = data.filter(row => {
      if (!row.model_values) return false
      return activeFieldFilters.every(([key, filterValues]) => {
        const [field, modelIdStr] = key.split('|')
        const modelId = parseInt(modelIdStr)
        const mv = row.model_values[modelId]
        if (!mv) return false
        const val = mv[field]
        const display = (val && val !== '' && val !== '-' && val !== 'N/A' && val !== '未定义') ? val : '(空)'
        return filterValues.includes(display)
      })
    })
  }

  return data
}

// 配置字段列值筛选选项：按 `field|modelId` 键控，收集每个机型在各字段上的唯一值
const fieldFilterOptions = computed(() => {
  const options = {}
  const seen = {}
  for (const row of tableData.value) {
    if (!row.model_values) continue
    for (const modelId of selectedModels.value) {
      for (const field of ['final_config', 'current_config', 'selection_config', 'rd_status']) {
        const mv = row.model_values[modelId]
        if (!mv) continue
        const key = getFilterKey(field, modelId)
        if (!options[key]) { options[key] = []; seen[key] = new Set() }
        const v = mv[field]
        const display = (v && v !== '' && v !== '-' && v !== 'N/A' && v !== '未定义') ? v : '(空)'
        if (!seen[key].has(display)) {
          seen[key].add(display)
          options[key].push(display)
        }
      }
    }
  }
  return options
})

// 预计算 _hasDiff（用 watch 避免 computed 副作用导致响应式异常）
const diffReady = ref(false)
const computeDiffs = () => {
  if (!showDiffOnly.value || selectedModels.value.length < 2) {
    // 清除陈旧的 _hasDiff
    for (const row of tableData.value) {
      if (!row.model_values) continue
      for (const mid of selectedModels.value) {
        if (row.model_values[mid]) row.model_values[mid]._hasDiff = {}
      }
    }
    diffReady.value = false
    return
  }
  const normalize = normalizeValue
  for (const row of tableData.value) {
    if (!row.model_values) continue
    for (const mid of selectedModels.value) {
      if (row.model_values[mid]) {
        row.model_values[mid]._hasDiff = {}
      }
    }
    for (const field of visibleConfigFields.value) {
      const refVal = normalize(referenceModel.value ? row.model_values[referenceModel.value]?.[field] : null)
      for (const mid of selectedModels.value) {
        if (mid === referenceModel.value) continue
        const mv = row.model_values[mid]
        if (!mv) continue
        if (normalize(mv[field]) !== refVal) {
          mv._hasDiff[field] = true
        }
      }
    }
  }
  diffReady.value = true
}
// 同步执行 watch，确保 _hasDiff 在 computed 求值前就绪
watch([showDiffOnly, tableData, selectedModels, referenceModel, visibleConfigFields], computeDiffs, { immediate: true, flush: 'sync' })

const filteredTableData = computed(() => {
  // 显式声明依赖，确保 draftFilterMode/draftFilters 变化时触发重新计算
  void draftFilterMode.value
  void draftFilters.value
  return _computeFilteredData(false)
})

const getConfigEmptyState = ({ seriesCount, modelCount, fieldCount, hasFilters }) => {
  if (!seriesCount) return { description: '请选择产品系列，查看机型配置', action: null }
  if (!modelCount) return { description: '请选择要查看的机型', action: 'models' }
  if (!fieldCount) return { description: '请通过“列筛选”至少显示一项机型配置字段', action: null }
  if (hasFilters) return { description: '没有符合当前筛选条件的配置，请调整或清除筛选', action: 'filters' }
  return { description: '当前机型没有可显示的配置，请调整机型选择或导入Excel', action: null }
}
const configEmptyState = computed(() => configLoadError.value
  ? { description: '数据加载失败，请点击上方“重新加载”', action: null }
  : getConfigEmptyState({
  seriesCount: selectedSeries.value.length, modelCount: selectedModels.value.length,
  fieldCount: visibleConfigFields.value.length, hasFilters: hasActiveFilters.value
}))

// 不含草稿筛选的基础可见数据（用于统计，不随草稿标签变化）
const baseFilteredData = computed(() => _computeFilteredData(true))

// 前端分页后的表格数据
const paginatedTableData = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredTableData.value.slice(start, start + pageSize.value)
})

const clampConfigPage = (page, total, size) => {
  const maxPage = Math.max(1, Math.ceil(Math.max(0, Number(total) || 0) / Math.max(1, Number(size) || 1)))
  return Math.min(maxPage, Math.max(1, Math.floor(Number(page) || 1)))
}
// 此处注册时机确保可见字段与分页引用已初始化。
watch([selectedModels, visibleConfigFields], cleanupFieldFilters, { immediate: true, deep: true, flush: 'sync' })
watch([() => filteredTableData.value.length, pageSize, currentPage], ([total, size, page]) => {
  const clamped = clampConfigPage(page, total, size)
  if (clamped !== page) currentPage.value = clamped
}, { immediate: true, flush: 'sync' })

// tableData / originalData O(1) 索引
const tableDataMap = computed(() => new Map(tableData.value.map(r => [r.id, r])))
const originalDataMap = computed(() => new Map(originalData.value.map(r => [r.id, r])))

// 单元格状态缓存：预计算当前页所有可见单元格的状态，模板中 O(1) 查找
const cellStateCache = computed(() => {
  const cache = new Map()
  for (const row of paginatedTableData.value) {
    const origRow = originalDataMap.value.get(row.id)
    for (const mid of selectedModels.value) {
      if (!row.model_values[mid]) continue
      for (const field of visibleConfigFields.value) {
        const key = `${row.id}_${mid}_${field}`
        const origVal = origRow?.model_values?.[mid]?.[field]
        cache.set(key, {
          isChanged: computeIsChanged(row.id, mid, field, origVal),
          changeType: computeChangeType(row.id, mid, field),
          draftOldValue: computeDraftOldVal(row.id, mid, field)
        })
      }
    }
  }
  return cache
})

// 辅助：预计算 isChanged (优先草稿/增删标记，其次对比原始值)
const computeIsChanged = (rowId, modelId, field, origVal) => {
  const ct = computeChangeType(rowId, modelId, field)
  if (ct) return true
  const key = `${rowId}_${modelId}_${field}`
  if (draftChanges.value.has(key)) return true
  if (origVal !== undefined) {
    const curVal = tableDataMap.value.get(rowId)?.model_values?.[modelId]?.[field]
    return isValueChanged(origVal, curVal)
  }
  return false
}

// 辅助：预计算 changeType
const computeChangeType = (rowId, modelId, field) => {
  const key = `${rowId}_${modelId}_${field}`
  const draftChange = draftChanges.value.get(key)
  if (draftChange) return draftChange.changeType || 'update'
  const createModels = newItemModelMap.value.get(rowId)
  if (createModels && (createModels.size === 0 || createModels.has(modelId))) return 'create'
  const deleteModels = deletedItemModelMap.value.get(rowId)
  if (deleteModels && (deleteModels.size === 0 || deleteModels.has(modelId))) return 'delete'
  return null
}

// 辅助：预计算草稿旧值
const computeDraftOldVal = (rowId, modelId, field) => {
  const key = `${rowId}_${modelId}_${field}`
  const change = draftChanges.value.get(key)
  return change ? change.oldValue : undefined
}

// 默认空状态
const EMPTY_CELL_STATE = { isChanged: false, changeType: null, draftOldValue: undefined }

// 模板用：O(1) 获取单元格状态
const getCellState = (rowId, modelId, field) => {
  return cellStateCache.value.get(`${rowId}_${modelId}_${field}`) || EMPTY_CELL_STATE
}

// 导入预览
const previewDialogVisible = ref(false)

const previewData = ref(null)
const groupImportImpactModels = models => {
  const groups = new Map()
  for (const model of models) {
    const seriesName = model.series_name || '未分类系列'
    if (!groups.has(seriesName)) groups.set(seriesName, { seriesName, models: [] })
    groups.get(seriesName).models.push(model)
  }
  return Array.from(groups.values())
}
const impactModelGroups = computed(() => groupImportImpactModels(previewData.value?.impact?.models || []))
const previewFiles = ref([])  // 支持多文件
const previewLoading = ref(false)
const importing = ref(false)
const importProgress = ref({ current: 0, total: 0 })  // 导入进度

// 多文件上传临时变量
let pendingFiles = []
let processTimer = null
let previewRequest = 0
let committedPreviewRequest = 0

// 右键菜单状态
const contextMenu = reactive({
  visible: false,
  x: 0,
  y: 0,
  row: null,
  modelId: null,
  field: null,
  scope: null,
  request: 0,
  positioned: false
})
const contextMenuRef = ref(null)

// 应用到所有机型对话框
const applyToAllDialog = reactive({
  visible: false, saving: false, request: 0,
  row: null, modelId: null, field: null, fieldName: '', value: null,
  scope: 'field', modelIds: [], targets: [], retryTargets: null, result: null
})

// 粘贴整行配置对话框
const pasteRowDialog = reactive({
  visible: false, saving: false, request: 0,
  sourceRow: null, targetRowId: null,
  modelIds: [], clipboard: null, targets: [], retryTargets: null, result: null
})
const rdCompleteSubmitting = ref(false)

// 行差异查看对话框
const rowDiffDialog = reactive({
  visible: false,
  row: null
})

// 复制的整行配置
const copiedRowConfig = ref(null)

// Phase 2: 多选单元格和复制粘贴
const selectedCells = ref([]) // { rowId, modelId, field }[]
const copiedCell = ref(null) // { row, modelId, field, value }
const isMultiSelectMode = ref(false)

// Phase 3: 键盘导航
const focusedCell = ref(null) // { rowId, modelId, field }

// 拖拽填充相关
const isDragging = ref(false)
const dragSource = ref(null) // { rowId, modelId, field, value }
const dragTargetCells = ref([]) // { rowId, modelId, field }[]

// 批量修改
const batchEditDialogVisible = ref(false)
const batchEditSubmitting = ref(false)
const batchEditResult = ref(null)
const batchEditTargets = ref(null)
const batchEditRowCount = computed(() => batchEditTargets.value
  ? new Set(batchEditTargets.value.map(target => target.row.id)).size
  : (batchEditForm.scope === 'selected' ? selectedRows.value.length : filteredTableData.value.length))
const batchEditModelCount = computed(() => batchEditTargets.value
  ? new Set(batchEditTargets.value.map(target => target.modelId)).size
  : selectedModels.value.length)
const batchEditForm = reactive({
  field: '',
  value: '',
  scope: 'selected'
})

// 对话框
const versionDialogVisible = ref(false)
const versionSubmitting = ref(false)
const versionCreateScope = ref(null)
const versionResults = ref([])
const versionHasSuccess = computed(() => versionResults.value.some(result => result.success))
const submitDialogVisible = ref(false)
const submitPreviewLoading = ref(false)
const submitSubmitting = ref(false)
const submitPreviews = ref([])
const submitPreviewError = ref('')
const submitResults = ref([])
let submitPreviewRequest = 0
const submitScope = ref(null)
const versionForm = reactive({
  version_number: '',
  version_name: '',
  description: ''
})
const submitForm = reactive({
  version_number: '',
  description: '',
  item_ids: null,  // 部分提交时选中项ID列表
  model_ids: null  // 按机型提交时选中的机型ID列表
})

// 批量操作
const batchSubmitDialog = reactive({
  visible: false,
  loading: false,
  error: '',
  scope: null,
  availableBatches: [],  // { batchId, seriesId, seriesName, changeCount }
  selectedBatchIds: [],
  versionNumber: '',
  description: ''
})
const batchVersionCheck = useVersionPreflight(() => ({
  enabled: batchSubmitDialog.visible && !batchSubmitDialog.loading,
  versionNumber: batchSubmitDialog.versionNumber,
  seriesIds: batchSubmitDialog.availableBatches
    .filter(review => batchSubmitDialog.selectedBatchIds.includes(review.batch_id))
    .map(review => review.series_id)
}), checkSubmissionVersion)
const batchSubmitSubmitting = ref(false)
const discardSubmitting = ref(false)
let batchSubmitPreviewRequest = 0
const reviewInteractionLocked = computed(() => discardSubmitting.value || versionSubmitting.value || submitDialogVisible.value || batchSubmitDialog.visible || batchEditSubmitting.value || rdCompleteSubmitting.value || applyToAllDialog.saving || pasteRowDialog.saving)
const batchSubmitResultDialog = reactive({
  visible: false,
  action: 'submit',
  scope: null,
  error: '',
  results: []  // { seriesName, versionNumber, changes, success, message }
})

// 加载枚举值
const loadEnumValues = async () => {
  try {
    const res = await getEnumValues()
    // 选型类别：排除"已完成"
    enumValues.selectionTypes = (res.selection_types || []).filter(v => v !== '已完成')
    // 研发状态：包含未定义、未完成、招标完成、已完成
    enumValues.rdStatuses = (res.rd_statuses || []).filter(v =>
      ['未定义', '未完成', '招标完成', '已完成'].includes(v)
    )
    // 最终配置和当前配置：合并后排除"已完成"
    const allValues = [...new Set([...res.selection_types || [], ...res.rd_statuses || []])]
    enumValues.configValues = allValues.filter(v => v !== '已完成')
  } catch (error) {
    console.error('加载枚举值失败:', error)
  }
}

// 获取批量修改选项
const getBatchEditOptions = () => {
  switch (batchEditForm.field) {
    case 'selection_config':
      return enumValues.selectionTypes
    case 'rd_status':
      return enumValues.rdStatuses
    default:
      return enumValues.configValues
  }
}

// 加载产品系列
let seriesLoadRequest = 0
const loadSeries = async ({ restoreSelection = true } = {}) => {
  const request = ++seriesLoadRequest
  const isCurrent = () => request === seriesLoadRequest
  modelLoadRequest++
  configReady.value = false
  configLoadError.value = ''
  try {
    const res = await getSeriesList()
    if (!isCurrent()) return false
    seriesList.value = res.items || []

    if (seriesList.value.length > 0) {
      if (!restoreSelection) {
        selectedSeries.value = selectedSeries.value.filter(id => seriesList.value.some(series => series.id === id))
      } else {
        // 仅初次加载恢复保存的选择，返回页面保留当前选择。
        const saved = localStorage.getItem(SERIES_SELECTION_KEY)
        if (saved) {
          try {
            const parsed = JSON.parse(saved)
            const validIds = parsed.selected_ids.filter(id => seriesList.value.some(s => s.id === id))
            selectedSeries.value = validIds
          } catch {
            selectedSeries.value = []
          }
        } else {
          selectedSeries.value = []
        }
      }
    } else {
      selectedSeries.value = []
      allModelsMap.value.clear()
      selectedModels.value = []
      tempSelectedModels.value = []
      tableData.value = []
    }
    const selected = selectedSeries.value.length > 0
    const loaded = await loadModels()
    return isCurrent() && (!selected || loaded)
  } catch (error) {
    if (!isCurrent()) return false
    configLoadError.value = '产品系列加载失败，请检查本地服务后重新加载'
    console.error('加载产品系列失败:', error)
    ElMessage.error('加载产品系列失败')
    return false
  }
}

// 全选系列和清空仅修改下拉框中的临时选择。
const selectAllSeries = () => { seriesPickerValues.value = seriesList.value.map(s => s.id) }
const clearAllSeries = () => { seriesPickerValues.value = [] }

let modelDropdownOpen = false
// 先绘制下拉框收起状态和加载提示，再更新列或请求数据。
const afterPickerPaint = () => new Promise(resolve => {
  requestAnimationFrame(() => requestAnimationFrame(resolve))
})
const applyPickerSelection = async (current, values, message, refresh) => {
  if (applyingPicker.value) return
  const previous = current.value
  const next = new Set(values)
  if (next.size === previous.length && previous.every(id => next.has(id))) return
  pickerLoadingText.value = message
  try {
    await nextTick()
    await afterPickerPaint()
    if (current.value !== previous || !configPageRef.value) return
    if (current === selectedModels && !configReady.value) return
    current.value = [...next]
    currentPage.value = 1
    if (refresh) await refresh()
    await nextTick()
    await afterPickerPaint()
  } finally {
    pickerLoadingText.value = ''
  }
}

const applyModelSelection = () => {
  if (!modelDropdownOpen) return applyPickerSelection(selectedModels, tempSelectedModels.value, '正在更新机型配置…')
}

const onModelDropdownVisibleChange = (visible) => {
  modelDropdownOpen = visible
  if (visible) {
    tempSelectedModels.value = [...selectedModels.value]
    loadModelCombinations()
  } else {
    return applyModelSelection()
  }
}

// 机型全选
const selectAllModels = () => {
  tempSelectedModels.value = Array.from(allModelsMap.value.keys())
}

// 机型取消全选
const clearAllModels = () => {
  tempSelectedModels.value = []
}

// 机型反选
const invertModelSelection = () => {
  const currentSet = new Set(tempSelectedModels.value)
  tempSelectedModels.value = Array.from(allModelsMap.value.keys()).filter(id => !currentSet.has(id))
}

// 选中所有匹配搜索文本的型号
const selectMatchingModels = () => {
  const q = modelFilterText.value.trim().toLowerCase()
  if (!q) return
  const matched = matchingSelectableModelIds.value
  if (matched.length > 0) {
    const current = new Set(tempSelectedModels.value)
    for (const id of matched) current.add(id)
    tempSelectedModels.value = Array.from(current)
  }
}

// 打开时暂存勾选，收起时统一应用。关闭状态直接删除标签也走同一更新流程。
const createDeferredPicker = (current, message, refresh) => {
  const pending = ref(null)
  let open = false
  const apply = async values => {
    try {
      await applyPickerSelection(current, values, message, refresh)
    } finally {
      pending.value = null
    }
  }
  const values = computed({
    get: () => pending.value ?? current.value,
    set: next => {
      pending.value = next
      if (!open) apply(next)
    }
  })
  const onVisibleChange = visible => {
    open = visible
    if (visible) pending.value = [...current.value]
    else if (pending.value) return apply(pending.value)
  }
  return { values, onVisibleChange }
}
const { values: seriesPickerValues, onVisibleChange: onSeriesDropdownVisibleChange } =
  createDeferredPicker(selectedSeries, '正在更新产品系列…', () => {
    showDiffOnly.value = false
    referenceModel.value = null
    saveSeriesSelection()
    return loadModels()
  })
const { values: categoryPickerValues, onVisibleChange: onCategoryDropdownVisibleChange } =
  createDeferredPicker(selectedCategories, '正在更新配置分类…', () => onFilterChange())

// 加载产品型号（从所有选中系列并行加载）
let modelLoadRequest = 0
const loadModels = async ({ modelGroup } = {}) => {
  const request = ++modelLoadRequest
  const seriesIds = [...selectedSeries.value]
  const isCurrent = () => request === modelLoadRequest && seriesIds.length === selectedSeries.value.length && seriesIds.every((id, i) => id === selectedSeries.value[i])
  configLoadError.value = ''
  configReady.value = false
  if (!seriesIds.length) {
    allModelsMap.value.clear()
    selectedModels.value = []
    tempSelectedModels.value = []
    tableData.value = []
    originalData.value = []
    await loadData()
    configReady.value = true
    return false
  }
  try {
    const results = await Promise.all(seriesIds.map(sid => getModels(sid)))
    if (!isCurrent()) return false
    const models = new Map()
    results.forEach((res, idx) => {
      const seriesId = seriesIds[idx]
      const seriesName = seriesList.value.find(s => s.id === seriesId)?.name || ''
      for (const m of (res.items || [])) models.set(m.id, { id: m.id, name: m.name, displayName: m.display_name || m.name, seriesId, seriesName, source_uuid: m.source_uuid, aliases: m.aliases || [], sub_series: m.sub_series || [] })
    })
    const selection = modelGroup ? resolveGroupModels(modelGroup, models) : null
    if (selection && !selection.ids.length) { ElMessage.warning('该分组的机型已不存在或名称不唯一，请更新分组'); return false }
    modelSubseriesProblems.value = [...new Set(results.flatMap(result => result.sub_series_problems || []))]
    allModelsMap.value = models
    selectedModels.value = selection ? selection.ids : selectedModels.value.filter(mid => models.has(mid))
    if (!modelGroup) applySavedOrder(selectedModels.value)
    showDiffOnly.value = false
    referenceModel.value = null
    tempSelectedModels.value = [...selectedModels.value]
    if (!await loadData()) {
      if (isCurrent() && !configLoadError.value) configLoadError.value = '配置数据加载失败，请重新加载'
      return false
    }
    if (!isCurrent()) return false
    const draftLoaded = await initDraft()
    if (!isCurrent()) return false
    if (!draftLoaded) {
      tableData.value = []
      originalData.value = []
      configLoadError.value = '草稿状态加载失败，请重新加载后再编辑'
      ElMessage.error(configLoadError.value)
      return false
    }
    configLoadError.value = ''
    configReady.value = true
    if (selection?.missing) ElMessage.warning(`已恢复 ${selection.ids.length} 个机型，${selection.missing} 个机型未找到或名称不唯一`)
    return true
  } catch (error) {
    if (!isCurrent()) return false
    configLoadError.value = '机型数据加载失败，请检查本地服务后重新加载'
    tableData.value = []
    originalData.value = []
    console.error('加载产品型号失败:', error)
    if (error.response?.status === 404) {
      ElMessage.warning('当前选中的系列已被删除，请重新选择')
      if (!modelGroup) await loadSeries()
    } else ElMessage.error('加载产品型号失败，请重试')
    return false
  }
}

// 加载配置数据（从所有选中系列并行加载，按 IPN 合并）
let dataLoadRequest = 0
const loadData = async () => {
  const request = ++dataLoadRequest
  const seriesIds = [...selectedSeries.value]
  const isCurrent = () => request === dataLoadRequest && seriesIds.length === selectedSeries.value.length && seriesIds.every((id, i) => id === selectedSeries.value[i])
  configLoadError.value = ''
  if (selectedSeries.value.length === 0) {
    tableData.value = []
    originalData.value = []
    loading.value = false
    return true
  }

  loading.value = true
  try {
    // 加载全部数据（limit: 99999），前端分页
    const paramsBase = {
      categories: selectedCategories.value.length > 0 ? selectedCategories.value.join(',') : undefined,
      search: searchText.value || undefined,
      include_empty: true,
      skip: 0,
      limit: 99999
    }

    const results = await Promise.all(
      seriesIds.map(sid => getConfigRows({ ...paramsBase, series_id: sid }))
    )

    if (!isCurrent()) return false

    // 按 IPN 合并 model_values
    const mergedMap = new Map() // ipn -> mergedRow
    results.forEach((res, idx) => {
      const seriesId = seriesIds[idx]
      for (const item of (res.items || [])) {
        const ipn = item.ipn || `__no_ipn_${item.id}`
        if (!mergedMap.has(ipn)) {
          // 以第一个出现的 ConfigItem 字段为权威值
          mergedMap.set(ipn, {
            id: item.id,
            ipn: item.ipn,
            rd_name: item.rd_name,
            v_code: item.v_code,
            zh_desc: item.zh_desc,
            en_desc: item.en_desc,
            category: item.category,
            model_values: {}
          })
        }
        const merged = mergedMap.get(ipn)
        // 合并 model_values
        if (item.model_values) {
          for (const [modelId, values] of Object.entries(item.model_values)) {
            const mid = parseInt(modelId)
            if (!merged.model_values[mid]) {
              merged.model_values[mid] = values
            }
          }
        }
      }
    })

    tableData.value = Array.from(mergedMap.values())
    // 深拷贝保存原始数据
    originalData.value = JSON.parse(JSON.stringify(tableData.value))
    return true
  } catch (error) {
    if (!isCurrent()) return false
    tableData.value = []
    originalData.value = []
    configLoadError.value = '配置数据加载失败，请检查本地服务后重新加载'
    console.error('加载配置数据失败:', error)
    if (error.response?.status === 404) {
      ElMessage.warning('当前选中的系列已被删除，请重新选择')
      tableData.value = []
      if (!applyingModelGroup.value) await loadSeries()
    } else {
      ElMessage.error('加载数据失败')
    }
    return false
  } finally {
    if (request === dataLoadRequest) loading.value = false
  }
}

// 检查字段是否被修改（基于实际值与原始值的比较）
const isFieldChanged = (rowId, modelId, field) => {
  // 检查是否是机型级新增（仅标记新增机型的列）
  const createModels = newItemModelMap.value.get(rowId)
  if (createModels && (createModels.size === 0 || createModels.has(modelId))) return true
  // 检查是否是机型级删除（仅标记删除机型的列）
  const deleteModels = deletedItemModelMap.value.get(rowId)
  if (deleteModels && (deleteModels.size === 0 || deleteModels.has(modelId))) return true
  // 优先检查草稿记录（适用于导入、回滚等批量操作产生的草稿）
  const key = `${rowId}_${modelId}_${field}`
  if (draftChanges.value.has(key)) {
    return true
  }

  // 获取当前显示的值
  const currentRow = tableData.value.find(r => r.id === rowId)
  const currentValue = currentRow?.model_values?.[modelId]?.[field]

  // 获取原始值（从 originalData）
  const originalRow = originalData.value.find(r => r.id === rowId)
  const originalValue = originalRow?.model_values?.[modelId]?.[field]

  // 比较是否真正不同
  return isValueChanged(originalValue, currentValue)
}

// 获取单元格变更类型：'create' | 'update' | 'delete' | null
const getCellChangeType = (rowId, modelId, field) => {
  // 优先检查草稿记录（精确到 field）
  const key = `${rowId}_${modelId}_${field}`
  const draftChange = draftChanges.value.get(key)
  if (draftChange) {
    return draftChange.changeType || 'update'
  }

  // 检查机型级新增
  const createModels = newItemModelMap.value.get(rowId)
  if (createModels && (createModels.size === 0 || createModels.has(modelId))) {
    return 'create'
  }

  // 检查机型级删除
  const deleteModels = deletedItemModelMap.value.get(rowId)
  if (deleteModels && (deleteModels.size === 0 || deleteModels.has(modelId))) {
    return 'delete'
  }

  return null
}

// 获取原始值
const getOriginalValue = (rowId, modelId, field) => {
  const key = `${rowId}_${modelId}_${field}`
  const change = draftChanges.value.get(key)
  if (change) {
    return change.oldValue
  }
  // 回退到 originalData（注意：导入/回滚后数据库已被更新，此值可能不是真正的原始值）
  const originalRow = originalData.value.find(r => r.id === rowId)
  return originalRow?.model_values?.[modelId]?.[field]
}

// 仅从草稿记录取原值，不依赖 originalData（导入/回滚后 originalData 可能已被数据库新值覆盖）
const getDraftOldValue = (rowId, modelId, field) => {
  const key = `${rowId}_${modelId}_${field}`
  const change = draftChanges.value.get(key)
  return change ? change.oldValue : undefined
}

// 获取删除项的旧值（来自快照），无效值返回 undefined 以便模板回退到 '-'
const getDeleteOldValue = (rowId, modelId, field) => {
  const snapKey = `${rowId}_${modelId}`
  const snapVals = draftDeleteValues.value.get(snapKey)
  if (!snapVals) return undefined
  const val = snapVals[field]
  // N/A、None、空字符串均视为无有效旧值
  if (val == null || val === '' || val === 'N/A' || val === 'None') return undefined
  return val
}

// 调试：从控制台查看特定单元格的草稿数据，用法: debugDraft(行id, 机型id, '字段名')
window.debugDraft = (rowId, modelId, field) => {
  if (rowId == null) {
    console.log('=== 所有草稿项信息 ===')
    draftItemInfo.value.forEach((info, id) => {
      console.log(`  item_id=${id}, rdName="${info.rdName}", ipn="${info.ipn}"`)
    })
    console.log('=== draftChanges 数量:', draftChanges.value.size)
    return
  }
  const key = `${rowId}_${modelId}_${field}`
  const change = draftChanges.value.get(key)
  console.log('draftChanges key:', key)
  console.log('change:', change)
  console.log('draftChanges has key:', draftChanges.value.has(key))
  const info = draftItemInfo.value.get(rowId)
  console.log('item info:', info)
}

// 检查值是否真正变化（使用共享方法）
const isValueChanged = (oldVal, newVal) => _isValueChanged(oldVal, newVal)

let searchTimer
const queueSearch = () => { clearTimeout(searchTimer); searchTimer = setTimeout(flushSearch, 300) }
const flushSearch = () => { clearTimeout(searchTimer); onFilterChange() }
const pasteSearchTerms = event => {
  const pasted = event.clipboardData?.getData('text/plain')
  const input = event.target
  if (!pasted || !/[\r\n]/.test(pasted) || typeof input?.value !== 'string') return

  event.preventDefault()
  const terms = pasted.replace(/\r\n?|\n/g, '，')
  const start = input.selectionStart ?? input.value.length
  const end = input.selectionEnd ?? start
  searchText.value = input.value.slice(0, start) + terms + input.value.slice(end)
  queueSearch()
  const cursor = start + terms.length
  nextTick(() => input.setSelectionRange(cursor, cursor))
}
const hasActiveFilters = computed(() => Boolean(searchText.value || selectedCategories.value.length !== categoryOptions.length || draftFilterMode.value || showDiffOnly.value || showRdIncomplete.value || Object.values(fieldFilters).some(values => values.length)))
const resetActiveFilters = async () => {
  clearTimeout(searchTimer)
  searchText.value = ''
  selectedCategories.value = [...categoryOptions]
  clearDraftFilter()
  showDiffOnly.value = false; showRdIncomplete.value = false
  for (const key of Object.keys(fieldFilters)) { fieldFilters[key] = []; pendingFieldFilters[key] = [] }
  await onFilterChange()
}

// 筛选条件变更时立即刷新
const onFilterChange = async () => {
  if (applyingModelGroup.value) return
  currentPage.value = 1
  await loadData()
}

const retryConfiguration = async () => {
  if (configRetrying.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  configRetrying.value = true
  try {
    await loadSeries()
  } finally { configRetrying.value = false }
}

// 初始化草稿批次（多系列）
let draftLoadRequest = 0
const initDraft = async () => {
  const request = ++draftLoadRequest
  const seriesIds = [...selectedSeries.value]
  const isCurrent = () => request === draftLoadRequest && seriesIds.length === selectedSeries.value.length && seriesIds.every((id, i) => id === selectedSeries.value[i])
  configReady.value = false
  if (!seriesIds.length) {
    configReady.value = true
    return true
  }

  // 先清空旧状态
  draftChanges.value.clear()
  draftItemInfo.value = new Map()
  newItemModelMap.value = new Map()
  deletedItemModelMap.value = new Map()
  newItemIds.value = new Set()
  deletedItemIds.value = new Set()
  draftDeleteValues.value = new Map()
  draftModelIdSet.value = new Set()
  draftStats.total = 0
  draftStats.create = 0
  draftStats.update = 0
  draftStats.delete = 0

  let success = true
  const newBatchMap = new Map()
  const createModelMap = new Map()
  const deleteModelMap = new Map()
  const infoMap = new Map()
  const modelIdSet = new Set()
  const importedIds = new Set()

  for (const seriesId of seriesIds) {
    try {
      let batchId
      try {
        const res = await getCurrentDraftBatch(seriesId)
        if (!isCurrent()) return false
        if (res?.exists) {
          batchId = res.batch.id
          for (const id of res.batch.imported_model_ids || []) importedIds.add(id)
          // 恢复草稿变更记录
          for (const d of (res.drafts || [])) {
            if (d.item_id && !infoMap.has(d.item_id)) {
              infoMap.set(d.item_id, { rdName: d.rd_name, ipn: d.ipn })
            }
            if (d.change_type === 'create' && d.item_id && d.model_id) {
              // 有 field_name 的是单元格级新增（从未定义改为有值），放入 draftChanges
              if (d.field_name) {
                const key = `${d.item_id}_${d.model_id}_${d.field_name}`
                draftChanges.value.set(key, {
                  oldValue: d.old_value,
                  newValue: d.new_value,
                  draftId: d.id,
                  changeType: 'create'
                })
                draftStats.create++
                draftStats.total++
              } else {
                if (!createModelMap.has(d.item_id)) createModelMap.set(d.item_id, new Set())
                createModelMap.get(d.item_id).add(d.model_id)
                modelIdSet.add(d.model_id)
                draftStats.create++
                draftStats.total++
              }
            } else if (d.change_type === 'delete' && d.item_id && d.model_id) {
              if (!deleteModelMap.has(d.item_id)) deleteModelMap.set(d.item_id, new Set())
              deleteModelMap.get(d.item_id).add(d.model_id)
              modelIdSet.add(d.model_id)
              draftStats.delete++
              draftStats.total++
              if (d.snapshot_values) {
                try {
                  const snapVals = JSON.parse(d.snapshot_values)
                  draftDeleteValues.value.set(`${d.item_id}_${d.model_id}`, snapVals)
                } catch (e) { /* ignore */ }
              }
            } else if (d.change_type === 'update' && d.item_id && d.model_id) {
              modelIdSet.add(d.model_id)
              const key = `${d.item_id}_${d.model_id}_${d.field_name}`
              // 重新判断：旧值为空/未定义等应视为新增而非修改
              const isValueEmpty = (v) => !v || v === '-' || v === 'N/A' || v === '未定义' || v === ''
              const actualChangeType = isValueEmpty(d.old_value) ? 'create' : 'update'
              draftChanges.value.set(key, {
                oldValue: d.old_value,
                newValue: d.new_value,
                draftId: d.id,
                changeType: actualChangeType
              })
              if (actualChangeType === 'create') {
                draftStats.create++
              } else {
                draftStats.update++
              }
              draftStats.total++
            }
          }
        }
      } catch (error) { if (error.response?.status !== 404) throw error }

      if (!batchId) {
        const batchRes = await createDraftBatch(seriesId)
        if (!isCurrent()) return false
        batchId = batchRes.id
      }
      newBatchMap.set(seriesId, batchId)
    } catch (error) {
      if (!isCurrent()) return false
      success = false
      console.error(`系列 ${seriesId} 初始化草稿失败:`, error)
    }
  }

  if (!isCurrent()) return false
  draftBatchMap.value = newBatchMap
  refreshSaveFeedback()
  draftItemInfo.value = infoMap
  newItemModelMap.value = createModelMap
  deletedItemModelMap.value = deleteModelMap
  newItemIds.value = new Set(createModelMap.keys())
  deletedItemIds.value = new Set(deleteModelMap.keys())
  draftModelIdSet.value = modelIdSet
  importedDraftModelIds.value = importedIds
  if (excludeImportedModels.value && !importedIds.size) clearDraftFilter()
  configReady.value = success
  return success
}

// 获取型号名称（跨系列格式：seriesName / modelName，用于下拉显示等）
const getModelName = (modelId) => {
  const m = allModelsMap.value.get(modelId)
  return m ? `${m.seriesName} / ${m.displayName || m.name}` : ''
}

// 获取型号简称（仅 modelName，自动省略与系列名重复的前缀）
const getModelShortName = (modelId) => _getModelShortName(allModelsMap.value, modelId)

// 按系列分组的已选型号（用于表头层级显示）
const groupedSelectedModels = computed(() => groupModelsBySeries(allModelsMap.value, selectedModels.value))

const getModelNames = (modelIds) => {
  return Array.from(modelIds).map(id => getModelName(id)).filter(Boolean).join(', ')
}

// 表格选择变化
const handleSelectionChange = (rows) => {
  selectedRows.value = rows
}

let editSessionSequence = 0
let editOpenTimer = null
const getEditSelect = () => Array.isArray(editSelectRef.value) ? editSelectRef.value[0] : editSelectRef.value
const cancelEditSession = () => {
  clearTimeout(editOpenTimer)
  editOpenTimer = null
  editingCell.value = null
}
const isEditSessionCurrent = session => Boolean(session) && editingCell.value === session &&
  !session.committed && configReady.value && !loading.value && !applyingModelGroup.value &&
  !reviewInteractionLocked.value && currentPage.value === session.page && pageSize.value === session.pageSize &&
  selectedModels.value.includes(session.modelId) && visibleConfigFields.value.includes(session.field) &&
  paginatedTableData.value.includes(session.row) && isDraftCellContextCurrent(session.context)

// 开始编辑单元格
const startEdit = (row, modelId, field) => {
  if (!configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value ||
      !paginatedTableData.value.includes(row) || !selectedModels.value.includes(modelId) ||
      !visibleConfigFields.value.includes(field)) return false
  const current = editingCell.value
  if (isEditSessionCurrent(current) && current.row === row && current.modelId === modelId && current.field === field) return true
  cancelEditSession()
  const key = `${row.id}_${modelId}_${field}`
  editingCell.value = {
    id: ++editSessionSequence, row, rowId: row.id, modelId, field,
    context: captureDraftCellContext(row, modelId, field, key),
    value: row.model_values?.[modelId]?.[field], committed: false,
    page: currentPage.value, pageSize: pageSize.value
  }
  const session = editingCell.value
  nextTick(() => {
    if (!isEditSessionCurrent(session)) return
    const select = getEditSelect()
    if (!select) return
    select.focus()
    editOpenTimer = setTimeout(() => {
      editOpenTimer = null
      if (!isEditSessionCurrent(session) || getEditSelect() !== select || select.expanded) return
      select.toggleMenu?.()
    }, 50)
  })
  return true
}

// 结束编辑单元格
const finishEdit = async (row, modelId, field, newValue, session) => {
  if (!isEditSessionCurrent(session) || session.row !== row || session.modelId !== modelId || session.field !== field) return false
  session.committed = true
  cancelEditSession()
  const context = session.context
  const key = context.key
  const oldValue = draftBaseline(draftChanges.value.get(key), context.originalRow?.model_values?.[modelId]?.[field])
  // 编辑器先保存会话值，提交后才更新行，避免筛选移走正在编辑的行。
  row.model_values[modelId][field] = newValue
  if (!isValueChanged(oldValue, newValue)) {
    if (draftChanges.value.has(key) || hasPendingDraftCellOperation(row, modelId, field)) {
      return await removeDraftChange(row, modelId, field, key, context)
    }
    return true
  }
  return await handleCellChange(row, modelId, field, newValue, oldValue, context)
}

const draftSaveFeedback = reactive({ pending: 0, message: '', lastCell: null, failedCell: null, failures: new Map(), successes: new Map(), sequence: 0 })
const isFeedbackCellScopeCurrent = context => Boolean(context) &&
  (!context.seriesId || selectedSeries.value.includes(context.seriesId)) && isDraftCellScopeCurrent(context)
const refreshSaveFeedback = (context = null) => {
  for (const entries of [draftSaveFeedback.failures, draftSaveFeedback.successes]) {
    for (const [key, cell] of entries) if (!isFeedbackCellScopeCurrent(cell)) entries.delete(key)
  }
  draftSaveFeedback.pending = Array.from(draftCellOperations.values())
    .filter(state => isFeedbackCellScopeCurrent(state.context)).reduce((total, state) => total + state.pending, 0)
  const latest = entries => Array.from(entries.values()).sort((left, right) => right.sequence - left.sequence)[0] || null
  draftSaveFeedback.lastCell = latest(draftSaveFeedback.successes)
  draftSaveFeedback.failedCell = latest(draftSaveFeedback.failures)
  draftSaveFeedback.message = draftSaveFeedback.failures.size
    ? `仍有 ${draftSaveFeedback.failures.size} 处保存或撤销失败，可逐一重试`
    : isFeedbackCellScopeCurrent(context) && context.action === 'undo' ? '已撤销单元格草稿'
    : isFeedbackCellScopeCurrent(context) && context.action === 'unchanged' ? '配置未变化，无新增草稿'
    : draftSaveFeedback.lastCell ? '草稿已保存' : ''
}
const undoLastCell = async () => {
  refreshSaveFeedback()
  const cell = draftSaveFeedback.lastCell
  if (!cell || !isDraftCellScopeCurrent(cell)) { ElMessage.warning('操作范围已变化，请在当前单元格上撤销'); return }
  const row = tableData.value.find(row => row.id === cell.row.id)
  if (!row) { ElMessage.warning('该行不在当前筛选中，请清除筛选后撤销'); return }
  await removeDraftChange(row, cell.modelId, cell.field, cell.key)
}
const retryFailedCell = async () => {
  refreshSaveFeedback()
  const cell = draftSaveFeedback.failedCell
  if (!cell || !isDraftCellScopeCurrent(cell)) return
  const row = tableData.value.find(row => row.id === cell.row.id)
  if (!row?.model_values?.[cell.modelId]) { ElMessage.warning('该行不在当前筛选中，请清除筛选后重试'); return }
  if (cell.action === 'undo') { await removeDraftChange(row, cell.modelId, cell.field, cell.key); return }
  if (cell.attemptedValue === undefined) return
  row.model_values[cell.modelId][cell.field] = cell.attemptedValue
  await handleCellChange(row, cell.modelId, cell.field, cell.attemptedValue)
}

// 同一单元格的保存和撤销必须按用户操作顺序到达后端。
const draftCellOperations = new Map()
const getDraftCellOperationKey = (row, modelId, field) => {
  const seriesId = findSeriesIdByModelId(modelId)
  const batchId = seriesId ? draftBatchMap.value.get(seriesId) : undefined
  return `${seriesId}_${batchId}_${row.id}_${modelId}_${field}`
}

const hasPendingDraftCellOperation = (row, modelId, field) => {
  const state = draftCellOperations.get(getDraftCellOperationKey(row, modelId, field))
  return Boolean(state?.pending)
}

const enqueueDraftCellOperation = (context, operation, deferFeedback = false) => {
  let state = draftCellOperations.get(context.operationKey)
  if (!state) {
    state = {
      tail: Promise.resolve(),
      generation: 0,
      pending: 0,
      serverHasDraft: draftChanges.value.has(context.key)
    }
    draftCellOperations.set(context.operationKey, state)
  }

  const generation = ++state.generation
  context.sequence = ++draftSaveFeedback.sequence
  state.pending++
  state.context = context
  if (!deferFeedback) refreshSaveFeedback()
  const isLatest = () => draftCellOperations.get(context.operationKey) === state && state.generation === generation
  const result = state.tail.then(() => operation(isLatest, state))
  state.tail = result.catch(() => undefined)
  return result.then(success => {
    if (isLatest() && isFeedbackCellScopeCurrent(context)) {
      if (success) {
        draftSaveFeedback.failures.delete(context.operationKey)
        if (context.action === 'undo' || context.action === 'unchanged') draftSaveFeedback.successes.delete(context.operationKey)
        else draftSaveFeedback.successes.set(context.operationKey, { ...context })
      } else {
        draftSaveFeedback.failures.set(context.operationKey, { ...context })
      }
      if (!deferFeedback) refreshSaveFeedback(context)
    }
    return success
  }).finally(() => {
    const latestOutcome = isLatest() && isFeedbackCellScopeCurrent(context) ? context : null
    state.pending--
    if (state.pending === 0 && draftCellOperations.get(context.operationKey) === state) {
      draftCellOperations.delete(context.operationKey)
    }
    if (!deferFeedback) refreshSaveFeedback(latestOutcome)
  })
}

const captureDraftCellContext = (row, modelId, field, key) => {
  const seriesId = findSeriesIdByModelId(modelId)
  return {
    row,
    modelId,
    field,
    key,
    seriesId,
    batchId: seriesId ? draftBatchMap.value.get(seriesId) : undefined,
    originalRow: originalDataMap.value.get(row.id),
    operationKey: getDraftCellOperationKey(row, modelId, field)
  }
}

const isDraftCellScopeCurrent = (context) => {
  if (context.seriesId && findSeriesIdByModelId(context.modelId) !== context.seriesId) return false
  if (context.batchId !== undefined && draftBatchMap.value.get(context.seriesId) !== context.batchId) return false
  return true
}

const isDraftCellContextCurrent = (context) => {
  return tableData.value.includes(context.row) && isDraftCellScopeCurrent(context)
}

const reconcileCurrentDraftCell = (context, value, isLatest = () => true) => {
  if (!isLatest() || !isDraftCellScopeCurrent(context)) return
  const currentRow = tableData.value.find(row => row.id === context.row.id)
  if (currentRow?.model_values?.[context.modelId]) {
    currentRow.model_values[context.modelId][context.field] = value
  }
}

const restoreWorkingCell = (context, isLatest = () => true) => {
  if (!isLatest() || !isDraftCellContextCurrent(context)) return
  const fallback = context.originalRow?.model_values?.[context.modelId]?.[context.field]
  const value = draftWorkingValue(draftChanges.value.get(context.key), fallback)
  if (context.row.model_values?.[context.modelId]) {
    context.row.model_values[context.modelId][context.field] = value
  }
}

// 删除草稿变更
const removeDraftChange = (row, modelId, field, key, frozenContext = null) => {
  const context = frozenContext || captureDraftCellContext(row, modelId, field, key)
  context.action = 'undo'
  if (!context.seriesId || context.batchId === undefined) {
    restoreWorkingCell(context)
    ElMessage.error('草稿批次未准备好，请重新加载后编辑')
    return Promise.resolve(false)
  }

  return enqueueDraftCellOperation(context, async (isLatest, state) => {
    const change = draftChanges.value.get(key)
    if (!state.serverHasDraft) {
      restoreWorkingCell(context, isLatest)
      return true
    }

    try {
      await deleteDraftByKey(context.batchId, row.id, modelId, field)
      state.serverHasDraft = false
      if (isDraftCellScopeCurrent(context)) {
        const baselineValue = draftBaseline(change, context.originalRow?.model_values?.[modelId]?.[field])
        if (context.originalRow?.model_values?.[modelId]) {
          context.originalRow.model_values[modelId][field] = baselineValue
        }
        const currentOriginalRow = originalDataMap.value.get(row.id)
        if (currentOriginalRow?.model_values?.[modelId]) {
          currentOriginalRow.model_values[modelId][field] = baselineValue
        }
        draftChanges.value.delete(key)
        Object.assign(draftStats, updateDraftStats(draftStats, change?.changeType, null))
        reconcileCurrentDraftCell(context, baselineValue, isLatest)
      }
      return true
    } catch (error) {
      restoreWorkingCell(context, isLatest)
      console.error('删除草稿失败:', error)
      if (isLatest() && isFeedbackCellScopeCurrent(context)) ElMessage.error('撤销变更失败: ' + (error.response?.data?.detail || '请重试'))
      return false
    }
  })
}

// 单元格变更
const handleCellChange = (row, modelId, field, newValue, oldValue, frozenContext = null, rowWriter = null) => {
  const key = `${row.id}_${modelId}_${field}`
  const context = frozenContext || captureDraftCellContext(row, modelId, field, key)
  if (!context.seriesId || context.batchId === undefined) {
    restoreWorkingCell(context)
    ElMessage.error('草稿批次未准备好，请重新加载后编辑')
    return Promise.resolve(false)
  }

  context.attemptedValue = newValue
  return enqueueDraftCellOperation(context, async (isLatest, state) => {
    const originalValue = context.originalRow?.model_values?.[modelId]?.[field]
    oldValue = draftBaseline(draftChanges.value.get(key), originalValue !== undefined ? originalValue : oldValue)

    try {
      const isValueEmpty = (v) => !v || v === '-' || v === 'N/A' || v === '未定义' || v === ''
      const changeType = isValueEmpty(oldValue) ? 'create' : 'update'

      const res = await (rowWriter || createDraft)({
        series_id: context.seriesId,
        batch_id: context.batchId,
        change_type: changeType,
        item_id: row.id,
        model_id: modelId,
        field_name: field,
        new_value: newValue,
        old_value: oldValue
      })

      const noDraft = res?.draft_id === null
      if (res?.draft_id === undefined || (noDraft && !Object.hasOwn(res, 'current_value'))) {
        throw new Error('保存响应缺少草稿或当前值')
      }
      state.serverHasDraft = !noDraft
      if (isDraftCellScopeCurrent(context)) {
        const previousType = draftChanges.value.get(key)?.changeType
        if (noDraft) {
          // 后端确认恢复了基线或配置未变化，不创建无 id 的草稿标记。
          context.action = (previousType || res.removed) ? 'undo' : 'unchanged'
          draftChanges.value.delete(key)
          if (context.originalRow?.model_values?.[modelId]) {
            context.originalRow.model_values[modelId][field] = res.current_value
          }
          const currentOriginalRow = originalDataMap.value.get(row.id)
          if (currentOriginalRow?.model_values?.[modelId]) {
            currentOriginalRow.model_values[modelId][field] = res.current_value
          }
        } else {
          draftChanges.value.set(key, { oldValue, newValue, draftId: res.draft_id, changeType })
        }
        Object.assign(draftStats, updateDraftStats(draftStats, previousType, noDraft ? null : changeType))
        reconcileCurrentDraftCell(context, noDraft ? res.current_value : newValue, isLatest)
      }
      return true
    } catch (error) {
      restoreWorkingCell(context, isLatest)
      if (rowWriter) return false
      console.error('保存草稿失败:', error)
      if (isLatest() && isFeedbackCellScopeCurrent(context)) ElMessage.error('保存失败: ' + (error.response?.data?.detail || '请重试'))
      return false
    }
  }, Boolean(rowWriter))
}

// 多文件上传处理（自定义 http-request）
const handleMultiFileUpload = async (options) => {
  const request = ++previewRequest
  previewLoading.value = true
  // Element Plus http-request 模式下，options.file 是包装对象，需要用 .raw 获取原始文件
  const rawFile = options.file.raw || options.file
  pendingFiles.push(rawFile)

  // 延迟处理，确保所有文件都已添加
  clearTimeout(processTimer)
  processTimer = setTimeout(async () => {
    if (pendingFiles.length === 0) return

    const validFiles = pendingFiles.filter(f => /\.xlsx?$/i.test(f.name))

    pendingFiles = []

    if (validFiles.length === 0) {
      if (request === previewRequest) {
        previewLoading.value = false
        ElMessage.warning('请选择 Excel 文件 (.xlsx, .xls)')
      }
      return
    }

    // 预览所有文件
    try {
      const formData = new FormData()
      for (const file of validFiles) formData.append('files', file)
      const batch = await previewImportBatch(formData)
      if (request !== previewRequest) return
      const allPreviewData = (batch.files || []).map(res => ({
        filename: res.filename, series: res.series || [], impact: res.impact,
        summary: { totalModels: res.summary?.total_models || 0, totalItems: res.summary?.total_items || 0,
          categories: res.summary?.categories || [], totalRows: res.total_rows || 0 }, raw: res
      }))
      if (allPreviewData.length !== validFiles.length) throw new Error('预览文件数量不一致，请重新选择文件')

      // 合并预览数据
      const nextPreviewData = {
        files: allPreviewData,
        impact: batch.impact,
        totalFiles: allPreviewData.length,
        totalModels: allPreviewData.reduce((sum, d) => sum + d.summary.totalModels, 0),
        totalItems: allPreviewData.reduce((sum, d) => sum + d.summary.totalItems, 0),
        allCategories: [...new Set(allPreviewData.flatMap(d => d.summary.categories))]
      }

      if (request !== previewRequest) return
      previewFiles.value = [...validFiles]
      previewData.value = nextPreviewData
      committedPreviewRequest = request
      previewDialogVisible.value = true
    } catch (error) {
      if (request !== previewRequest) return
      console.error('预览失败:', error)
      ElMessage.error('文件解析失败: ' + (error.response?.data?.detail || '未知错误'))
    } finally {
      if (request === previewRequest) previewLoading.value = false
    }
  }, 100)
}

// 确认导入（支持多文件）
const confirmImport = async () => {
  if (importing.value) return
  const request = committedPreviewRequest
  const files = [...previewFiles.value]
  const preview = previewData.value
  if (files.length === 0) return
  if (!preview || request !== previewRequest) {
    ElMessage.warning('预览已更新，请确认最新文件后再导入')
    return
  }

  importing.value = true
  importProgress.value = { current: 0, total: files.length }

  const results = []
  let hasError = false

  for (let i = 0; i < files.length; i++) {
    const file = files[i]
    importProgress.value.current = i + 1

    const formData = new FormData()
    formData.append('file', file)

    try {
      const res = await importExcel(formData)
      results.push({ filename: file.name, success: true, message: res.message })
    } catch (error) {
      console.error('导入失败:', error)
      results.push({ filename: file.name, success: false, message: error.response?.data?.detail || '导入失败' })
      hasError = true
    }
  }

  importing.value = false
  if (request === previewRequest && committedPreviewRequest === request && previewData.value === preview) {
    previewDialogVisible.value = false
  }

  // 显示导入结果
  const successCount = results.filter(r => r.success).length
  if (hasError) {
    const failedFiles = results.filter(r => !r.success).map(r => r.filename).join(', ')
    ElMessage.warning(`导入完成：成功 ${successCount} 个，失败 ${results.length - successCount} 个 (${failedFiles})`)
  } else {
    ElMessage.success(`${successCount} 个文件全部导入成功`)
  }

  // 重新加载数据（包含表格数据、草稿状态和枚举值）
  currentPage.value = 1  // 重置到第1页
  await loadSeries()
  await loadEnumValues()
}

// 导出Excel
const handleExport = async (mode) => {
  if (exporting.value || !configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  const modelIds = [...new Set(selectedModels.value)].filter(
    id => selectedSeries.value.includes(allModelsMap.value.get(id)?.seriesId)
  )
  if (!modelIds.length) {
    ElMessage.warning('请先选择要导出的机型')
    return
  }

  const filtered = mode === 'filtered'
  const fields = filtered ? [...visibleConfigFields.value] : []
  const itemFields = filtered
    ? ['rd_name', 'v_code', 'ipn', 'zh_desc', 'en_desc'].filter(field => visibleColumns[field])
    : []
  const itemIds = filtered ? new Set(filteredTableData.value.map(row => row.id).filter(id => id != null)) : new Set()
  if (filtered && (!itemIds.size || !fields.length)) {
    ElMessage.warning('当前筛选视图没有数据可导出')
    return
  }
  const seriesIds = [...new Set(modelIds.map(id => allModelsMap.value.get(id).seriesId))]
  const batches = filtered ? [...draftBatchMap.value].filter(([id]) => seriesIds.includes(id)) : []

  exporting.value = true
  try {
    await waitForDraftSaves()
    if (batches.some(([id, batch]) => draftBatchMap.value.get(id) !== batch)) {
      ElMessage.warning('草稿范围已变化，请重新导出')
      return
    }
    const { blob, filename, unmatchedRows, skippedModelCount, skippedModelIds } = filtered
      ? await exportFilteredExcel(seriesIds, modelIds, itemIds, fields, itemFields)
      : await exportOriginalExcel(modelIds)
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', filename)
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    window.URL.revokeObjectURL(url)

    const notices = []
    if (skippedModelCount) {
      const names = skippedModelIds.map(id => {
        const model = allModelsMap.value.get(id)
        return model?.displayName || model?.name || `ID ${id}`
      })
      const suffix = skippedModelCount > names.length ? ` 等 ${skippedModelCount} 个机型` : ''
      notices.push(`已导出 ${modelIds.length - skippedModelCount} 个机型，跳过未匹配原表的 ${names.join('、')}${suffix}`)
    }
    if (unmatchedRows) notices.push(`原工作簿中有 ${unmatchedRows} 行未匹配到系统配置，已保留原值`)
    if (notices.length) ElMessage.warning(notices.join('。'))
    else ElMessage.success('导出成功')
  } catch (error) {
    const data = error.response?.data
    let message = '导出失败'
    if (data instanceof Blob && data.type.includes('json')) {
      const detail = await data.text().then(JSON.parse).catch(() => null)
      if (typeof detail?.detail === 'string') message = detail.detail
    }
    ElMessage.error(message)
  } finally {
    exporting.value = false
  }
}

const exportFilteredExcel = async (seriesIds, modelIds, itemIds, fields, itemFields) => {
  const models = new Set(modelIds)
  const draftChangesInView = {}
  const deletedItems = {}
  const newItems = {}

  for (const [key, { oldValue, newValue, changeType }] of draftChanges.value) {
    const [itemId, modelId, ...field] = key.split('_')
    if (itemIds.has(Number(itemId)) && models.has(Number(modelId)) && fields.includes(field.join('_'))) {
      draftChangesInView[key] = { oldValue, newValue, changeType }
    }
  }
  for (const [itemId, deletedModels] of deletedItemModelMap.value) {
    if (!itemIds.has(itemId)) continue
    for (const modelId of deletedModels) {
      if (!models.has(modelId)) continue
      const key = `${itemId}_${modelId}`
      deletedItems[key] = draftDeleteValues.value.get(key) ?? {}
    }
  }
  for (const [itemId, addedModels] of newItemModelMap.value) {
    if (!itemIds.has(itemId)) continue
    for (const modelId of addedModels) {
      if (models.has(modelId)) newItems[`${itemId}_${modelId}`] = true
    }
  }

  const blob = await exportExcel(seriesIds[0], {
    series_ids: seriesIds,
    item_ids: [...itemIds].join(','),
    model_ids: modelIds.join(','),
    visible_fields: fields.join(','),
    visible_item_fields: itemFields,
    draft_changes: JSON.stringify(draftChangesInView),
    deleted_items: JSON.stringify(deletedItems),
    new_items: JSON.stringify(newItems)
  })
  return { blob, filename: 'Export_SpecExcel_当前筛选结果.xlsx' }
}

// 批量修改
const handleBatchEdit = () => {
  if (batchEditSubmitting.value || !configReady.value || loading.value || configLoadError.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  batchEditForm.field = ''
  batchEditForm.value = ''
  batchEditForm.scope = 'selected'
  batchEditResult.value = null
  batchEditTargets.value = null
  batchEditDialogVisible.value = true
}

const confirmBatchEdit = async () => {
  if (batchEditSubmitting.value || !configReady.value || loading.value || configLoadError.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  const isBatchEditScopeCurrent = context => configReady.value && !loading.value && !configLoadError.value && !applyingModelGroup.value && isDraftCellContextCurrent(context)
  if (!batchEditTargets.value) {
    const { field, value, scope } = batchEditForm
    if (!field || !value) { ElMessage.warning('请选择修改字段和值'); return }
    const rows = [...(scope === 'selected' ? selectedRows.value : filteredTableData.value)]
    const models = [...selectedModels.value]
    if (!rows.length || !models.length) { ElMessage.warning('没有要修改的数据或机型'); return }
    batchEditTargets.value = rows.flatMap(row => models.map(modelId => ({
      row, modelId, field, newValue: value,
      context: captureDraftCellContext(row, modelId, field, `${row.id}_${modelId}_${field}`)
    })))
  }
  const targets = batchEditTargets.value
  if (targets.some(target => !isDraftCellContextCurrent(target.context))) {
    ElMessage.warning('批量修改范围已变化，请关闭弹窗并重新选择行后再试')
    return
  }
  batchEditSubmitting.value = true
  batchEditResult.value = null
  const result = { success: 0, failed: 0, unchanged: 0, missing: 0 }
  let scopeChanged = false
  try {
    for (let index = 0; index < targets.length; index++) {
      if (!isBatchEditScopeCurrent(targets[index].context)) {
        result.failed += targets.length - index
        scopeChanged = true
        break
      }
      const { row, modelId, field, newValue, context } = targets[index]
      if (!row.model_values[modelId]) { result.missing++; continue }
      const oldValue = row.model_values[modelId][field]
      if (!isValueChanged(oldValue, newValue)) { result.unchanged++; continue }
      row.model_values[modelId][field] = newValue
      try {
        if (await handleCellChange(row, modelId, field, newValue, oldValue, context)) result.success++
        else result.failed++
      } catch (error) { result.failed++; console.error('批量修改单元格失败:', error) }
      if (!isBatchEditScopeCurrent(context)) {
        result.failed += targets.length - index - 1
        scopeChanged = true
        break
      }
    }
    batchEditResult.value = result
    if (scopeChanged) ElMessage.warning('批量修改范围已变化，已停止写入旧范围；请关闭弹窗并重新选择行后再试')
    else if (result.failed) ElMessage.warning(`已保存 ${result.success} 处，${result.failed} 处失败；可重新确认修改以重试`)
    else ElMessage.success(`已保存 ${result.success} 处，跳过 ${result.unchanged + result.missing} 处`)
  } finally { batchEditSubmitting.value = false }
}

// 创建版本
const handleCreateVersion = () => {
  if (versionSubmitting.value || !configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  if (!selectedSeries.value.length) { ElMessage.warning('请先选择产品系列'); return }
  versionCreateScope.value = {
    targets: [...new Set(selectedSeries.value)].map(seriesId => ({
      seriesId, seriesName: seriesList.value.find(series => series.id === seriesId)?.name || `系列 ${seriesId}`
    })), form: null
  }
  versionResults.value = []
  versionForm.version_number = ''
  versionForm.version_name = ''
  versionForm.description = ''
  versionDialogVisible.value = true
}

const confirmCreateVersion = async () => {
  if (versionSubmitting.value || !versionCreateScope.value) return
  const scope = versionCreateScope.value
  const successfulIds = new Set(versionResults.value.filter(result => result.success).map(result => result.seriesId))
  const targets = scope.targets.filter(target => !successfulIds.has(target.seriesId))
  if (!targets.length) return
  scope.form ||= {
    version_number: versionForm.version_number || undefined,
    version_name: versionForm.version_name || undefined,
    description: versionForm.description || undefined
  }
  versionSubmitting.value = true
  try {
    await waitForDraftSaves()
    const outcomes = await Promise.all(targets.map(async target => {
      try {
        const version = await createVersion({ series_id: target.seriesId, ...scope.form })
        return { ...target, success: true, message: `已创建版本${version.version_number ? ' ' + version.version_number : ''}` }
      } catch (error) {
        return { ...target, success: false, message: error.response?.data?.detail || '连接失败，请重试' }
      }
    }))
    if (versionCreateScope.value !== scope) return
    const results = new Map(versionResults.value.map(result => [result.seriesId, result]))
    outcomes.forEach(result => results.set(result.seriesId, result))
    versionResults.value = scope.targets.map(target => results.get(target.seriesId))
    const successCount = versionResults.value.filter(result => result.success).length
    if (successCount === scope.targets.length) {
      ElMessage.success(`${successCount} 个系列版本创建成功，请前往“版本历史”页面查看`)
      versionDialogVisible.value = false
    } else {
      ElMessage.warning(`已创建 ${successCount} 个系列，${scope.targets.length - successCount} 个失败，请查看结果后重试`)
      if (!successCount) scope.form = null
    }
  } finally { versionSubmitting.value = false }
}

// 提交草稿
// 切换草稿筛选（使用共享 composable）
const toggleImportedModelFilter = () => {
  excludeImportedModels.value = !excludeImportedModels.value
  if (!draftFilterMode.value) _toggleDraftFilter('all')
  currentPage.value = 1
}
const toggleDraftFilter = (type) => {
  _toggleDraftFilter(type)
  if (!draftFilterMode.value) excludeImportedModels.value = false
  currentPage.value = 1
}
const clearDraftFilter = () => {
  excludeImportedModels.value = false
  _clearDraftFilter()
  currentPage.value = 1
}

// 切换差异筛选
const toggleDiffFilter = () => {
  showDiffOnly.value = !showDiffOnly.value
  currentPage.value = 1
}
const onDiffFilterChange = () => {
  currentPage.value = 1
}

// 批量完成研发状态 - 将所有未完成的研发状态设为"已完成"
const handleBatchCompleteRdStatus = async () => {
  if (rdCompleteSubmitting.value || !configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  if (draftBatchMap.value.size === 0) { ElMessage.warning('请先创建草稿批次'); return }
  const targets = buildShortcutTargets([...filteredTableData.value], [...selectedModels.value], ['rd_status'], () => '已完成')
    .filter(target => target.oldValue && !['已完成', 'N/A', '-'].includes(target.oldValue))
  if (!targets.length) { ElMessage.info('当前筛选结果没有未完成的研发状态'); return }
  const rowCount = new Set(targets.map(target => target.row.id)).size
  const modelCount = new Set(targets.map(target => target.modelId)).size
  rdCompleteSubmitting.value = true
  try {
    await ElMessageBox.confirm(
      `将当前筛选结果（包含其他页）的 ${rowCount} 行 × ${modelCount} 个机型中 ${targets.length} 处研发状态设为“已完成”。不包含筛选外行，此操作仅创建草稿变更。`,
      '确认一键完成范围', { confirmButtonText: '确认', cancelButtonText: '取消', type: 'warning' }
    )
    const { result } = await saveShortcutTargets(targets)
    if (result.failed || result.stale) ElMessage.warning(formatShortcutSaveWarning(result))
    else ElMessage.success(`已完成 ${result.success} 处研发状态，跳过值未变化 ${result.unchanged} 处`)
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') { console.error('批量完成研发状态失败:', error); ElMessage.error('操作未完成，请重试') }
  } finally { rdCompleteSubmitting.value = false }
}

// 显示右键菜单
const isContextMenuTargetCurrent = target => Boolean(target) && configReady.value &&
  !loading.value && !applyingModelGroup.value && !reviewInteractionLocked.value &&
  currentPage.value === target.page && pageSize.value === target.pageSize &&
  selectedModels.value.length === target.modelIds.length && target.modelIds.every((id, index) => id === selectedModels.value[index]) &&
  selectedSeries.value.length === target.seriesIds.length && target.seriesIds.every((id, index) => id === selectedSeries.value[index]) &&
  visibleConfigFields.value.length === target.visibleFields.length && target.visibleFields.every((field, index) => field === visibleConfigFields.value[index]) &&
  selectedModels.value.includes(target.modelId) && visibleConfigFields.value.includes(target.field) &&
  paginatedTableData.value.includes(target.row) && isDraftCellContextCurrent(target.context) &&
  target.rowTargets.every(cell => isDraftCellScopeCurrent(cell.context) && !hasPendingDraftCellOperation(cell.row, cell.modelId, cell.field))
const handleContextMenuOutside = event => {
  if (!contextMenuRef.value?.contains(event.target)) hideContextMenu()
}
const handleContextMenuEscape = event => {
  if (event.key !== 'Escape') return
  event.preventDefault()
  hideContextMenu()
}
const handleContextMenuScroll = event => {
  // 菜单自己的滚动用于访问小视口中的全部操作。
  if (contextMenuRef.value?.contains(event.target)) return
  hideContextMenu()
}
const detachContextMenuEvents = () => {
  document.removeEventListener('pointerdown', handleContextMenuOutside, true)
  document.removeEventListener('keydown', handleContextMenuEscape, true)
  window.removeEventListener('scroll', handleContextMenuScroll, true)
  window.removeEventListener('resize', hideContextMenu)
}
const showContextMenu = (event, row, modelId, field) => {
  hideContextMenu()
  if (!configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value ||
      !paginatedTableData.value.includes(row) || !selectedModels.value.includes(modelId) ||
      !visibleConfigFields.value.includes(field) || !row.model_values[modelId]) return false
  const modelIds = [...selectedModels.value]
  const visibleRows = new Map(paginatedTableData.value.map(item => [item.id, item]))
  const fields = ['final_config', 'current_config', 'selection_config', 'rd_status']
  if (modelIds.some(id => fields.some(name => hasPendingDraftCellOperation(row, id, name)))) {
    ElMessage.info('该行配置正在保存，请完成后重试')
    return false
  }
  const target = {
    row, modelId, field, modelIds, seriesIds: [...selectedSeries.value], visibleFields: [...visibleConfigFields.value],
    page: currentPage.value, pageSize: pageSize.value,
    context: captureDraftCellContext(row, modelId, field, `${row.id}_${modelId}_${field}`),
    sourceValues: { ...row.model_values[modelId] },
    rowTargets: buildShortcutTargets([row], modelIds, fields, () => null),
    selectedTargets: selectedCells.value.flatMap(cell => {
      const item = visibleRows.get(cell.rowId)
      if (!item || !modelIds.includes(cell.modelId) || !visibleConfigFields.value.includes(cell.field)) return []
      return buildShortcutTargets([item], [cell.modelId], [cell.field], () => null)
    })
  }
  if (!isContextMenuTargetCurrent(target)) return false
  cancelEditSession()
  const request = contextMenu.request
  Object.assign(contextMenu, { row, modelId, field, scope: target, visible: true, positioned: false })
  const scope = contextMenu.scope
  document.addEventListener('pointerdown', handleContextMenuOutside, true)
  document.addEventListener('keydown', handleContextMenuEscape, true)
  window.addEventListener('scroll', handleContextMenuScroll, true)
  window.addEventListener('resize', hideContextMenu)
  nextTick(() => {
    if (request !== contextMenu.request || contextMenu.scope !== scope || !contextMenu.visible || !isContextMenuTargetCurrent(scope)) return
    const menu = contextMenuRef.value
    if (!menu) { hideContextMenu(); return }
    const rect = menu.getBoundingClientRect()
    const gap = 8
    contextMenu.x = Math.max(gap, Math.min(event.clientX, window.innerWidth - rect.width - gap))
    contextMenu.y = Math.max(gap, Math.min(event.clientY, window.innerHeight - rect.height - gap))
    contextMenu.positioned = true
  })
  return true
}

// 隐藏右键菜单并失效所有延迟回调与目标。
const hideContextMenu = () => {
  contextMenu.visible = false
  contextMenu.request++
  contextMenu.scope = null
  contextMenu.row = null
  contextMenu.modelId = null
  contextMenu.field = null
  contextMenu.positioned = false
  detachContextMenuEvents()
}
const takeContextMenuTarget = () => {
  const target = contextMenu.scope
  const current = contextMenu.visible && isContextMenuTargetCurrent(target)
  hideContextMenu()
  return current ? target : null
}

// 处理应用到所有机型
const buildShortcutTargets = (rows, modelIds, fields, getNewValue) => rows.flatMap(row => modelIds.flatMap(modelId => {
  if (!row.model_values[modelId]) return []
  return fields.map(field => ({
    row, modelId, field, oldValue: row.model_values[modelId][field],
    newValue: getNewValue(row, modelId, field),
    context: captureDraftCellContext(row, modelId, field, `${row.id}_${modelId}_${field}`)
  }))
}))
const isShortcutSaveScopeCurrent = context => configReady.value && !loading.value &&
  !configLoadError.value && !applyingModelGroup.value && isDraftCellScopeCurrent(context)
const formatShortcutSaveWarning = (result, successLabel = '已保存') => {
  const counts = `${successLabel} ${result.success} 处；失败 ${result.failed} 处。`
  return result.stale
    ? `${counts} 配置加载状态或操作范围已变化，请重新加载并核对已保存结果，再选择目标。`
    : counts
}
const saveShortcutTargets = async targets => {
  const result = { success: 0, failed: 0, unchanged: 0, stale: 0 }
  const retryTargets = []
  for (const target of targets) {
    const { row, modelId, field, newValue, context } = target
    if (!isShortcutSaveScopeCurrent(context)) { result.stale++; break }
    const oldValue = row.model_values[modelId][field]
    if (!isValueChanged(oldValue, newValue)) { result.unchanged++; continue }
    row.model_values[modelId][field] = newValue
    try {
      if (await handleCellChange(row, modelId, field, newValue, oldValue, context)) result.success++
      else { result.failed++; retryTargets.push(target) }
    } catch (error) { result.failed++; retryTargets.push(target); console.error('保存快捷操作失败:', error) }
    if (!isShortcutSaveScopeCurrent(context)) { result.stale++; break }
  }
  return { result, retryTargets }
}
const saveAppliedRow = async targets => {
  const changed = targets.filter(({ row, modelId, field, newValue }) =>
    isValueChanged(row.model_values[modelId][field], newValue))
  // 单机型保留逐字段确认逻辑，多机型按冻结的批次分组。
  if (new Set(changed.map(target => target.modelId)).size < 2) return saveShortcutTargets(targets)

  const result = { success: 0, failed: 0, unchanged: targets.length - changed.length, stale: 0 }
  const retryTargets = []
  const batches = new Map()
  for (const target of changed) {
    const { batchId } = target.context
    if (!batches.has(batchId)) batches.set(batchId, [])
    batches.get(batchId).push(target)
  }
  const current = () => targets.every(target => isShortcutSaveScopeCurrent(target.context))
  for (const batch of batches.values()) {
    for (let offset = 0; offset < batch.length; offset += 512) {
      if (!current()) return { result: { ...result, stale: 1 }, retryTargets }
      const cells = batch.slice(offset, offset + 512)
      const write = createRowDraftWriter(createDraftRow)
      const operations = cells.map(({ row, modelId, field, newValue, context }) =>
        handleCellChange(row, modelId, field, newValue, row.model_values[modelId][field], context, write))
      refreshSaveFeedback()
      const outcomes = await Promise.allSettled(operations)
      refreshSaveFeedback()
      outcomes.forEach((outcome, index) => {
        if (outcome.status === 'fulfilled' && outcome.value) result.success++
        else { result.failed++; retryTargets.push(cells[index]) }
      })
    }
  }
  if (!current()) result.stale = 1
  return { result, retryTargets }
}
const handleApplyToAllModels = scope => {
  const target = takeContextMenuTarget()
  if (!target || applyToAllDialog.saving) return
  if (scope === 'row' && target.modelIds.length < 2) { ElMessage.warning('整行应用需要至少选择 2 个机型'); return }
  const { row, modelId, field, sourceValues } = target
  const value = sourceValues[field]
  const fields = scope === 'field' ? [field] : ['final_config', 'current_config', 'selection_config', 'rd_status']
  const modelIds = target.modelIds.filter(id => scope === 'field' || id !== modelId)
  const fieldNames = { final_config: '最终配置', current_config: '当前配置', selection_config: '选型类别', rd_status: '研发状态' }
  Object.assign(applyToAllDialog, {
    row, modelId, field, scope, value, modelIds,
    fieldName: scope === 'field' ? fieldNames[field] : `${fieldNames[field]} 等4个字段`,
    targets: target.rowTargets.filter(cell => modelIds.includes(cell.modelId) && fields.includes(cell.field))
      .map(cell => ({ ...cell, newValue: scope === 'field' ? value : sourceValues[cell.field] })),
    retryTargets: null, result: null, request: applyToAllDialog.request + 1, visible: true
  })
}
const confirmApplyToAll = async () => {
  if (applyToAllDialog.saving || !configReady.value || loading.value || configLoadError.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  const request = applyToAllDialog.request
  const targets = [...(applyToAllDialog.retryTargets || applyToAllDialog.targets)]
  if (!targets.length) { ElMessage.info('没有可应用的目标配置'); return }
  applyToAllDialog.saving = true
  try {
    const { result, retryTargets } = await saveAppliedRow(targets)
    if (request !== applyToAllDialog.request) return
    applyToAllDialog.result = result
    applyToAllDialog.retryTargets = retryTargets
    if (result.failed || result.stale) ElMessage.warning(formatShortcutSaveWarning(result))
    else { ElMessage.success(`已应用 ${result.success} 处，跳过值未变化 ${result.unchanged} 处`); applyToAllDialog.visible = false }
  } finally { if (request === applyToAllDialog.request) applyToAllDialog.saving = false }
}

// 当前值应用到该行所有字段（仅当前机型）
const handleApplyValueToAllFields = async () => {
  const target = takeContextMenuTarget()
  if (!target) return
  const value = target.sourceValues[target.field]
  if (!value) { ElMessage.warning('当前单元格为空，无法应用'); return }
  const targets = target.rowTargets.filter(cell => cell.modelId === target.modelId && cell.field !== target.field)
    .map(cell => ({ ...cell, newValue: value }))
  const { result } = await saveShortcutTargets(targets)
  if (result.failed || result.stale) ElMessage.warning(formatShortcutSaveWarning(result))
  else if (result.success) ElMessage.success(`已将值应用到该机型其他 ${result.success} 个字段`)
  else ElMessage.info('其他字段已经是相同值')
}

// 处理清空单元格
const handleClearCell = async () => {
  const target = takeContextMenuTarget()
  if (!target) return
  const { row, modelId, field, context } = target
  const oldValue = row.model_values[modelId]?.[field]
  if (!oldValue) return
  try {
    row.model_values[modelId][field] = null
    if (await handleCellChange(row, modelId, field, null, oldValue, context)) ElMessage.success('已清空')
  } catch (error) {
    console.error('清空失败:', error)
    ElMessage.error('清空失败')
  }
}

// 处理复制整行配置
const handleCopyRowConfig = () => {
  const target = takeContextMenuTarget()
  if (!target || pasteRowDialog.saving) return

  // 复制菜单打开时确定的机型范围。
  const row = target.row
  const config = {}

  for (const modelId of target.modelIds) {
    if (row.model_values[modelId]) {
      config[modelId] = {
        final_config: row.model_values[modelId].final_config,
        current_config: row.model_values[modelId].current_config,
        selection_config: row.model_values[modelId].selection_config,
        rd_status: row.model_values[modelId].rd_status
      }
    }
  }

  copiedRowConfig.value = {
    sourceRowId: row.id,
    sourceRowName: row.rd_name || row.ipn,
    config: config
  }

  // 显示粘贴对话框
  Object.assign(pasteRowDialog, {
    sourceRow: row, targetRowId: null, modelIds: [...target.modelIds], clipboard: copiedRowConfig.value,
    targets: [], retryTargets: null, result: null, request: pasteRowDialog.request + 1, visible: true
  })
}

// 查看该行差异
const handleViewRowDiff = () => {
  const target = takeContextMenuTarget()
  if (!target) return
  rowDiffDialog.row = target.row
  rowDiffDialog.visible = true
}

// 获取行差异对比数据
const getRowDiffData = (row) => {
  if (!row || !row.model_values) return []

  const data = []
  const fieldValues = {
    final_config: [],
    current_config: [],
    selection_config: [],
    rd_status: []
  }

  // 收集所有值
  for (const modelId of selectedModels.value) {
    const values = row.model_values[modelId]
    if (values) {
      const modelName = getModelName(modelId)
      data.push({
        modelId,
        modelName,
        final_config: values.final_config,
        current_config: values.current_config,
        selection_config: values.selection_config,
        rd_status: values.rd_status
      })

      // 收集各字段的值
      fieldValues.final_config.push(values.final_config)
      fieldValues.current_config.push(values.current_config)
      fieldValues.selection_config.push(values.selection_config)
      fieldValues.rd_status.push(values.rd_status)
    }
  }

  // 判断每个字段是否有差异
  const hasDiff = (values) => {
    const normalized = values.map(v => v || '-')
    return !normalized.every(v => v === normalized[0])
  }

  const isDiffFinal = hasDiff(fieldValues.final_config)
  const isDiffCurrent = hasDiff(fieldValues.current_config)
  const isDiffSelection = hasDiff(fieldValues.selection_config)
  const isDiffRd = hasDiff(fieldValues.rd_status)

  // 标记差异
  return data.map(item => ({
    ...item,
    isDiffFinal,
    isDiffCurrent,
    isDiffSelection,
    isDiffRd
  }))
}

// 确认粘贴整行配置
const confirmPasteRowConfig = async () => {
  if (pasteRowDialog.saving || !configReady.value || loading.value || configLoadError.value || applyingModelGroup.value || reviewInteractionLocked.value) return
  const request = pasteRowDialog.request
  const clipboard = pasteRowDialog.clipboard
  if (!pasteRowDialog.targetRowId || !clipboard) { ElMessage.warning('请选择目标行'); return }
  if (!pasteRowDialog.retryTargets) {
    const targetRow = tableData.value.find(row => row.id === pasteRowDialog.targetRowId)
    if (!targetRow) { ElMessage.error('目标行不在当前范围，请重新选择'); return }
    const modelIds = [...pasteRowDialog.modelIds].filter(id => clipboard.config[id])
    const fields = ['final_config', 'current_config', 'selection_config', 'rd_status']
    pasteRowDialog.targets = buildShortcutTargets([targetRow], modelIds, fields, (_, modelId, field) => clipboard.config[modelId][field])
  }
  const targets = [...(pasteRowDialog.retryTargets || pasteRowDialog.targets)]
  if (!targets.length) { ElMessage.info('目标行没有对应的机型配置'); return }
  pasteRowDialog.saving = true
  try {
    const { result, retryTargets } = await saveShortcutTargets(targets)
    if (request !== pasteRowDialog.request || clipboard !== pasteRowDialog.clipboard) return
    pasteRowDialog.result = result
    pasteRowDialog.retryTargets = retryTargets
    if (result.failed || result.stale) ElMessage.warning(formatShortcutSaveWarning(result, '已粘贴'))
    else {
      ElMessage.success(`已粘贴 ${result.success} 处，跳过值未变化 ${result.unchanged} 处`)
      pasteRowDialog.visible = false
      if (copiedRowConfig.value === clipboard) copiedRowConfig.value = null
    }
  } finally { if (request === pasteRowDialog.request) pasteRowDialog.saving = false }
}

const fieldLabels = { final_config: '最终配置', current_config: '当前配置', selection_config: '选型类别', rd_status: '研发状态', rd_name: '研发名称', v_code: 'V代码', ipn: 'IPN号', zh_desc: '中文描述', en_desc: '英文描述', category: '分类', row_index: '排序位置' }
const formatSubmissionValue = (draft, side) => {
  if (draft.field_name) return draft[`${side}_value`] || '-'
  const values = draft[`${side}_values`]
  if (!values) return '配置值未提供，请刷新范围'
  return ['final_config', 'current_config', 'selection_config', 'rd_status']
    .map(field => `${fieldLabels[field]}：${values[field] || '-'}`).join('；')
}
const captureVisibleSubmissionScope = () => ({
  itemIds: new Set(paginatedTableData.value.map(row => row.id)),
  modelIds: new Set(selectedModels.value), fields: new Set(visibleConfigFields.value)
})
const describeSubmission = (review, visible) => ({
  ...review,
  hidden_changes: review.drafts.filter(draft => !visible.itemIds.has(draft.item_id) ||
    (draft.model_id != null && !visible.modelIds.has(draft.model_id)) ||
    (draft.field_name ? !visible.fields.has(draft.field_name) : ['final_config', 'current_config', 'selection_config', 'rd_status'].some(field => !visible.fields.has(field)))).length
})
const waitForDraftSaves = async () => {
  await Promise.all(Array.from(draftCellOperations.values(), state => state.tail))
}
const handleSubmitDraft = async (itemIds = null, modelIds = null) => {
  if (discardSubmitting.value || submitSubmitting.value || submitPreviewLoading.value || batchSubmitDialog.visible) return
  submitForm.version_number = ''; submitForm.description = ''
  submitForm.item_ids = itemIds == null ? null : new Set(itemIds)
  submitForm.model_ids = modelIds == null ? null : new Set(modelIds)
  const params = {}
  if (itemIds != null) params.item_ids = Array.from(itemIds)
  if (modelIds != null) params.model_ids = Array.from(modelIds)
  submitScope.value = { entries: Array.from(draftBatchMap.value.entries()), params, visible: captureVisibleSubmissionScope() }
  submitResults.value = []
  submitDialogVisible.value = true
  await refreshSubmitPreview()
}
const refreshSubmitPreview = async () => {
  if (submitSubmitting.value || !submitScope.value) return
  const request = ++submitPreviewRequest
  const scope = submitScope.value
  submitPreviews.value = []; submitPreviewError.value = ''; submitPreviewLoading.value = true
  try {
    await waitForDraftSaves()
    const reviews = await Promise.all(scope.entries.map(async ([, batchId]) =>
      describeSubmission(await previewDraftSubmission(batchId, scope.params), scope.visible)))
    if (request !== submitPreviewRequest || scope !== submitScope.value) return
    submitPreviews.value = reviews
  } catch (error) {
    if (request === submitPreviewRequest) submitPreviewError.value = '无法核验提交范围：' + (error.response?.data?.detail || '请检查连接后刷新范围')
  } finally { if (request === submitPreviewRequest) submitPreviewLoading.value = false }
}
const confirmSubmitDraft = async () => {
  if (submitSubmitting.value || submitPreviewLoading.value || submitPreviewError.value || !submitScope.value) return
  const reviews = submitPreviews.value.filter(review => review.total_changes > 0)
  if (!reviews.length) { ElMessage.info('当前范围没有要提交的变更'); return }
  const params = { ...submitScope.value.params, version_number: submitForm.version_number || undefined, description: submitForm.description || undefined }
  submitSubmitting.value = true
  submitResults.value = []
  try {
    const outcomes = await Promise.all(reviews.map(async review => {
      try {
        const res = await submitDraftBatch(review.batch_id, { ...params, expected_signature: review.signature })
        return { seriesName: review.series_name, success: true, message: `已发布 ${res.changes ?? review.total_changes} 条变更` }
      } catch (error) {
        return { seriesName: review.series_name, success: false, message: error.response?.data?.detail || '连接失败，请重试' }
      }
    }))
    submitResults.value = outcomes
    const succeeded = outcomes.filter(outcome => outcome.success).length
    if (succeeded) {
      ElMessage.success(`成功发布 ${succeeded} 个系列`)
      await loadData(); await initDraft()
    }
    if (outcomes.every(outcome => outcome.success)) submitDialogVisible.value = false
    else {
      submitPreviewError.value = '部分系列未发布，请核对结果并刷新范围后重试。已成功发布的系列不会重复提交。'
      ElMessage.warning(submitPreviewError.value)
      submitScope.value = { ...submitScope.value, entries: Array.from(draftBatchMap.value.entries()) }
    }
  } finally { submitSubmitting.value = false }
}

// 提交选中机型
const handleSubmitModel = () => {
  if (selectedDraftModelIds.value.size === 0) {
    ElMessage.warning('请先选择要提交的机型')
    return
  }
  handleSubmitDraft(null, selectedDraftModelIds.value)
}

// 切换草稿项选中状态
const toggleDraftItem = (itemId, checked) => {
  const newSet = new Set(selectedDraftItemIds.value)
  if (checked) {
    newSet.add(itemId)
  } else {
    newSet.delete(itemId)
  }
  selectedDraftItemIds.value = newSet
}

// 全选/取消全选
const toggleSelectAll = (checked) => {
  if (checked) {
    selectedDraftItemIds.value = new Set(draftItems.value.map(i => i.itemId))
  } else {
    selectedDraftItemIds.value = new Set()
  }
}

// 切换机型筛选状态
const toggleDraftModel = (modelId) => {
  const newSet = new Set(selectedDraftModelIds.value)
  if (newSet.has(modelId)) {
    newSet.delete(modelId)
  } else {
    newSet.add(modelId)
  }
  selectedDraftModelIds.value = newSet
}

// 废弃草稿（核验所选系列的全部草稿，与页面筛选无关）
const runDraftDiscard = async (retryScope = null) => {
  if (discardSubmitting.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value ||
      (!retryScope && !configReady.value)) return
  const scope = retryScope || {
    targets: [...new Set(selectedSeries.value)].map(seriesId => ({
      seriesId, seriesName: seriesList.value.find(series => series.id === seriesId)?.name || `系列 ${seriesId}`
    })),
    batchIds: new Map()
  }
  if (!scope.targets.length) { ElMessage.info('请先选择系列'); return }
  const previous = retryScope ? [...batchSubmitResultDialog.results] : []
  discardSubmitting.value = true
  batchSubmitResultDialog.action = 'discard'
  batchSubmitResultDialog.scope = scope
  batchSubmitResultDialog.error = ''
  if (!retryScope) batchSubmitResultDialog.results = []
  const retained = new Map(previous.filter(result => result.success).map(result => [result.seriesId, result]))
  const setResults = rows => {
    const bySeries = new Map([...retained, ...rows.map(row => [row.seriesId, row])])
    batchSubmitResultDialog.results = scope.targets.flatMap(target => bySeries.has(target.seriesId) ? [bySeries.get(target.seriesId)] : [])
    batchSubmitResultDialog.visible = true
  }
  const refreshDiscardData = async () => {
    try {
      // Reload the catalog first so withdrawn models drop out of both the picker and the grid.
      if (!await loadModels()) throw new Error('机型和配置加载失败')
      batchSubmitResultDialog.error = ''
    } catch (error) {
      batchSubmitResultDialog.error = '撤销结果已保留，但配置刷新失败，请重试刷新。'
      ElMessage.error(batchSubmitResultDialog.error)
    }
  }
  try {
    await waitForDraftSaves()
    const remaining = scope.targets.filter(target => !retained.has(target.seriesId))
    if (!remaining.length) { await refreshDiscardData(); return }
    const reviews = await Promise.all(remaining.map(async target => {
      try {
        const response = await getCurrentDraftBatch(target.seriesId)
        if (response?.exists === false) return { ...target, success: true, skipped: true, changes: 0, message: '无草稿' }
        const batch = response?.batch
        if (response?.exists !== true || typeof batch?.id !== 'string' || !batch.id ||
            batch.series_id !== target.seriesId || batch.status !== 'draft' ||
            !Number.isFinite(batch.total_count) || batch.total_count < 0) throw new Error('草稿批次信息不完整')
        if (batch.total_count === 0 && !(batch.imported_model_count > 0)) return { ...target, success: true, skipped: true, changes: 0, message: '无变更' }
        const previousBatchId = scope.batchIds.get(target.seriesId)
        if (previousBatchId && previousBatchId !== batch.id) throw new Error('草稿批次已变化，请关闭结果后重新核验')
        scope.batchIds.set(target.seriesId, batch.id)
        return { ...target, batchId: batch.id, changes: batch.total_count, success: false, ready: true, message: '已核验，尚未撤销' }
      } catch (error) {
        return { ...target, success: false, message: '核验失败：' + (error.response?.data?.detail || error.message || '无法连接服务器，请重试') }
      }
    }))
    if (reviews.some(review => !review.success && !review.ready)) {
      batchSubmitResultDialog.error = '无法核验完整撤销范围，本次未撤销任何草稿，请重试核验。'
      setResults(reviews.map(review => review.ready ? { ...review, message: '未执行：其他系列核验失败' } : review))
      ElMessage.error(batchSubmitResultDialog.error)
      return
    }
    const targets = reviews.filter(review => review.ready)
    if (!targets.length) {
      setResults(reviews)
      ElMessage.info('所选系列无可撤销草稿')
      if (retryScope) await refreshDiscardData()
      return
    }
    await ElMessageBox.confirm(
      `确认撤销以下系列的全部草稿？包含筛选之外的行、其他页、未选机型和隐藏字段，数据将回滚到最近一次提交版本。本批导入新增且未发布、未被引用的机型也将移除。\n${targets.map(target => `${target.seriesName}（${target.changes}条变更记录）`).join('、')}`,
      '撤销草稿', { confirmButtonText: '确认撤销', cancelButtonText: '取消', type: 'warning' }
    )
    let results
    try {
      const response = await batchDiscardDrafts({ batch_ids: targets.map(target => target.batchId) })
      const entries = Array.isArray(response?.results) ? response.results : []
      results = reviews.map(review => {
        if (!review.ready) return review
        const matches = entries.filter(entry => entry.batch_id === review.batchId)
        const result = matches.length === 1 ? matches[0] : null
        const success = result?.success === true && result.series_id === review.seriesId
        return { ...review, success, ready: false,
          message: result?.success === true && !success ? '撤销结果未确认：系列信息不匹配，请重新核验'
            : result ? (result.message || (success ? '已撤销' : '撤销结果未确认，请重新核验')) : '服务器未返回该系列结果，请重新核验' }
      })
    } catch (error) {
      results = reviews.map(review => review.ready ? { ...review, ready: false, success: false,
        message: '撤销结果未确认，请重新核验：' + (error.response?.data?.detail || error.message || '连接失败') } : review)
    }
    setResults(results)
    const successCount = results.filter(result => result.success && !result.skipped).length
    const failedCount = results.filter(result => !result.success).length
    if (failedCount) ElMessage.warning(`撤销完成：成功 ${successCount} 个系列，失败 ${failedCount} 个系列，请核对结果后重试`)
    else ElMessage.success(`已撤销 ${successCount} 个系列的草稿`)
    await refreshDiscardData()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      batchSubmitResultDialog.error = '撤销草稿失败，请重新核验后重试。'
      setResults(previous)
      ElMessage.error(batchSubmitResultDialog.error)
    }
  } finally {
    discardSubmitting.value = false
  }
}
const handleDiscardDraft = () => runDraftDiscard()
const retryDiscardDrafts = () => runDraftDiscard(batchSubmitResultDialog.scope)

// 批量操作处理入口
const handleBatchOperation = async (command) => {
  if (command === 'batchDiscard') {
    await handleBatchDiscardDrafts()
  } else if (command === 'batchSubmit') {
    await handleOpenBatchSubmit()
  }
}

// 批量撤销复用同一范围核验与结果处理
const handleBatchDiscardDrafts = () => runDraftDiscard()

// 打开批量提交对话框
const handleOpenBatchSubmit = async () => {
  if (discardSubmitting.value || batchSubmitSubmitting.value || batchSubmitDialog.loading || submitDialogVisible.value) return
  batchSubmitDialog.scope = { seriesIds: [...selectedSeries.value], visible: captureVisibleSubmissionScope() }
  batchSubmitDialog.versionNumber = ''; batchSubmitDialog.description = ''
  batchSubmitDialog.visible = true
  await refreshBatchSubmitPreview()
}
const refreshBatchSubmitPreview = async () => {
  if (batchSubmitSubmitting.value || !batchSubmitDialog.scope) return
  const request = ++batchSubmitPreviewRequest
  const scope = batchSubmitDialog.scope
  batchSubmitDialog.loading = true; batchSubmitDialog.error = ''; batchSubmitDialog.availableBatches = []; batchSubmitDialog.selectedBatchIds = []
  try {
    await waitForDraftSaves()
    const reviews = await Promise.all(scope.seriesIds.map(async seriesId => {
      const res = await getCurrentDraftBatch(seriesId)
      if (!res.exists) return null
      return describeSubmission(await previewDraftSubmission(res.batch.id, {}), scope.visible)
    }))
    if (request !== batchSubmitPreviewRequest || scope !== batchSubmitDialog.scope) return
    batchSubmitDialog.availableBatches = reviews.filter(review => review && review.total_changes > 0)
    batchSubmitDialog.selectedBatchIds = batchSubmitDialog.availableBatches.map(review => review.batch_id)
    if (!batchSubmitDialog.availableBatches.length) ElMessage.info('所选系列没有可提交的草稿')
  } catch (error) {
    if (request === batchSubmitPreviewRequest) batchSubmitDialog.error = '无法核验提交范围：' + (error.response?.data?.detail || '请检查连接后刷新范围')
  } finally { if (request === batchSubmitPreviewRequest) batchSubmitDialog.loading = false }
}
const toggleSubmitAllBatches = checked => {
  batchSubmitDialog.selectedBatchIds = checked ? batchSubmitDialog.availableBatches.map(review => review.batch_id) : []
}
const toggleSubmitBatch = (batchId, checked) => {
  batchSubmitDialog.selectedBatchIds = checked
    ? Array.from(new Set([...batchSubmitDialog.selectedBatchIds, batchId]))
    : batchSubmitDialog.selectedBatchIds.filter(id => id !== batchId)
}
const returnToBatchSubmit = async () => {
  if (batchSubmitSubmitting.value || batchSubmitResultDialog.action !== 'submit' || !batchSubmitResultDialog.scope?.seriesIds.length) return
  batchSubmitDialog.scope = batchSubmitResultDialog.scope
  batchSubmitResultDialog.visible = false
  batchSubmitDialog.visible = true
  await refreshBatchSubmitPreview()
}
const confirmBatchSubmit = async () => {
  if (batchSubmitSubmitting.value || batchSubmitDialog.loading || batchSubmitDialog.error || batchVersionCheck.pending || batchVersionCheck.error) return
  const reviews = batchSubmitDialog.availableBatches.filter(review => batchSubmitDialog.selectedBatchIds.includes(review.batch_id))
  if (!reviews.length) { ElMessage.warning('请至少选择一个系列'); return }
  const params = {
    batch_ids: reviews.map(review => review.batch_id),
    expected_signatures: Object.fromEntries(reviews.map(review => [review.batch_id, review.signature])),
    version_number: batchSubmitDialog.versionNumber || undefined, description: batchSubmitDialog.description || undefined
  }
  batchSubmitSubmitting.value = true
  try {
    const res = await batchSubmitDrafts(params)
    const outcomes = new Map((res.results || []).map(result => [result.batch_id, result]))
    batchSubmitResultDialog.results = reviews.map(review => {
      const result = outcomes.get(review.batch_id)
      return {
        seriesName: review.series_name,
        versionNumber: result?.version_number || params.version_number || '-',
        changes: result?.changes ?? 0, success: result?.success === true,
        message: result?.message || (result?.success ? '提交成功' : '未收到该系列的提交结果，请返回核验后重试')
      }
    })
    const failedReviews = reviews.filter(review => outcomes.get(review.batch_id)?.success !== true)
    batchSubmitResultDialog.action = 'submit'
    batchSubmitResultDialog.scope = failedReviews.length ? {
      seriesIds: failedReviews.map(review => review.series_id),
      visible: batchSubmitDialog.scope.visible
    } : null
    batchSubmitResultDialog.error = ''
    batchSubmitDialog.visible = false; batchSubmitResultDialog.visible = true
    if (res.submitted_count) ElMessage.success(`成功提交 ${res.submitted_count} 个系列`)
    try {
      const loaded = await loadData()
      const initialized = await initDraft()
      if (loaded === false || initialized === false) throw new Error('refresh failed')
    } catch {
      batchSubmitResultDialog.error = '提交结果已保留，但配置刷新失败，请刷新页面数据。'
    }
  } catch (error) {
    batchSubmitDialog.error = '提交失败：' + (error.response?.data?.detail || '请核对结果并刷新范围后重试')
    ElMessage.error(batchSubmitDialog.error)
  } finally { batchSubmitSubmitting.value = false }
}

// 计算表格高度
const calculateTableHeight = () => {
  const table = tableRef.value?.$el
  if (!table || !table.getClientRects().length) return
  const pagination = configPageRef.value?.querySelector('.pagination-wrapper')
  const footerHeight = (pagination?.getBoundingClientRect().height || 32) + 36
  const height = Math.max(180, window.innerHeight - table.getBoundingClientRect().top - footerHeight)
  if (tableMaxHeight.value !== height) tableMaxHeight.value = height
  tableRef.value?.doLayout()
}

// 列筛选方法
const initTempColumns = () => {
  // 打开弹窗时，复制当前配置到临时变量
  Object.assign(tempVisibleColumns, visibleColumns)
  Object.assign(tempFixedColumns, fixedColumns)
}

const applyTempColumns = () => {
  const hasFixedColumn = Object.keys(tempFixedColumns).some(key => tempFixedColumns[key] && tempVisibleColumns[key])
  if (!hasFixedColumn) {
    ElMessage.warning('至少需要显示并固定一列，已保留原来的列设置')
    return false
  }
  Object.assign(visibleColumns, tempVisibleColumns)
  Object.assign(fixedColumns, tempFixedColumns)
  saveColumnSettings()
  return true
}

const applyTempColumnsAndClose = () => {
  if (!applyTempColumns()) return
  popoverRef.value?.hide()
}

const resetTempColumns = () => {
  Object.assign(tempVisibleColumns, defaultVisibleColumns)
  Object.assign(tempFixedColumns, defaultFixedColumns)
}

// 清除所有选择
const clearSelection = () => {
  selectedRows.value = []
  selectedCells.value = []
  focusedCell.value = null
  dragSource.value = null
  dragTargetCells.value = []
}

// 拖拽填充开始
const handleDragStart = (e, row, modelId, field) => {
  if (!configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value ||
      !paginatedTableData.value.includes(row) || !selectedModels.value.includes(modelId) ||
      !visibleConfigFields.value.includes(field)) {
    e.preventDefault()
    return
  }
  if (hasPendingDraftCellOperation(row, modelId, field)) {
    e.preventDefault()
    ElMessage.info('该单元格正在保存，请完成后重试')
    return
  }
  const context = captureDraftCellContext(row, modelId, field, `${row.id}_${modelId}_${field}`)
  if (!isDraftCellContextCurrent(context)) { e.preventDefault(); return }
  const value = row.model_values[modelId]?.[field]
  dragSource.value = { rowId: row.id, modelId, field, value, row, context }
  isDragging.value = true
  e.dataTransfer.effectAllowed = 'copy'
  // 设置拖拽时的视觉效果
  if (e.target) {
    e.target.style.cursor = 'copy'
  }
}
const isDragSourceCurrent = source => Boolean(source?.context) &&
  paginatedTableData.value.includes(source.row) && selectedModels.value.includes(source.modelId) &&
  visibleConfigFields.value.includes(source.field) && isDraftCellContextCurrent(source.context) &&
  !hasPendingDraftCellOperation(source.row, source.modelId, source.field)

// 拖拽经过单元格
const handleDragOver = (e, row, modelId, field) => {
  e.preventDefault()
  if (!isDragging.value || !dragSource.value) return

  e.dataTransfer.dropEffect = 'copy'

  // 高亮目标区域（从源到当前的所有单元格）
  highlightDragTarget(row.id, modelId, field)
}

// 高亮拖拽目标区域
const highlightDragTarget = (targetRowId, targetModelId, targetField) => {
  dragTargetCells.value = []
  if (!dragSource.value || dragSource.value.field !== targetField ||
      !selectedModels.value.includes(targetModelId) || !visibleConfigFields.value.includes(targetField)) return

  const rows = paginatedTableData.value
  const sourceIndex = rows.findIndex(row => row.id === dragSource.value.rowId)
  const targetIndex = rows.findIndex(row => row.id === targetRowId)
  if (sourceIndex < 0 || targetIndex < 0) return

  dragTargetCells.value = rows.slice(Math.min(sourceIndex, targetIndex), Math.max(sourceIndex, targetIndex) + 1)
    .filter(row => row.model_values?.[targetModelId])
    .map(row => ({ rowId: row.id, modelId: targetModelId, field: targetField }))
}

// 判断是否正在拖拽的目标
const isDragTarget = (rowId, modelId, field) => {
  return dragTargetCells.value.some(
    c => c.rowId === rowId && c.modelId === modelId && c.field === field
  )
}

// 拖拽放置
const handleDrop = async (e, row, modelId, field) => {
  e.preventDefault()
  if (!isDragging.value || !dragSource.value) return
  try {
    if (!configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value ||
        field !== dragSource.value.field || !isDragSourceCurrent(dragSource.value)) return
    highlightDragTarget(row.id, modelId, field)
    await performDragFill()
  } finally {
    handleDragEnd()
  }
}

// 执行拖拽填充
const performDragFill = async () => {
  if (!isDragSourceCurrent(dragSource.value) || !dragTargetCells.value.length || !configReady.value || loading.value ||
      applyingModelGroup.value || reviewInteractionLocked.value) return

  const source = dragSource.value
  const value = source.value
  const rows = new Map(paginatedTableData.value.map(row => [row.id, row]))
  const targets = dragTargetCells.value.flatMap(cell => {
    if ((cell.rowId === source.rowId && cell.modelId === source.modelId) ||
        cell.field !== source.field || !selectedModels.value.includes(cell.modelId) ||
        !visibleConfigFields.value.includes(cell.field)) return []
    const row = rows.get(cell.rowId)
    if (!row?.model_values?.[cell.modelId]) return []
    return [{ ...cell, row, context: captureDraftCellContext(row, cell.modelId, cell.field, `${row.id}_${cell.modelId}_${cell.field}`) }]
  })

  try {
    const promises = []
    for (const target of targets) {
      const { row, modelId, field, context } = target
      const oldValue = row.model_values[modelId][field]
      if (isValueChanged(oldValue, value)) {
        row.model_values[modelId][field] = value
        promises.push(handleCellChange(row, modelId, field, value, oldValue, context))
      }
    }
    if (promises.length) {
      const results = await Promise.all(promises)
      const success = results.filter(Boolean).length
      const failed = results.length - success
      if (failed) ElMessage.error(`填充完成：成功 ${success} 个，失败 ${failed} 个，请重试失败的单元格`)
      else ElMessage.success(`已填充 ${success} 个单元格`)
    }
  } catch (error) {
    console.error('拖拽填充失败:', error)
    ElMessage.error('填充失败')
  }
}

// 拖拽结束
const handleDragEnd = () => {
  isDragging.value = false
  dragSource.value = null
  dragTargetCells.value = []
}

// Phase 3: 键盘导航
const navigateToCell = (currentRowId, currentModelId, currentField, direction) => {
  const visibleFields = ['final_config', 'current_config', 'selection_config', 'rd_status']
    .filter(f => visibleColumns[f])
  const currentFieldIndex = visibleFields.indexOf(currentField)
  const visibleModelIds = selectedModels.value
  const currentModelIndex = visibleModelIds.indexOf(currentModelId)
  const currentRowIndex = tableData.value.findIndex(r => r.id === currentRowId)

  let newRowIndex = currentRowIndex
  let newModelIndex = currentModelIndex
  let newFieldIndex = currentFieldIndex

  switch (direction) {
    case 'up':
      newRowIndex = Math.max(0, currentRowIndex - 1)
      break
    case 'down':
      newRowIndex = Math.min(tableData.value.length - 1, currentRowIndex + 1)
      break
    case 'left':
      if (currentFieldIndex > 0) {
        newFieldIndex = currentFieldIndex - 1
      } else if (currentModelIndex > 0) {
        newModelIndex = currentModelIndex - 1
        newFieldIndex = visibleFields.length - 1
      }
      break
    case 'right':
      if (currentFieldIndex < visibleFields.length - 1) {
        newFieldIndex = currentFieldIndex + 1
      } else if (currentModelIndex < visibleModelIds.length - 1) {
        newModelIndex = currentModelIndex + 1
        newFieldIndex = 0
      }
      break
  }

  const newRow = tableData.value[newRowIndex]
  const newModelId = visibleModelIds[newModelIndex]
  const newField = visibleFields[newFieldIndex]

  if (newRow && newModelId && newField) {
    const newCell = { rowId: newRow.id, modelId: newModelId, field: newField }
    focusedCell.value = newCell

    // 如果按住 Shift，添加到多选
    if (isMultiSelectMode.value) {
      if (!isCellSelected(newRow.id, newModelId, newField)) {
        selectedCells.value.push(newCell)
      }
    } else {
      selectedCells.value = [newCell]
    }

    // 滚动到视野内
    scrollCellIntoView(newRow.id, newModelId, newField)
  }
}

// 滚动单元格到视野内
const scrollCellIntoView = (rowId, modelId, field) => {
  // 使用 nextTick 等待 DOM 更新
  nextTick(() => {
    const cell = document.querySelector(`[data-cell="${rowId}-${modelId}-${field}"]`)
    if (cell) {
      cell.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' })
    }
  })
}

// Ctrl+A 全选
const selectAllVisibleCells = () => {
  if (!tableData.value.length || !selectedModels.value.length) return

  const visibleFields = ['final_config', 'current_config', 'selection_config', 'rd_status']
    .filter(f => visibleColumns[f])

  const cells = []
  for (const row of tableData.value) {
    for (const modelId of selectedModels.value) {
      for (const field of visibleFields) {
        if (row.model_values[modelId]) {
          cells.push({ rowId: row.id, modelId, field })
        }
      }
    }
  }

  selectedCells.value = cells
  ElMessage.success(`已选择 ${cells.length} 个单元格`)
}

// 更新单元格点击处理，设置焦点
const handleCellClick = (e, row, modelId, field) => {
  // 如果是右键点击，不处理多选，但设置焦点
  if (e.button === 2) {
    focusedCell.value = { rowId: row.id, modelId, field }
    return
  }

  const cellData = { rowId: row.id, modelId, field }
  focusedCell.value = cellData

  if (isMultiSelectMode.value) {
    // Ctrl+点击：切换选中状态
    const index = selectedCells.value.findIndex(
      c => c.rowId === row.id && c.modelId === modelId && c.field === field
    )
    if (index >= 0) {
      selectedCells.value.splice(index, 1)
    } else {
      selectedCells.value.push(cellData)
    }
  } else {
    // 普通点击：清除其他选择，只选中当前
    selectedCells.value = [cellData]
    // 开始编辑
    startEdit(row, modelId, field)
  }
}

// Phase 2: 键盘事件处理
const handleKeyDown = (e) => {
  if (e.ctrlKey || e.metaKey) {
    isMultiSelectMode.value = true

    // Ctrl+C 复制
    if (e.key === 'c' && contextMenu.row && contextMenu.modelId && contextMenu.field) {
      e.preventDefault()
      copyCell(contextMenu.row, contextMenu.modelId, contextMenu.field)
    }

    // Ctrl+V 粘贴
    if (e.key === 'v' && copiedCell.value && contextMenu.row && contextMenu.modelId && contextMenu.field) {
      e.preventDefault()
      pasteCell(contextMenu.row, contextMenu.modelId, contextMenu.field)
    }

    // Ctrl+A 全选单元格（在当前可见列）
    if (e.key === 'a') {
      e.preventDefault()
      selectAllVisibleCells()
    }
  }

  // Phase 3: 键盘导航
  if (!editingCell.value && focusedCell.value) {
    const { rowId, modelId, field } = focusedCell.value
    const fields = ['final_config', 'current_config', 'selection_config', 'rd_status']
    const currentFieldIndex = fields.indexOf(field)

    switch (e.key) {
      case 'ArrowUp':
        e.preventDefault()
        navigateToCell(rowId, modelId, field, 'up')
        break
      case 'ArrowDown':
        e.preventDefault()
        navigateToCell(rowId, modelId, field, 'down')
        break
      case 'ArrowLeft':
        e.preventDefault()
        navigateToCell(rowId, modelId, field, 'left')
        break
      case 'ArrowRight':
        e.preventDefault()
        navigateToCell(rowId, modelId, field, 'right')
        break
      case 'Enter':
        e.preventDefault()
        const row = tableData.value.find(r => r.id === rowId)
        if (row) startEdit(row, modelId, field)
        break
      case 'Escape':
        e.preventDefault()
        selectedCells.value = []
        focusedCell.value = null
        break
    }
  } else if (editingCell.value && e.key === 'Escape') {
    // Esc 退出编辑模式
    editingCell.value = null
    e.preventDefault()
  }
}

const handleKeyUp = (e) => {
  if (!e.ctrlKey && !e.metaKey) {
    isMultiSelectMode.value = false
  }
}

// 判断单元格是否被选中
const isCellSelected = (rowId, modelId, field) => {
  return selectedCells.value.some(
    c => c.rowId === rowId && c.modelId === modelId && c.field === field
  )
}

// 复制单元格
const copyCell = (row, modelId, field) => {
  const value = row.model_values[modelId]?.[field]
  copiedCell.value = {
    row,
    modelId,
    field,
    value,
    rowData: {
      rd_name: row.rd_name,
      ipn: row.ipn
    }
  }
  ElMessage.success('已复制')
}

// 粘贴单元格
const pasteCell = async (targetRow, targetModelId, targetField, frozenContext = null) => {
  const context = frozenContext || captureDraftCellContext(targetRow, targetModelId, targetField, `${targetRow.id}_${targetModelId}_${targetField}`)
  if (!configReady.value || loading.value || applyingModelGroup.value || reviewInteractionLocked.value ||
      !paginatedTableData.value.includes(targetRow) || !selectedModels.value.includes(targetModelId) ||
      !visibleConfigFields.value.includes(targetField) || !isDraftCellContextCurrent(context)) return false
  if (!copiedCell.value) {
    ElMessage.warning('请先复制单元格')
    return
  }

  const source = copiedCell.value
  const newValue = source.value

  // 如果目标单元格不存在，跳过
  if (!targetRow.model_values[targetModelId]) {
    ElMessage.warning('目标单元格不存在')
    return
  }

  const oldValue = targetRow.model_values[targetModelId][targetField]

  // 如果值相同，不需要修改
  if (!isValueChanged(oldValue, newValue)) {
    return
  }

  try {
    targetRow.model_values[targetModelId][targetField] = newValue
    if (await handleCellChange(targetRow, targetModelId, targetField, newValue, oldValue, context)) ElMessage.success('已粘贴')
  } catch (error) {
    console.error('粘贴失败:', error)
    ElMessage.error('粘贴失败')
  }
}

// 右键菜单中处理复制
const handleCopyCell = () => {
  const target = takeContextMenuTarget()
  if (target) copyCell(target.row, target.modelId, target.field)
}

// 右键菜单中处理粘贴
const handlePasteCell = async () => {
  const target = takeContextMenuTarget()
  if (!target || !copiedCell.value) return
  return await pasteCell(target.row, target.modelId, target.field, target.context)
}

// 批量粘贴到菜单打开时已选择且可见的单元格。
const pasteToSelectedCells = async () => {
  const target = takeContextMenuTarget()
  if (!target || !copiedCell.value || !target.selectedTargets.length) return
  const source = copiedCell.value
  const targets = target.selectedTargets.filter(cell =>
    !(cell.row.id === source.row.id && cell.modelId === source.modelId && cell.field === source.field) &&
    paginatedTableData.value.includes(cell.row) && selectedModels.value.includes(cell.modelId) &&
    visibleConfigFields.value.includes(cell.field) && isDraftCellContextCurrent(cell.context))
    .map(cell => ({ ...cell, newValue: source.value }))
  const { result } = await saveShortcutTargets(targets)
  if (result.failed || result.stale) ElMessage.warning(formatShortcutSaveWarning(result, '已粘贴'))
  else if (result.success) ElMessage.success(`已粘贴到 ${result.success} 个单元格`)
}


onMounted(() => {
  loadColumnSettings()
  loadSeries()
  loadEnumValues()
  calculateTableHeight()
  window.addEventListener('resize', calculateTableHeight)
  configResizeObserver = new ResizeObserver(() => nextTick(calculateTableHeight))
  if (configPageRef.value) configResizeObserver.observe(configPageRef.value)
  // Excel-like keyboard events removed
  nextTick(() => {
    syncHeaderTitles()
    syncModelColumnHeaders()
    attachModelDragEvents()
  })
})

onUnmounted(() => {
  hideContextMenu()
  cancelEditSession()
  clearTimeout(searchTimer)
  clearTimeout(processTimer)
  window.removeEventListener('resize', calculateTableHeight)
  configResizeObserver?.disconnect()
  // Excel-like keyboard events removed
})

// 右键菜单范围清理
watch(() => [currentPage.value, pageSize.value, [...selectedSeries.value], [...selectedModels.value],
  [...visibleConfigFields.value], tableData.value, paginatedTableData.value, [...draftBatchMap.value],
  selectedCells.value.map(cell => `${cell.rowId}_${cell.modelId}_${cell.field}`),
  configReady.value, loading.value, applyingModelGroup.value, reviewInteractionLocked.value], () => {
  if (contextMenu.visible) hideContextMenu()
}, { flush: 'sync' })
// 右键菜单范围清理结束

// 编辑会话范围清理
watch(() => [editingCell.value, currentPage.value, pageSize.value,
  [...selectedModels.value], [...visibleConfigFields.value], paginatedTableData.value,
  configReady.value, loading.value, applyingModelGroup.value, reviewInteractionLocked.value,
  editingCell.value ? isDraftCellScopeCurrent(editingCell.value.context) : true], () => {
  if (editingCell.value && !isEditSessionCurrent(editingCell.value)) cancelEditSession()
}, { flush: 'sync' })
// 编辑会话范围清理结束

watch([selectedSeries, draftBatchMap, allModelsMap], () => refreshSaveFeedback(), { deep: true })

// 数据加载完成后同步表头 title
watch(loading, (val) => {
  if (!val) nextTick(() => {
    syncHeaderTitles()
    syncModelColumnHeaders()
    attachModelDragEvents()
  })
})

// 机型变化后重新同步
watch(selectedModels, () => {
  // 自动设置参考机型
  if (selectedModels.value.length > 0) {
    if (referenceModel.value === null || !selectedModels.value.includes(referenceModel.value)) {
      referenceModel.value = selectedModels.value[0]
    }
  } else {
    referenceModel.value = null
  }
  nextTick(() => {
    syncModelColumnHeaders()
    attachModelDragEvents()
  })
}, { deep: false })

// 全选时隐藏 el-select 内部标签，显示 ALL
const updateAllSelectDisplay = () => {
  document.querySelectorAll('.select-all-wrapper.hide-tags .el-select__selected-item').forEach(el => {
    el.style.display = 'none'
  })
  document.querySelectorAll('.select-all-wrapper:not(.hide-tags) .el-select__selected-item').forEach(el => {
    el.style.display = ''
  })
}
watch(seriesPickerValues, updateAllSelectDisplay, { immediate: true })
watch(categoryPickerValues, updateAllSelectDisplay, { immediate: true })
watch(tempSelectedModels, updateAllSelectDisplay, { immediate: true })

onMounted(() => {
  // 直接注入全局 CSS，绕过 Vue scoped 限制
  if (!document.getElementById('select-all-style')) {
    const style = document.createElement('style')
    style.id = 'select-all-style'
    style.textContent = `
      .select-all-wrapper.hide-tags .el-select__selected-item {
        display: none !important;
      }
    `
    document.head.appendChild(style)
  }
  updateAllSelectDisplay()
})

onActivated(async () => {
  if (!configReady.value || loading.value) return
  await waitForDraftSaves()
  await loadSeries({ restoreSelection: false })
  await loadModelCombinations()
})
</script>

<style scoped>
:global(.config-picker.el-zoom-in-top-leave-active) {
  visibility: hidden;
  transition: none;
}
.updating-picker :deep(.el-loading-mask) {
  opacity: 1;
  transition: none;
}
.version-validation-error { white-space: pre-wrap; overflow-wrap: anywhere; color: var(--el-color-danger); }
.submission-result-message {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.6;
  user-select: text;
}

.model-tree-heading { display:flex; align-items:center; gap:5px; border:0; background:none; color:var(--el-text-color-regular); cursor:pointer; text-align:left; padding:7px 0; min-width:0; font:inherit; font-size:12px; }
.model-tree-heading span:nth-child(2) { overflow-wrap:anywhere; }
.model-tree-heading small { flex-shrink:0; color:var(--el-text-color-secondary); font-weight:normal; }
.model-tree-heading:focus-visible { outline:2px solid var(--el-color-primary); outline-offset:1px; }
.model-tree-combination { flex:1; font-weight:600; padding:7px 0; }
.model-tree-selection { flex-shrink:0; font-size:11px; color:var(--el-color-primary); }
.model-tree-unavailable { flex-shrink:0; font-size:11px; color:var(--el-text-color-secondary); }
.model-tree-group-heading { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:0 12px; }
.model-tree-group-heading .el-button { flex-shrink:0; }
.model-tree-children { margin-left:12px; border-left:1px solid var(--el-border-color-lighter); }
.model-tree-duplicate { display:flex; justify-content:space-between; gap:8px; }
.model-tree-duplicate:focus-visible { outline:2px solid var(--el-color-primary); outline-offset:-2px; }

.impact-model-list { max-height: 180px; overflow-y: auto; padding: 4px 8px; }
.impact-model-group { margin-bottom: 10px; }
.impact-model-group :deep(.el-tag) { margin: 4px 4px 0 0; max-width: 100%; }
.impact-model-group :deep(.el-tag__content) { overflow: hidden; text-overflow: ellipsis; }
.scope-note { color: #606266; font-size: 12px; line-height: 1.6; margin: 8px 0; overflow-wrap: anywhere; }
.draft-count-note { font-size: 12px; color: rgba(255, 255, 255, .86); margin-top: 6px; }
.save-feedback { display: flex; gap: 16px; align-items: center; padding: 6px 12px; background: #f0f7ff; color: #355373; font-size: 12px; }

.config-load-error { margin-bottom: 8px; }

.config-page {
  padding: 0;
}

.toolbar-card {
  margin-bottom: 8px;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.toolbar-card :deep(.el-card__body), .config-table-card :deep(.el-card__body) { padding: 10px; }
.toolbar :deep(.el-button + .el-button) { margin-left: 0; }
.select-item label { white-space: nowrap; }
.compact-view :deep(.el-table) { font-size: 12px; }
.compact-view :deep(.el-table th.el-table__cell) { padding: 2px 0; }
.compact-view :deep(.el-table th .cell) { padding: 2px 6px; line-height: 20px; }
.compact-view :deep(.el-table td.el-table__cell) { padding: 0; }
.compact-view :deep(.el-table__body-wrapper .el-table__body tr.el-table__row) { height: 30px; }
.compact-view :deep(.el-table__body-wrapper .cell) { padding: 1px 6px; line-height: 24px; }
.compact-view .cell-value { min-height: 24px; padding: 0; }
.compact-view .draft-info { gap: 8px; font-size: 12px; }
.compact-view .draft-actions { flex-wrap: wrap; }
.model-groups-panel { display: flex; flex-direction: column; gap: 8px; }
.model-groups-heading { display: flex; justify-content: space-between; align-items: center; }
.model-groups-heading span { color: #909399; font-size: 12px; }
.model-group-row { display: flex; align-items: center; justify-content: space-between; gap: 4px; border-bottom: 1px solid #ebeef5; padding: 4px 0; }
.model-group-name { flex: 1; min-width: 0; justify-content: flex-start; }
.model-group-name :deep(span) { display: block; overflow: hidden; text-overflow: ellipsis; }
.model-group-actions { display: flex; flex-shrink: 0; }
.model-group-actions :deep(.el-button) { margin-left: 0; padding: 4px 6px; }

.select-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.select-all-wrapper {
  position: relative;
}

.select-all-label {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  pointer-events: none;
  z-index: 1;
  white-space: nowrap;
  font-size: 12px;
  height: 24px;
  line-height: 22px;
  padding: 0 8px;
  border-radius: 4px;
  border: 1px solid var(--el-color-primary-light-8);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}

.toolbar .left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  flex: 1 1 100%;
}

.toolbar .right {
  flex-wrap: wrap;
  display: flex;
  align-items: center;
  gap: 8px;
}

.draft-bar {
  margin-bottom: 8px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

.draft-bar :deep(.el-card__body) {
  padding: 8px 12px;
}

.draft-info {
  color: white;
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.draft-info .el-icon {
  font-size: 18px;
}

.clickable-tag {
  cursor: pointer;
  transition: all 0.2s;
}

.clickable-tag:hover {
  transform: scale(1.05);
}

.draft-exclude-models {
  display: inline-flex;
  align-items: center;
  box-sizing: border-box;
  min-height: 36px;
  margin-inline-start: 16px;
  padding: 5px 12px;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  border: 1px solid rgba(255, 255, 255, .65);
  border-radius: 6px;
  background: rgba(28, 24, 100, .25);
  cursor: pointer;
  white-space: nowrap;
  user-select: none;
}
.draft-exclude-models input {
  width: 18px;
  height: 18px;
  margin: 0;
  accent-color: #245bd3;
  cursor: pointer;
}
.draft-exclude-models:hover { background: rgba(28, 24, 100, .4); }
.draft-exclude-models:has(input:checked) { background: white; color: #3349ab; }
.draft-exclude-models:focus-within { outline: 2px solid white; outline-offset: 2px; }

.draft-info strong {
  font-size: 14px;
}

.draft-actions {
  margin-left: auto;
  display: flex;
  gap: 8px;
}

.draft-items-panel {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.2);
  max-height: 320px;
  overflow-y: auto;
}

.draft-items-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
  color: white;
  font-size: 13px;
}

.draft-items-header :deep(.el-checkbox__label) {
  color: white;
}

.draft-items-header .selected-count {
  color: rgba(255, 255, 255, 0.8);
}

.series-tags {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  flex-wrap: wrap;
}

.draft-model-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 4px;
  border-top: 1px solid rgba(255, 255, 255, 0.15);
  flex-wrap: wrap;
}

.draft-model-bar .model-bar-label {
  color: rgba(255, 255, 255, 0.8);
  font-size: 12px;
  white-space: nowrap;
  margin-right: 2px;
}

.draft-items-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.draft-item-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 4px;
  transition: background 0.2s;
  color: white;
}

.draft-item-row:hover {
  background: rgba(255, 255, 255, 0.1);
}

.draft-item-row.is-selected {
  background: rgba(255, 255, 255, 0.15);
}

.draft-item-row .change-badge {
  min-width: 42px;
  text-align: center;
}

.draft-item-row .item-name {
  flex: 1;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.draft-item-row .item-ipn {
  color: rgba(255, 255, 255, 0.6);
  font-size: 12px;
}

.submit-info {
  background: #ecf5ff;
  border-radius: 4px;
  padding: 10px 16px;
  margin-bottom: 16px;
  font-size: 13px;
  color: #606266;
}

.batch-bar {
  margin-bottom: 16px;
  background: #ecf5ff;
}

.batch-bar :deep(.el-card__body) {
  padding: 12px 20px;
}

.batch-info {
  display: flex;
  align-items: center;
  gap: 16px;
}

.batch-info strong {
  color: #409EFF;
}

.pagination-wrapper {
  margin-top: 8px;
  display: flex;
  justify-content: flex-end;
}

:deep(.el-table .cell) {
  padding: 4px 8px;
}

:deep(.el-select) {
  width: 100%;
}

.preview-content {
  max-height: 60vh;
  overflow-y: auto;
}

.column-filter {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.column-filter .filter-title {
  font-weight: bold;
  color: #606266;
  margin-bottom: 4px;
}

.column-filter .el-checkbox {
  margin-right: 0;
  height: 28px;
}

.column-filter .el-divider {
  margin: 8px 0;
}

.column-filter .column-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.column-filter .column-row .el-checkbox:first-child {
  flex: 1;
}

.column-filter .column-row .el-checkbox:last-child {
  width: 50px;
  color: #909399;
  font-size: 12px;
}

.cell-value {
  cursor: pointer;
  min-height: 24px;
  padding: 2px 0;
}

.cell-value:hover {
  background-color: #f5f7fa;
}

.value-text {
  display: block;
  padding: 0 8px;
  line-height: 24px;
  color: #606266;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 变更单元格高亮 - 按类型区分 */
.cell-changed {
  border-radius: 4px;
}

.cell-updated {
  background-color: #fdf6ec;
}

.cell-updated .value-text {
  color: #e6a23c;
  font-weight: 500;
}

.cell-created {
  background-color: #f0f9eb;
}

.cell-created .value-text {
  color: #67c23a;
  font-weight: 500;
}

.cell-deleted {
  background-color: #fef0f0;
  text-decoration: line-through;
}

.cell-deleted .value-text {
  color: #f56c6c;
  font-weight: 500;
}

/* 原值提示 */
.original-hint {
  color: #909399;
  font-size: 11px;
  margin-left: 4px;
}

/* 导入变更对话框 */
.import-changes {
  padding: 0;
}

.import-changes .el-table {
  margin-top: 16px;
}

.empty-changes {
  padding: 40px 0;
}

/* 右键菜单样式 */
.context-menu {
  position: fixed;
  background: white;
  border: 1px solid #e4e7ed;
  border-radius: 4px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  z-index: 9999;
  width: max-content;
  min-width: min(200px, calc(100vw - 16px));
  max-width: calc(100vw - 16px);
  max-height: calc(100vh - 16px);
  box-sizing: border-box;
  overflow-y: auto;
  overflow-x: hidden;
  overscroll-behavior: contain;
  padding: 4px 0;
}

.context-menu .menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  cursor: pointer;
  font-size: 13px;
  color: #606266;
  transition: all 0.2s;
}

.context-menu .menu-item:hover {
  background-color: #f5f7fa;
  color: #409eff;
}

.context-menu .menu-item .el-icon {
  font-size: 14px;
}

.context-menu .menu-divider {
  height: 1px;
  background-color: #e4e7ed;
  margin: 4px 0;
}

.context-menu .menu-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.context-menu .menu-disabled:hover {
  background-color: transparent;
  color: #606266;
}

/* 多选单元格高亮 */
.cell-selected {
  background-color: #ecf5ff !important;
  border: 2px solid #409eff !important;
  border-radius: 4px;
}

.cell-selected .value-text {
  color: #409eff;
  font-weight: 500;
}

/* 焦点单元格 */
.cell-focused {
  outline: 2px solid #67c23a;
  outline-offset: -2px;
}

/* 拖拽目标高亮 */
.cell-drag-target {
  background-color: #e6f7ff !important;
  border: 2px dashed #1890ff !important;
}

.cell-value[draggable="true"] {
  cursor: grab;
}

.cell-value[draggable="true"]:active {
  cursor: grabbing;
}


/* 差异高亮（沿用配置对比样式） */
.cell-diff {
  background-color: #f4f0fd;
  color: #7c3aed;
  font-weight: 600;
  border-radius: 3px;
}

/* 参考机型删除态在差异模式下保留删除线 */
.cell-diff.cell-deleted {
  text-decoration: line-through;
}

.cell-diff.cell-deleted .value-text {
  text-decoration: line-through;
  color: #7c3aed;
  font-weight: 600;
}

/* 行差异对话框样式 */
.row-diff-content {
  max-height: 70vh;
  overflow-y: auto;
}

.row-diff-content .diff-highlight {
  color: #cf1322;
  font-weight: 600;
  background-color: #fff5f5;
  padding: 2px 6px;
  border-radius: 4px;
}

.row-diff-content .el-table .cell {
  white-space: nowrap;
}

.diff-legend {
  display: flex;
  justify-content: flex-end;
}

/* 快捷操作提示 */
.tips-card {
  margin-bottom: 16px;
  background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%);
}

.tips-card.collapsed :deep(.el-card__body) {
  padding: 0;
}

.tips-card :deep(.el-card__header) {
  padding: 12px 20px;
  border-bottom: 1px solid #bae6fd;
}

.tips-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: #0369a1;
  font-weight: 500;
  cursor: pointer;
}

.tips-header:hover {
  color: #0ea5e9;
}

.tips-header .el-icon {
  margin-right: 8px;
}

.tips-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.expand-icon {
  font-size: 14px;
  color: #64748b;
  transition: transform 0.3s;
  cursor: pointer;
}

.expand-icon.is-expanded {
  transform: rotate(180deg);
}

.is-rotated {
  transform: rotate(180deg);
  transition: transform 0.3s;
}

.tips-content {
  padding: 16px 20px;
}

.tips-content {
  padding: 8px 0;
}

.tip-item {
  padding: 8px 12px;
  background: white;
  border-radius: 6px;
  border-left: 3px solid #0ea5e9;
}

.tip-title {
  font-weight: 600;
  color: #0c4a6e;
  margin-bottom: 4px;
  font-size: 13px;
}

.tip-desc {
  color: #64748b;
  font-size: 12px;
  line-height: 1.4;
}

/* 研发状态未完成高亮 */
.cell-rd-incomplete {
  background-color: #fef2f2 !important;
  border-radius: 4px;
  position: relative;
}

.cell-rd-incomplete .value-text {
  color: #dc2626 !important;
  font-weight: 600;
}

.cell-rd-incomplete::after {
  content: '';
  position: absolute;
  top: 0;
  right: 0;
  width: 0;
  height: 0;
  border-style: solid;
  border-width: 0 8px 8px 0;
  border-color: transparent #ef4444 transparent transparent;
}

/* 表头文字溢出省略号 + hover 显示完整内容 */
:deep(.el-table__header-wrapper .cell) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 固定行高 + 溢出省略 */
:deep(.el-table__body-wrapper .el-table__body tr.el-table__row) {
  height: 40px;
}
:deep(.el-table__body-wrapper .cell) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* === 机型列拖拽排序 === */
.model-drag-handle {
  display: inline-block;
  margin-right: 6px;
  opacity: 0.35;
  cursor: grab;
  font-size: 15px;
  color: #606266;
  user-select: none;
  transition: opacity 0.15s;
  line-height: 1;
}
th:hover .model-drag-handle {
  opacity: 1;
  color: #409eff;
}
.model-drag-handle:active {
  cursor: grabbing;
}

/* 拖拽源半透明 + 虚线边框 */
th.is-dragging-source {
  opacity: 0.5;
  outline: 2px dashed #409eff;
  outline-offset: -2px;
}

/* 其他机型列半透明 */
th.is-drag-dimmed {
  opacity: 0.4;
}

/* drop 指示线 — before */
th.is-drag-over-before {
  box-shadow: inset 3px 0 0 0 #409eff;
}

/* drop 指示线 — after */
th.is-drag-over-after {
  box-shadow: inset -3px 0 0 0 #409eff;
}

/* 配置字段列头筛选图标 */
.column-header-with-filter {
  display: flex;
  align-items: center;
  gap: 2px;
  width: 100%;
  overflow: hidden;
}
.column-header-with-filter > span {
  flex-shrink: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.filter-icon {
  border: 0;
  padding: 0;
  background: transparent;
  font: inherit;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 3px;
  cursor: pointer;
  opacity: 0.4;
  transition: opacity var(--duration-fast, 150ms), color var(--duration-fast, 150ms), background var(--duration-fast, 150ms);
  flex-shrink: 0;
  color: #999;
}
.filter-icon:focus-visible { outline: 2px solid #409eff; outline-offset: 1px; opacity: 1; }
.filter-icon:hover {
  opacity: 0.8;
  color: #409eff;
  background: #ecf5ff;
}
.filter-icon.active {
  opacity: 1;
  color: #409eff;
  background: #d9ecff;
}
.filter-icon .el-icon {
  font-size: 12px;
}

/* 列值筛选弹窗 */
.field-filter-popover {
  padding: 0;
}
.field-filter-popover .filter-body {
  padding: 8px 12px;
}
.field-filter-popover .filter-actions {
  display: flex;
  gap: 8px;
  margin-bottom: 8px;
  padding-bottom: 8px;
  border-bottom: 1px solid #eee;
}
.field-filter-popover .filter-checkboxes {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 240px;
  overflow-y: auto;
}
.field-filter-popover .filter-checkboxes .el-checkbox {
  height: 28px;
  margin-right: 0;
}
</style>
