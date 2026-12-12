<template>
  <div class="overseas-mode-actions">
    <el-radio-group v-model="mode" aria-label="海外注册查询模式">
      <el-radio-button value="query">单国查询</el-radio-button>
      <el-radio-button value="compare">国家/地区对比</el-radio-button>
      <el-radio-button value="versions">版本对比</el-radio-button>
    </el-radio-group>
    <el-button @click="emit('name-mappings')">名称映射</el-button>
  </div>
</template>

<script setup>
const mode = defineModel({ type: String, required: true })
const emit = defineEmits(['name-mappings'])
</script>

<style scoped>
.overseas-mode-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
</style>
