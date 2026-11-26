<template>
  <div class="battery-page">
    <div class="page-header">
      <span class="page-title">// BATTERY HEALTH</span>
      <span class="page-sub">Per-pack health tracking and cycle history</span>
      <button class="bm-btn bm-primary header-action" @click="openForm(null)">
        + REGISTER PACK
      </button>
    </div>

    <!-- Register a new pack (or name one already seen in flight logs) -->
    <form v-if="form && form.mode === 'create'" class="bm-form register-form" @submit.prevent="save">
      <div class="bm-form-title">{{ form.lockedSerial ? 'NAME THIS PACK' : 'REGISTER A BATTERY PACK' }}</div>
      <div class="bm-grid">
        <label>SERIAL
          <input v-model="form.serial" :disabled="form.lockedSerial" maxlength="64" required placeholder="e.g. 0AB1C2D3E4">
        </label>
        <label>LABEL
          <input v-model="form.label" maxlength="64" placeholder="e.g. Pack A">
        </label>
        <label>CAPACITY (mAh)
          <input v-model.number="form.capacity_mah" type="number" min="0" max="100000">
        </label>
        <label class="bm-wide">NOTES
          <textarea v-model="form.notes" maxlength="2000" rows="2" placeholder="Purchase date, damage, storage…" />
        </label>
      </div>
      <div v-if="formError" class="bm-error">{{ formError }}</div>
      <div class="bm-actions">
        <button type="submit" class="bm-btn bm-primary" :disabled="saving">{{ saving ? 'SAVING…' : 'SAVE' }}</button>
        <button type="button" class="bm-btn" @click="closeForm">CANCEL</button>
      </div>
    </form>

    <LoadingSpinner v-if="loading" label="Analysing battery data..." />

    <template v-else>
      <div class="battery-grid">
        <div
          v-for="b in packs"
          :key="b.serial"
          class="battery-card"
          :class="healthClass(b.health_pct)"
        >
          <!-- Card header -->
          <div class="card-header">
            <span class="serial">{{ b.reg?.label || b.serial }}</span>
            <span class="health-badge" :class="healthClass(b.health_pct)">
              {{ b.health_pct.toFixed(0) }}% HEALTH
            </span>
          </div>

          <!-- Health bar -->
          <div class="health-bar-track">
            <div
              class="health-bar-fill"
              :class="healthClass(b.health_pct)"
              :style="{ width: b.health_pct + '%' }"
            />
          </div>

          <!-- Stats -->
          <div class="card-stats">
            <div class="stat">
              <div class="stat-label">CYCLES</div>
              <div class="stat-val">{{ b.cycle_count }}</div>
            </div>
            <div class="stat">
              <div class="stat-label">AVG END %</div>
              <div class="stat-val">{{ b.flights_count ? b.avg_end_pct.toFixed(0) + '%' : '—' }}</div>
            </div>
            <div class="stat">
              <div class="stat-label">{{ b.reg?.capacity_mah ? 'CAPACITY' : 'FLIGHTS' }}</div>
              <div class="stat-val">{{ b.reg?.capacity_mah ? b.reg.capacity_mah + ' mAh' : b.flights_count }}</div>
            </div>
          </div>

          <!-- Cell visualiser (illustrative: derived from overall health) -->
          <div class="cells">
            <div
              v-for="n in 4"
              :key="n"
              class="cell-vis"
            >
              <div class="cell-bar">
                <div
                  class="cell-fill"
                  :class="healthClass(b.health_pct)"
                  :style="{ height: (b.health_pct * 0.75 + (n % 3) * 2).toFixed(0) + '%' }"
                />
              </div>
              <span class="cell-label">C{{ n }}</span>
            </div>
          </div>

          <p v-if="b.reg?.notes" class="bm-notes">{{ b.reg.notes }}</p>
          <p v-if="!b.flights_count" class="bm-notes">No flights logged with this pack yet.</p>

          <!-- Inline edit of a registered pack -->
          <form v-if="form && form.mode === 'edit' && form.id === b.reg?.id" class="bm-form" @submit.prevent="save">
            <label>LABEL <input v-model="form.label" maxlength="64"></label>
            <label>CAPACITY (mAh) <input v-model.number="form.capacity_mah" type="number" min="0" max="100000"></label>
            <label>NOTES <textarea v-model="form.notes" maxlength="2000" rows="2" /></label>
            <div v-if="formError" class="bm-error">{{ formError }}</div>
            <div class="bm-actions">
              <button type="submit" class="bm-btn bm-primary" :disabled="saving">{{ saving ? 'SAVING…' : 'SAVE' }}</button>
              <button type="button" class="bm-btn" @click="closeForm">CANCEL</button>
            </div>
          </form>

          <div class="card-footer">
            <span>SN: {{ b.serial }}</span>
            <span class="bm-links">
              <template v-if="b.reg">
                <button class="bm-link" @click="openForm(b)">EDIT</button>
                <button class="bm-link bm-danger" @click="remove(b)">UNREGISTER</button>
              </template>
              <button v-else class="bm-link" @click="openForm(b)">NAME PACK</button>
            </span>
          </div>
        </div>
      </div>

      <div v-if="packs.length === 0" class="empty-state">
        <span>// NO BATTERY DATA</span>
        <p>Import flight logs or register a pack to populate battery health tracking.</p>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import LoadingSpinner from '../components/common/LoadingSpinner.vue'
import api from '../utils/api'

const batteries  = ref([])   // health stats derived from flight logs
const registered = ref([])   // user-managed registry (/api/batteries)
const loading    = ref(true)
const form       = ref(null)
const formError  = ref('')
const saving     = ref(false)

// Flown packs (with their registry entry, if any) + registered packs not flown yet.
const packs = computed(() => {
  const bySerial = Object.fromEntries(registered.value.map((r) => [r.serial, r]))
  const flown = batteries.value.map((b) => ({ ...b, reg: bySerial[b.serial] || null }))
  const seen = new Set(flown.map((b) => b.serial))
  const unflown = registered.value
    .filter((r) => !seen.has(r.serial))
    .map((r) => ({
      serial: r.serial, health_pct: 100, cycle_count: 0, avg_end_pct: 0, flights_count: 0, reg: r,
    }))
  return [...flown, ...unflown]
})

async function load() {
  const [health, reg] = await Promise.allSettled([
    api.get('/analytics/battery-health'),
    api.get('/batteries'),
  ])
  batteries.value  = health.status === 'fulfilled' ? health.value.data : []
  registered.value = reg.status === 'fulfilled' ? reg.value.data : []
}

onMounted(async () => {
  try {
    await load()
  } finally {
    loading.value = false
  }
})

function openForm(pack) {
  formError.value = ''
  if (pack?.reg) {
    const { id, label, capacity_mah, notes } = pack.reg
    form.value = { mode: 'edit', id, label: label || '', capacity_mah: capacity_mah || 0, notes: notes || '' }
  } else {
    form.value = {
      mode: 'create', lockedSerial: !!pack, serial: pack?.serial || '', label: '', capacity_mah: 0, notes: '',
    }
  }
}

function closeForm() {
  form.value = null
  formError.value = ''
}

async function save() {
  const f = form.value
  saving.value = true
  formError.value = ''
  const body = { label: f.label, capacity_mah: Number(f.capacity_mah) || 0, notes: f.notes }
  try {
    if (f.mode === 'edit') {
      await api.patch(`/batteries/${f.id}`, body)
    } else {
      await api.post('/batteries', { ...body, serial: f.serial })
    }
    await load()
    closeForm()
  } catch (err) {
    const detail = err.response?.data?.detail
    formError.value = typeof detail === 'string' ? detail : 'Could not save – check the fields and try again.'
  } finally {
    saving.value = false
  }
}

async function remove(pack) {
  const name = pack.reg.label || pack.serial
  if (!window.confirm(`Unregister "${name}"? Its flight history is kept.`)) return
  try {
    await api.delete(`/batteries/${pack.reg.id}`)
    await load()
  } catch {
    window.alert('Could not unregister this pack.')
  }
}

function healthClass(pct) {
  if (pct >= 90) return 'good'
  if (pct >= 80) return 'ok'
  if (pct >= 70) return 'warn'
  return 'bad'
}
</script>

<style scoped>
.battery-page { padding: 0 0 40px; }

.page-header {
  display: flex;
  align-items: baseline;
  gap: 16px;
  padding: 16px 24px;
  border-bottom: 1px solid var(--glass-border);
  background: rgba(255, 255, 255, 0.02);
}

.page-title { font-family: var(--font-display); font-size: 14px; letter-spacing: 3px; color: var(--accent-cyan); }
.page-sub   { font-size: 11px; color: var(--text-faint); }

.battery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
  padding: 24px;
}

.battery-card {
  background: var(--glass-bg);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-md);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.battery-card.good { border-color: rgba(34,197,94,0.3); }
.battery-card.ok   { border-color: rgba(245,158,11,0.3); }
.battery-card.warn { border-color: rgba(251,191,36,0.4); }
.battery-card.bad  { border-color: rgba(239,68,68,0.4); }

.card-header { display: flex; justify-content: space-between; align-items: center; }

.serial {
  font-family: var(--font-display);
  font-size: 12px;
  letter-spacing: 1px;
  color: var(--accent-cyan);
}

.health-badge {
  font-size: 9px;
  letter-spacing: 1px;
  padding: 2px 8px;
  border: 1px solid;
  border-radius: 2px;
}

.health-badge.good { border-color: rgba(34,197,94,0.5); color: #4ade80; }
.health-badge.ok   { border-color: rgba(245,158,11,0.5); color: var(--yellow); }
.health-badge.warn { border-color: rgba(251,191,36,0.5); color: #fbbf24; }
.health-badge.bad  { border-color: rgba(239,68,68,0.5);  color: #f87171; }

.health-bar-track {
  height: 4px;
  background: rgba(245,158,11,0.1);
  border-radius: 2px;
  overflow: hidden;
}

.health-bar-fill {
  height: 100%;
  border-radius: 2px;
  transition: width 0.5s;
}

.health-bar-fill.good { background: #22c55e; }
.health-bar-fill.ok   { background: var(--yellow); }
.health-bar-fill.warn { background: #fbbf24; }
.health-bar-fill.bad  { background: var(--red); }

.card-stats {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 8px;
}

.stat-label { font-size: 8px; letter-spacing: 2px; color: var(--text-faint); text-transform: uppercase; margin-bottom: 3px; }
.stat-val   { font-family: var(--font-display); font-size: 16px; color: var(--accent-cyan); }

.cells {
  display: flex;
  gap: 8px;
  align-items: flex-end;
  height: 52px;
}

.cell-vis { display: flex; flex-direction: column; align-items: center; gap: 3px; flex: 1; }

.cell-bar {
  width: 14px;
  height: 40px;
  background: rgba(245,158,11,0.07);
  border: 1px solid var(--border);
  border-radius: 1px;
  overflow: hidden;
  display: flex;
  align-items: flex-end;
}

.cell-fill {
  width: 100%;
  border-radius: 1px;
  transition: height 0.5s;
}

.cell-fill.good { background: #22c55e; }
.cell-fill.ok   { background: var(--amber); }
.cell-fill.warn { background: #fbbf24; }
.cell-fill.bad  { background: var(--red); }

.cell-label { font-size: 8px; color: var(--text-faint); }

.card-footer { font-size: 9px; color: var(--text-faint); letter-spacing: 0.5px; border-top: 1px solid var(--border); padding-top: 8px; }

.empty-state {
  padding: 60px 24px;
  text-align: center;
  color: var(--text-faint);
  font-size: 12px;
  letter-spacing: 2px;
}

.empty-state p { font-size: 11px; margin-top: 10px; letter-spacing: 0; }

/* ── Battery management ─────────────────────────────────────────────── */
.header-action { margin-left: auto; }

.bm-btn {
  font-family: var(--font-display);
  font-size: 10px;
  letter-spacing: 1.5px;
  padding: 6px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--glass-border);
  background: transparent;
  color: var(--text-dim);
  cursor: pointer;
}
.bm-btn:hover { color: var(--text-main); border-color: var(--accent-cyan); }
.bm-btn:disabled { opacity: 0.5; cursor: default; }
.bm-primary { color: var(--accent-cyan); border-color: var(--accent-cyan); }

.bm-form { display: flex; flex-direction: column; gap: 8px; }
.register-form {
  margin: 16px 24px 0;
  padding: 16px;
  background: var(--glass-bg);
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-md);
}
.bm-form-title { font-family: var(--font-display); font-size: 11px; letter-spacing: 2px; color: var(--accent-cyan); }
.bm-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; }
.bm-wide { grid-column: 1 / -1; }
.bm-form label { display: flex; flex-direction: column; gap: 4px; font-size: 8px; letter-spacing: 2px; color: var(--text-faint); }
.bm-form input,
.bm-form textarea {
  font: 12px var(--font-body);
  color: var(--text-main);
  background: rgba(0, 0, 0, 0.15);
  border: 1px solid var(--glass-border);
  border-radius: var(--radius-sm);
  padding: 6px 8px;
  resize: vertical;
}
.bm-form input:disabled { opacity: 0.6; }
.bm-actions { display: flex; gap: 8px; }
.bm-error { font-size: 11px; color: var(--red); }

.bm-notes { font-size: 11px; color: var(--text-dim); white-space: pre-wrap; margin: 0; }

.card-footer { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.bm-links { display: flex; gap: 10px; }
.bm-link {
  background: none;
  border: none;
  padding: 0;
  font-size: 9px;
  letter-spacing: 1px;
  color: var(--accent-cyan);
  cursor: pointer;
}
.bm-link:hover { text-decoration: underline; }
.bm-danger { color: var(--red); }

@media (max-width: 600px) {
  .page-header { flex-wrap: wrap; }
}
</style>
