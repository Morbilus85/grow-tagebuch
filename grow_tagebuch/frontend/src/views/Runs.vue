<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api.js'
import { fmt, today } from '../util.js'

const runs = ref([])
const setups = ref([])
const newRun = ref(null)
const route = useRoute()
const soils = ref([])
const schedules = ref([])
const MEDIUM = { erde: 'Erde', rdwc: 'RDWC (Hydro)' }
const tentOf = (id) => setups.value.find((s) => s.id === id)
// Zeltwechsel belegt das Medium mit der Vorauswahl des Zelts vor
watch(() => newRun.value?.setup_id, (id) => { if (newRun.value && id) newRun.value.medium = tentOf(id)?.medium || 'erde' })
const soilRun = computed(() => runs.value.find((r) => r.soil_id) || {})
async function load() {
  [runs.value, setups.value, soils.value, schedules.value] = await Promise.all([api.get('runs'), api.get('setups'), api.get('soils'), api.get('schedules')])
  if (route.query.neu && !newRun.value) startRun(Number(route.query.zelt) || null)
}
async function createRun() {
  const d = { ...newRun.value }
  if (d.medium === 'rdwc') { d.soil_id = null; d.schedule_id = null }
  const r = await api.post('runs', d)
  location.hash = `#/run/${r.id}/samen`
}
function startRun(setupId = null) {
  const last = runs.value[0] || {}
  // Vorauswahl: gewünschtes Zelt, sonst das erste Zelt ohne aktiven Durchgang
  const busy = new Set(runs.value.filter((r) => r.status === 'aktiv').map((r) => r.setup_id))
  const free = setups.value.filter((s) => s.status !== 'abgebaut').find((s) => !busy.has(s.id))
  const sid = setupId || free?.id || setups.value[0]?.id
  // Erde und Düngeschema vom letzten Erd-Durchgang (RDWC-Durchgänge haben keine)
  newRun.value = { name: '', setup_id: sid, medium: tentOf(sid)?.medium || 'erde', start_date: today(),
    soil_id: soilRun.value.soil_id ?? soils.value[0]?.id ?? null, water_id: last.water_id,
    schedule_id: soilRun.value.schedule_id ?? schedules.value[0]?.id ?? null, light_hours: 20, status: 'aktiv' }
}
onMounted(load)
</script>

<template>
  <main class="page stack-lg">
    <div>
      <router-link to="/mehr" class="small muted">Zurück</router-link>
      <div class="row between" style="margin-top:8px"><h1>Durchgänge</h1><button class="ghost" @click="newRun ? (newRun = null) : startRun()">{{ newRun ? 'Abbrechen' : 'Neuer Durchgang' }}</button></div>
    </div>
    <form v-if="newRun" class="panel stack" @submit.prevent="createRun">
      <div class="grid2">
        <label class="field"><span>Name</span><input v-model="newRun.name" placeholder="automatisch (Sorte – Saison)" /></label>
        <label class="field"><span>Zelt</span><select v-model.number="newRun.setup_id"><option v-for="s in setups.filter((x) => x.status !== 'abgebaut')" :key="s.id" :value="s.id">{{ s.name }}{{ s.status === 'geplant' ? ' (geplant)' : '' }}</option></select></label>
      </div>
      <div class="field"><span>Anbau in</span>
        <div class="row">
          <button v-for="(l, k) in MEDIUM" :key="k" type="button" :class="newRun.medium === k ? 'primary' : 'ghost'" :aria-pressed="newRun.medium === k" @click="newRun.medium = k">{{ l }}</button>
        </div>
      </div>
      <div v-if="newRun.medium === 'erde'" class="grid2">
        <label class="field"><span>Erde</span><select v-model.number="newRun.soil_id"><option v-for="s in soils" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
        <label class="field"><span>Düngeschema</span><select v-model.number="newRun.schedule_id"><option v-for="s in schedules" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
      </div>
      <p v-else class="note info small">RDWC: Statt „Gießen“ gibt es das Reservoir mit CANNA-Aqua-Rechner, Wechseln und Messwerten.</p>
      <p v-if="tentOf(newRun.setup_id) && tentOf(newRun.setup_id).medium !== newRun.medium" class="small muted">
        Abweichend von der Vorauswahl des Zelts ({{ MEDIUM[tentOf(newRun.setup_id).medium] }}) – gilt nur für diesen Durchgang.</p>
      <button class="primary">Weiter zu den Samen</button>
    </form>
    <section class="stack">
      <router-link v-for="r in runs" :key="r.id" :to="`/run/${r.id}`" class="panel row between link">
        <span><strong>{{ r.name }}</strong><br /><span class="small muted">{{ setups.find((s) => s.id === r.setup_id)?.name }} · {{ MEDIUM[r.medium] || 'Erde' }}</span></span><span class="small muted">{{ r.status }}, seit {{ fmt.date(r.start_date) }}</span>
      </router-link>
      <p v-if="!runs.length" class="muted">Noch kein Durchgang.</p>
    </section>
  </main>
</template>

<style scoped>.link { text-decoration: none; }</style>
