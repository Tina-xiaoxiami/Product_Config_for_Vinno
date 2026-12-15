<template>
  <a v-if="href" :href="href" target="_blank" rel="noopener noreferrer" class="el-button el-button--small competitor-comparison-link" @click.stop>竞品对比</a>
</template>

<script setup>
import { computed } from 'vue'
import { competitorComparisonUrl } from '../utils/competitorComparison'

const props = defineProps({ subseries: { type: String, default: '' } })
const href = computed(() => competitorComparisonUrl(props.subseries))
</script>

<style scoped>
.competitor-comparison-link { margin-left: 0; text-decoration: none; }
</style>
