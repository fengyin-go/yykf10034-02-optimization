<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>运营概览</h2>
        <p class="page-desc">汇总各业务模块的关键指标，先看总量再看异常。</p>
      </div>
    </header>
    <div class="stat-row">
      <article v-for="card in cards" :key="card.label" class="stat-card">
        <span class="stat-label">{{ card.label }}</span>
        <strong class="stat-value">{{ card.value }}</strong>
      </article>
    </div>
    <table class="data-table">
      <thead>
        <tr><th>业务模块</th><th>今日新增</th><th>待处理</th><th>异常量</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in moduleRows" :key="row.name">
          <td>{{ row.name }}</td>
          <td>{{ row.created }}</td>
          <td>{{ row.pending }}</td>
          <td>{{ row.abnormal }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchJson } from '@/api/client'

type Overview = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

const cards = ref<Overview['cards']>([])
const moduleRows = ref<Overview['modules']>([])

onMounted(async () => {
  try {
    const payload = await fetchJson<Overview>('/api/overview')
    cards.value = payload.cards
    moduleRows.value = payload.modules
  } catch {
    cards.value = [{"label": "业务模块", "value": 0}, {"label": "今日新增", "value": 0}]
    moduleRows.value = [{"name": "赛事管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "参赛队伍", "created": 0, "pending": 0, "abnormal": 0}, {"name": "赛程编排", "created": 0, "pending": 0, "abnormal": 0}, {"name": "成绩登记", "created": 0, "pending": 0, "abnormal": 0}, {"name": "排名统计", "created": 0, "pending": 0, "abnormal": 0}, {"name": "争议申诉", "created": 0, "pending": 0, "abnormal": 0}, {"name": "场地管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "裁判管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "器材管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "志愿者管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "媒体管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "直播管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "开闭幕式", "created": 0, "pending": 0, "abnormal": 0}, {"name": "兴奋剂检测", "created": 0, "pending": 0, "abnormal": 0}, {"name": "医疗保障", "created": 0, "pending": 0, "abnormal": 0}, {"name": "安保管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "票务管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "赞助商管理", "created": 0, "pending": 0, "abnormal": 0}, {"name": "队伍报到", "created": 0, "pending": 0, "abnormal": 0}, {"name": "证书制作", "created": 0, "pending": 0, "abnormal": 0}]
  }
})
</script>
