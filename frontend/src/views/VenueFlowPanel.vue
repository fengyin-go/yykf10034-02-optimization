<template>
  <details class="cross-panel venue-flow" open>
    <summary>{{ title }}</summary>

    <p class="flow-hint">{{ hint }}</p>

    <!-- 赛程编排：发起改场通知 + 核对原通知办理状态 -->
    <form v-if="mode === 'schedule'" class="flow-bar venue-form" @submit.prevent="submitChange">
      <label>
        <span>赛程单</span>
        <input v-model="changeForm.scheduleId" data-testid="change-schedule" placeholder="如 10" />
      </label>
      <label>
        <span>候选场地</span>
        <input v-model="changeForm.targetVenue" data-testid="change-target" placeholder="如 西馆" />
      </label>
      <label>
        <span>调整原因</span>
        <input v-model="changeForm.reason" placeholder="选填" />
      </label>
      <button class="btn primary" data-testid="submit-change" type="submit">发出改场通知</button>
    </form>

    <!-- 场地管理：提交预定申请 + 同时确认 -->
    <form v-if="mode === 'venue'" class="flow-bar venue-form" @submit.prevent="submitBooking">
      <label>
        <span>场地</span>
        <input v-model="bookingForm.venue" data-testid="booking-venue" placeholder="如 西馆" />
      </label>
      <label>
        <span>预定日期</span>
        <input v-model="bookingForm.date" data-testid="booking-date" placeholder="如 2026-11-20" />
      </label>
      <label>
        <span>用途</span>
        <input v-model="bookingForm.purpose" placeholder="另一场比赛占用" />
      </label>
      <button class="btn primary" data-testid="submit-booking" type="submit">提交预定申请</button>
    </form>

    <p v-if="message" class="flow-result" data-testid="venue-flow-message">{{ message }}</p>

    <!-- 改场通知 -->
    <table v-if="changes.length" class="data-table venue-table" data-testid="change-table">
      <thead>
        <tr>
          <th>通知编号</th><th>赛程单</th><th>日期</th><th>原场地 → 候选场地</th>
          <th>办理状态</th><th>当前动作</th><th>原馆释放</th><th>回执</th><th>办理</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="change in changes" :key="change.id" :data-testid="`change-row-${change.id}`">
          <td>{{ change.通知编号 }}</td>
          <td>{{ change.赛程单号 }}</td>
          <td>{{ change.比赛日期 }}</td>
          <td>{{ change.原场地 }} → {{ change.候选场地 }}</td>
          <td>
            <strong :data-testid="`change-status-${change.id}`">{{ change.status }}</strong>
            <div v-if="change.冲突提示" class="error-text">{{ change.冲突提示 }}</div>
          </td>
          <td>{{ change.当前办理动作 }}</td>
          <td>{{ change.原场地释放时间 || '未释放' }}</td>
          <td>{{ change.回执编号 || '—' }}</td>
          <td class="row-actions">
            <button
              v-for="action in change.可用动作"
              :key="action"
              class="link"
              type="button"
              :data-testid="`change-${change.id}-${action}`"
              @click="actOnChange(change.id, action)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- 预定回单 -->
    <table v-if="bookings.length" class="data-table venue-table" data-testid="booking-table">
      <thead>
        <tr>
          <th>回单号</th><th>场地</th><th>日期</th><th>用途</th><th>类型</th>
          <th>状态</th><th>识别的改场通知</th><th>说明</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="booking in bookings" :key="booking.id" :data-testid="`booking-row-${booking.id}`">
          <td>{{ booking.回单号 }}</td>
          <td>{{ booking.场地名称 }}</td>
          <td>{{ booking.预定日期 }}</td>
          <td>{{ booking.用途 }}</td>
          <td>{{ booking.回单类型 }}</td>
          <td>
            <strong :data-testid="`booking-status-${booking.id}`">{{ booking.status }}</strong>
          </td>
          <td>{{ booking.关联改场通知 || '—' }}</td>
          <td>
            <span>{{ booking.结果说明 }}</span>
            <div v-if="booking.冲突提示" class="error-text">{{ booking.冲突提示 }}</div>
          </td>
          <td class="row-actions">
            <button
              v-for="action in bookingActions(booking)"
              :key="action"
              class="link"
              type="button"
              :data-testid="`booking-${booking.id}-${action}`"
              @click="actOnBooking(booking.id, action)"
            >
              {{ action }}
            </button>
            <label v-if="booking.status === '申请中'" class="confirm-check">
              <input v-model="selectedBookings" type="checkbox" :value="booking.id" />
              同步确认
            </label>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="mode === 'venue' && selectedBookings.length" class="flow-bar">
      <button class="btn primary" data-testid="confirm-selected" type="button" @click="confirmSelected">
        同时提交确认（{{ selectedBookings.length }} 张）
      </button>
    </div>

    <!-- 改场回执 -->
    <table v-if="receipts.length" class="data-table venue-table" data-testid="receipt-table">
      <thead>
        <tr>
          <th>回执编号</th><th>赛程单</th><th>改场结果</th><th>对外生效场地</th>
          <th>原场地释放时间</th><th>候选场地生效时间</th><th>原馆可否再约</th><th>候选馆可否再约</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="receipt in receipts" :key="String(receipt.回执编号)" :data-testid="`receipt-row-${receipt.回执编号}`">
          <td>{{ receipt.回执编号 }}</td>
          <td>{{ receipt.赛程单号 }}</td>
          <td>{{ receipt.改场结果 }}</td>
          <td>{{ receipt.对外生效场地 }}</td>
          <td>{{ receipt.原场地释放时间 || '未释放' }}</td>
          <td>{{ receipt.候选场地生效时间 || '—' }}</td>
          <td>{{ receipt.原场地可否再约 }}</td>
          <td>{{ receipt.候选场地可否再约 }}</td>
        </tr>
      </tbody>
    </table>
  </details>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  confirmVenueBookings,
  createVenueChange,
  listVenueBookings,
  listVenueChanges,
  listVenueReceipts,
  runVenueBookingAction,
  runVenueChangeAction,
  submitVenueBooking,
  type VenueBooking,
  type VenueChange,
} from '@/api/backend-service'

const props = defineProps<{ moduleKey: string }>()
const emit = defineEmits<{ changed: [] }>()
const mode = computed(() => (props.moduleKey === 'venue' ? 'venue' : 'schedule'))
const title = computed(() =>
  mode.value === 'venue' ? '场地预定回单与改场回执' : '场地改场通知与回执',
)
const hint = computed(() =>
  mode.value === 'venue'
    ? '预定先出申请回单；受理时按赛程编排的改场回执判定原馆和候选馆能否再约。同场地同日期只允许一张回单形成正式占用。'
    : '赛事经理调整已确认赛程后发出改场通知，裁判受理/继续/重开/完成；原场地占用要等改场有明确结果后才释放。',
)

const changes = ref<VenueChange[]>([])
const bookings = ref<VenueBooking[]>([])
const receipts = ref<any[]>([])
const selectedBookings = ref<number[]>([])
const message = ref('')
const changeForm = ref({ scheduleId: '', targetVenue: '', reason: '' })
const bookingForm = ref({ venue: '', date: '', purpose: '' })

function bookingActions(booking: VenueBooking): string[] {
  if (booking.status === '申请中' || booking.status === '已驳回') return ['受理预定', '释放回单']
  if (booking.status === '占用') return ['释放回单']
  return []
}

async function refresh() {
  const [changePayload, bookingPayload, receiptPayload] = await Promise.all([
    listVenueChanges(),
    listVenueBookings(),
    listVenueReceipts(),
  ])
  changes.value = changePayload.items || []
  bookings.value = bookingPayload.items || []
  receipts.value = receiptPayload.items || []
  selectedBookings.value = selectedBookings.value.filter((id) =>
    bookings.value.some((row) => row.id === id && row.status === '申请中'),
  )
  emit('changed')
}

async function submitChange() {
  message.value = ''
  const scheduleId = Number(changeForm.value.scheduleId)
  if (!scheduleId || !changeForm.value.targetVenue.trim()) {
    message.value = '请填写赛程单和候选场地'
    return
  }
  try {
    const result = await createVenueChange(
      scheduleId, changeForm.value.targetVenue.trim(), changeForm.value.reason)
    message.value = result.message
    changeForm.value = { scheduleId: '', targetVenue: '', reason: '' }
    await refresh()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '改场通知发起失败'
  }
}

async function actOnChange(changeId: number, action: string) {
  message.value = ''
  try {
    const result = await runVenueChangeAction(changeId, action)
    message.value = result.message
    await refresh()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '改场通知办理失败'
  }
}

async function submitBooking() {
  message.value = ''
  if (!bookingForm.value.venue.trim() || !bookingForm.value.date.trim()) {
    message.value = '请填写场地和预定日期'
    return
  }
  try {
    const result = await submitVenueBooking({
      venue: bookingForm.value.venue.trim(),
      date: bookingForm.value.date.trim(),
      purpose: bookingForm.value.purpose || '另一场比赛占用',
    })
    message.value = result.message
    bookingForm.value = { venue: '', date: '', purpose: '' }
    await refresh()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '预定申请提交失败'
  }
}

async function actOnBooking(bookingId: number, action: string) {
  message.value = ''
  try {
    const result = await runVenueBookingAction(bookingId, action)
    message.value = result.message
    await refresh()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '预定回单办理失败'
  }
}

async function confirmSelected() {
  message.value = ''
  try {
    const result = await confirmVenueBookings([...selectedBookings.value])
    message.value = `${result.message}：${result.results
      .map((item: any) => `回单 ${item.booking_id} ${item.ok ? '受理' : '未受理'}`)
      .join('；')}`
    selectedBookings.value = []
    await refresh()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '同时确认失败'
  }
}

onMounted(() => {
  void refresh().catch(() => {
    message.value = '场地流程数据读取失败'
  })
})
</script>

<style scoped>
.venue-form label { display: flex; flex-direction: column; font-size: 12px; color: var(--muted); }
.venue-form input { padding: 6px 10px; border: 1px solid var(--border); border-radius: 6px; }
.venue-table { margin-top: 12px; }
.confirm-check { font-size: 12px; display: inline-flex; align-items: center; gap: 4px; }
</style>
