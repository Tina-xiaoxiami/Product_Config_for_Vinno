<template>
  <el-button size="small" plain @click="open = true">竞品资料</el-button>
  <el-drawer v-model="open" title="竞品资料" size="min(1000px, 98vw)" destroy-on-close>
    <div class="library-actions">
      <a :href="catalogUrl" target="_blank" rel="noopener noreferrer">独立窗口 ↗</a>
    </div>
    <p v-if="state === 'loading'" role="status">正在连接竞品资料库…</p>
    <el-alert v-else-if="state === 'error'" type="warning" :closable="false" title="无法连接本机竞品资料库">
      <span>启动竞品分析工作台后可重新连接。</span>
      <el-button link type="primary" @click="connect">重试</el-button>
    </el-alert>
    <iframe v-else-if="state === 'ready'" :src="catalogUrl" title="竞品资料查询" class="catalog-frame" />
  </el-drawer>
</template>
<script setup>
import { onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { competitorMaterialLibraryUrl } from '../utils/competitorComparison'
const open = ref(false), state = ref('loading')
const catalogUrl = competitorMaterialLibraryUrl(window.location.hostname)
let request
async function connect() {
  request?.abort()
  const current = new AbortController()
  request = current
  state.value = 'loading'
  const timeout = setTimeout(() => current.abort(), 5000)
  try {
    // Only check reachability here. The embedded workbench owns its authentication and records.
    await fetch(catalogUrl, { method: 'HEAD', mode: 'no-cors', credentials: 'omit', cache: 'no-store', signal: current.signal })
    if (current === request && open.value) state.value = 'ready'
  } catch {
    if (current === request && open.value) state.value = 'error'
  } finally {
    clearTimeout(timeout)
  }
}
watch(open, visible => { if (visible) connect(); else request?.abort() })
onDeactivated(() => { open.value = false })
onBeforeUnmount(() => request?.abort())
</script>
<style scoped>
.library-actions { display:flex; justify-content:flex-end; margin-bottom:8px; }
.library-actions a { color:var(--el-color-primary); }
.catalog-frame { width:100%; height:calc(100dvh - 140px); border:0; }
</style>
