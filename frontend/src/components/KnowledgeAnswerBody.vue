<template>
  <div class="knowledge-answer-body">
    <template v-for="(block, index) in blocks" :key="index">
      <pre v-if="block.type === 'text'">{{ block.text }}</pre>
      <el-table v-else :data="block.rows" size="small" border max-height="360" aria-label="答案表格">
        <el-table-column v-for="(column, columnIndex) in block.columns" :key="columnIndex"
          :label="column" :min-width="120">
          <template #default="{ row }"><span class="answer-cell">{{ row[columnIndex] }}</span></template>
        </el-table-column>
      </el-table>
    </template>
    <details v-if="compact && (context.length || $slots.sources)" class="answer-sources" @toggle="sourcesOpen = $event.target.open">
      <summary>依据与备注</summary>
      <div v-if="sourcesOpen" class="answer-sources-content">
        <pre v-for="(block, index) in context" :key="index">{{ block.text }}</pre>
        <slot name="sources" />
      </div>
    </details>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { answerBlocks, compactAnswerBlocks } from '../utils/knowledgeAnswerTable'

const props = defineProps({ text: { type: String, default: '' }, compact: Boolean })
const answer = computed(() => props.compact ? compactAnswerBlocks(props.text) : { blocks: answerBlocks(props.text), context: [] })
const blocks = computed(() => answer.value.blocks)
const context = computed(() => answer.value.context)
const sourcesOpen = ref(false)
</script>

<style scoped>
.knowledge-answer-body { display: grid; gap: 8px; width: 100%; min-width: 0; }
.knowledge-answer-body pre { margin: 0; font: inherit; white-space: pre-wrap; overflow-wrap: anywhere; }
.knowledge-answer-body .el-table { width: 100%; }
.answer-cell { white-space: pre-wrap; overflow-wrap: anywhere; }
.answer-sources > summary { width: fit-content; color: var(--el-color-primary); cursor: pointer; }
.answer-sources-content { display: grid; gap: 6px; margin-top: 6px; }
</style>
