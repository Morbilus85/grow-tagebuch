<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import { fmt, say } from '../util.js'
import TentTabs from '../components/TentTabs.vue'
import Reservoir from '../components/Reservoir.vue'
import { current, loadTents, setTent, tent } from '../tent.js'

const route = useRoute()
const router = useRouter()
const runs = ref([])
const runId = ref(null)
const plants = ref([])
const products = ref([])
const sel = ref({}) // plant_id -> {on, liters}
const extras = ref([])
const cans = ref(null)
const meas = ref({})
const busy = ref(false)

const run = computed(() => runs.value.find((r) => r.run.id === runId.value))
const multi = computed(() => tent.list.length > 1)
const tentRuns = computed(() => multi.value ? runs.value.filter((r) => r.run.setup_id === tent.id) : runs.value)
const rdwc = computed(() => run.value?.medium === 'rdwc')
const extraOptions = computed(() => products.value.filter((p) => p.in_stock && !['base', 'ph'].includes(p.kind)
  && !['biobizz_worm_humus', 'neem_cake'].includes(p.key)))

async function load() {
  const [t] = await Promise.all([api.get('today'), loadTents()])
  runs.value = t.runs
  const q = t.runs.find((r) => r.run.id === Number(route.query.run))
  if (q) setTent(q.run.setup_id)
  runId.value = q?.run.id || tentRuns.value[0]?.run.id || null
  products.value = await api.get('products')
  pick()
}
function changeTent() {
  router.replace({ path: '/giessen' })
  runId.value = tentRuns.value[0]?.run.id || null
  pick()
}
function pick() {
  const r = run.value
  if (!r) return
  plants.value = r.plants
  const only = Number(route.query.plant)
  sel.value = Object.fromEntries(r.plants.map((s) => [s.plant.id, {
    on: only ? s.plant.id === only : true,
    liters: ['seedling', 'keimung'].includes(s.phase.phase) ? 0.2 : 1,
  }]))
  cans.value = null
}
function addExtra() { extras.value.push({ product_key: extraOptions.value[0]?.key, per_l: null, application: 'giessen' }) }
async function calc() {
  busy.value = true
  try {
    const volumes = Object.fromEntries(Object.entries(sel.value).filter(([, v]) => v.on && v.liters > 0).map(([k, v]) => [k, v.liters]))
    if (!Object.keys(volumes).length) { say('Mindestens eine Pflanze mit Wassermenge wählen'); return }
    const res = await api.post('feeding/recipe', { run_id: runId.value, volumes, extras: extras.value.filter((e) => e.product_key) })
    for (const c of res) {
      c.items = c.items.map((it) => ({ ...it, on: true, dose: it.per_l, planned_per_l: it.per_l }))
      c.add = { key: '', dose: null }
    }
    cans.value = res
    meas.value = Object.fromEntries(cans.value.map((_, i) => [i, { ph_in: null, ec_in: null, ph_down_ml_total: null, text: '', teas: [] }]))
  } catch (e) { say(e.message) } finally { busy.value = false }
}
// Eingabe ist die Dosis pro Liter, die Kannenmenge wird daraus berechnet
const val = (x) => (x === '' || x === undefined || x === null || Number.isNaN(x) ? null : x)
const inCan = (c, it) => (val(it.dose) === null || !c.total_l) ? null : Math.round(it.dose * c.total_l * 100) / 100
const changed = (it) => it.source !== 'manual' && it.planned_per_l !== null && val(it.dose) !== it.planned_per_l
const addOptions = (c) => products.value.filter((p) => p.in_stock && p.kind !== 'ph' && !c.items.some((it) => it.key === p.key && it.on))
function addItem(c) {
  const p = products.value.find((x) => x.key === c.add.key)
  if (!p) return
  const old = c.items.find((it) => it.key === p.key)
  if (old) { old.on = true; if (val(c.add.dose) !== null) old.dose = c.add.dose }
  else c.items.push({ key: p.key, name: p.name, unit: p.unit, per_l: null, total: null, source: 'manual', note: 'giessen',
    on: true, dose: val(c.add.dose), planned_per_l: null })
  c.add = { key: '', dose: null }
}
function resetItems(c) { c.items = c.items.filter((it) => it.source !== 'manual'); c.items.forEach((it) => { it.on = true; it.dose = it.planned_per_l }) }
async function confirmCan(i) {
  const c = cans.value[i]
  if (c.blocks.length && !confirm('Es gibt gesperrte Zusätze – die wurden aus dem Rezept genommen. Trotzdem eintragen?')) return
  const items = c.items.filter((it) => it.on).map(({ on, dose, ...it }) => ({ ...it, per_l: val(dose), total: inCan(c, { dose }) }))
  const omitted = c.items.filter((it) => !it.on && it.source !== 'manual').map((it) => it.name)
  const { add, ...rest } = c
  await api.post('feeding/confirm', { run_id: runId.value, recipe: { ...rest, items, omitted }, ...meas.value[i] })
  say(`Gießen für ${c.plants.map((p) => p.name).join(', ')} eingetragen`)
  cans.value.splice(i, 1)
  if (!cans.value.length) router.push('/')
}
const stageLabel = (s) => ({ seedling: 'Sämling', veg: 'Wachstum', flush: 'Reife' }[s] || (s ? s.replace('bloom_', 'Blüte-Spalte ') : 'ohne Düngung'))
onMounted(load)
</script>

<template>
  <main class="page stack-lg">
    <TentTabs @change="changeTent" />
    <h1>{{ rdwc ? 'Reservoir' : 'Gießen' }}</h1>

    <div v-if="tentRuns.length > 1">
      <label class="field"><span>Durchgang</span>
        <select v-model.number="runId" @change="pick"><option v-for="r in tentRuns" :key="r.run.id" :value="r.run.id">{{ r.run.name }}</option></select>
      </label>
    </div>
    <div v-if="!run" class="panel empty stack">
      <p class="muted">In {{ current()?.name || 'diesem Zelt' }} läuft noch kein Durchgang.</p>
      <router-link :to="{ path: '/mehr/durchgaenge', query: { neu: 1, zelt: tent.id } }" class="btn primary">Durchgang anlegen</router-link>
    </div>
    <Reservoir v-else-if="rdwc" :run-id="runId" />
    <template v-else>

    <section class="panel stack" v-if="plants.length">
      <h3>Welche Pflanzen, wie viel Wasser?</h3>
      <div v-for="s in plants" :key="s.plant.id" class="row plantrow">
        <label class="row grow"><input type="checkbox" v-model="sel[s.plant.id].on" style="width:auto;min-height:auto" />
          <span>{{ s.plant.name }} <span class="small muted">{{ s.phase.label }}{{ s.phase.day ? ', Tag ' + s.phase.day : '' }}</span></span>
        </label>
        <label class="liters"><input type="number" step="any" min="0" inputmode="decimal" v-model.number="sel[s.plant.id].liters" :disabled="!sel[s.plant.id].on" aria-label="Liter" /><span>l</span></label>
      </div>
    </section>
    <p v-else class="muted">Keine Pflanzen im Durchgang.</p>

    <section class="stack">
      <div class="row between">
        <h3>Eigene Zusätze</h3>
        <button class="ghost" @click="addExtra">Zusatz hinzufügen</button>
      </div>
      <div v-for="(e, i) in extras" :key="i" class="extra">
        <select v-model="e.product_key"><option v-for="p in extraOptions" :key="p.key" :value="p.key">{{ p.name }}</option></select>
        <input type="number" step="any" min="0" inputmode="decimal" placeholder="pro Liter" v-model.number="e.per_l" />
        <select v-model="e.application"><option value="giessen">Gießen</option><option value="spray">Spray</option></select>
        <button class="ghost" @click="extras.splice(i, 1)" aria-label="Entfernen">✕</button>
      </div>
      <p class="small muted" v-if="!extras.length">Optional, z. B. Melasse oder Schachtelhalm. Die App prüft die Regeln.</p>
    </section>

    <button class="primary" :disabled="busy" @click="calc">Rezept berechnen</button>

    <article v-for="(c, i) in cans" :key="i" class="panel stack can">
      <div class="row between">
        <h2>Kanne{{ cans.length > 1 ? ' ' + (i + 1) : '' }}: {{ fmt.vol(c.total_l) }}</h2>
        <span class="chip">{{ stageLabel(c.stage) }}</span>
      </div>
      <p class="small muted">Für {{ c.plants.map((p) => `${p.name} (${fmt.vol(p.volume_l)})`).join(', ') }}</p>

      <p v-for="b in c.blocks" :key="b" class="note bad">{{ b }}</p>
      <p v-for="w in c.warnings" :key="w" class="note warn">{{ w }}</p>

      <table v-if="c.items.length">
        <thead><tr><th></th><th>Produkt</th><th class="r">pro l</th><th class="r">Kanne</th></tr></thead>
        <tbody>
          <tr v-for="it in c.items" :key="it.key" :class="{ off: !it.on }">
            <td class="chk"><input type="checkbox" v-model="it.on" :aria-label="it.name + ' verwenden'" /></td>
            <td>{{ it.name }}<br /><span class="small muted">{{ it.source === 'manual' ? 'selbst hinzugefügt' : it.note }}<template v-if="changed(it) && it.on"> · Rezept: {{ fmt.n(it.planned_per_l, 2) }} {{ it.unit }}/l</template><template v-if="!it.on"> · weggelassen</template></span></td>
            <td class="r"><label class="amt"><input type="number" step="any" min="0" inputmode="decimal" v-model.number="it.dose" :disabled="!it.on"
              :placeholder="it.planned_per_l === null ? '–' : ''" :class="{ edited: changed(it) }" :aria-label="it.name + ' pro Liter'" /><span>{{ it.unit }}/l</span></label></td>
            <td class="r num">{{ inCan(c, it) !== null ? fmt.n(inCan(c, it), 2) + ' ' + it.unit : '–' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="sunken">Nur Wasser.</p>
      <div class="addrow">
        <select v-model="c.add.key"><option value="">+ Produkt …</option><option v-for="p in addOptions(c)" :key="p.key" :value="p.key">{{ p.name }}</option></select>
        <input type="number" step="any" min="0" inputmode="decimal" placeholder="pro Liter" v-model.number="c.add.dose" aria-label="Menge pro Liter" />
        <button class="ghost" :disabled="!c.add.key" @click="addItem(c)">Dazu</button>
      </div>
      <p class="small muted">Haken raus = weglassen, Dosis pro Liter direkt ändern – die Kannenmenge rechnet die App. Abweichungen landen als Notiz im Eintrag.
        <a href="#" v-if="c.items.some((it) => !it.on || changed(it) || it.source === 'manual')" @click.prevent="resetItems(c)">Rezept zurücksetzen</a></p>

      <details v-if="c.skipped.length">
        <summary class="small muted">{{ c.skipped.length }} Produkte aus dem Schema weggelassen</summary>
        <ul class="small"><li v-for="s in c.skipped" :key="s.name">{{ s.name }}: {{ s.reason }}</li></ul>
      </details>
      <ul class="small muted" v-if="c.info.length"><li v-for="x in c.info" :key="x">{{ x }}</li></ul>

      <div v-if="c.suggestions?.length" class="stack">
        <h3>Tees & Top-Dress</h3>
        <label v-for="t in c.suggestions" :key="t.key" class="row tea">
          <input type="checkbox" :value="t.key" v-model="meas[i].teas" />
          <span class="grow">{{ t.name }} <span class="chip" :class="t.due ? 'ok' : ''">{{ t.due ? 'fällig' : 'zuletzt ' + fmt.date(t.last) }}</span><br />
            <span class="small muted">{{ t.summary }} <router-link :to="{ path: '/living-soil', query: { tab: 'tees' } }">Anleitung</router-link></span></span>
        </label>
        <p class="small muted">Anhaken, was du dieser Kanne beigibst – die App merkt sich den Termin.</p>
      </div>

      <div class="sunken stack">
        <p><strong>pH {{ fmt.n(c.ph.target[0]) }}–{{ fmt.n(c.ph.target[1]) }}</strong>
          <span class="small muted"> Leitungswasser pH {{ fmt.n(c.ph.tap_ph) }}</span></p>
        <p class="small" v-if="c.ph.bio_down_ml_per_l">Erfahrungswert Bio-Down: ca. {{ fmt.n(c.ph.bio_down_ml_per_l, 2) }} ml/l, also {{ fmt.n(c.ph.bio_down_ml_per_l * c.total_l, 2) }} ml für diese Kanne.</p>
        <p class="small muted">{{ c.ph.note }} {{ c.ec.note }}</p>
      </div>

      <div class="grid3">
        <label class="field"><span>pH gemessen</span><input type="number" step="any" inputmode="decimal" v-model.number="meas[i].ph_in" /></label>
        <label class="field"><span>EC gemessen</span><input type="number" step="any" inputmode="decimal" v-model.number="meas[i].ec_in" /></label>
        <label class="field"><span>Bio-Down (ml)</span><input type="number" step="any" inputmode="decimal" v-model.number="meas[i].ph_down_ml_total" /></label>
      </div>
      <label class="field"><span>Notiz</span><input v-model="meas[i].text" /></label>
      <button class="primary" @click="confirmCan(i)">Gießen eintragen</button>
    </article>
    </template>
  </main>
</template>

<style scoped>
.plantrow { flex-wrap: nowrap; }
.tea { align-items: flex-start; flex-wrap: nowrap; }
.tea input { margin-top: 4px; }
.liters { display: flex; align-items: center; gap: 6px; width: 110px; }
.extra { display: grid; grid-template-columns: 1fr 96px 96px 44px; gap: 6px; }
.total { font-weight: 600; font-size: 1.15rem; }
.chk { width: 28px; }
.chk input { width: auto; min-height: auto; }
tr.off td:not(.chk) { opacity: .45; text-decoration: line-through; }
.amt { display: inline-flex; align-items: center; gap: 4px; justify-content: flex-end; }
.amt input { width: 58px; padding-left: 4px; padding-right: 4px; text-align: right; font-weight: 600; }
.amt span { font-size: .85em; }
.amt input.edited { border-color: var(--warn, #c90); }
.addrow { display: grid; grid-template-columns: 1fr 96px auto; gap: 6px; }
td.r, th.r { white-space: nowrap; }
@media (max-width: 420px) { .extra { grid-template-columns: 1fr 1fr; } }
</style>
