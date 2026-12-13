<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, photoUrl } from '../api.js'
import { ABORT_REASONS, fmt, LOG_TYPES, PEST, rating, say, today, TRAINING } from '../util.js'
import PhaseBar from '../components/PhaseBar.vue'
import StrainInfo from '../components/StrainInfo.vue'

const route = useRoute()
const router = useRouter()
const s = ref(null)
const logs = ref([])
const edit = ref(false)
const form = ref({})
const big = ref(null)
const training = ref([])
const showAllTraining = ref(false)
const techNames = ref({})
const germMethods = ref([])
const abort = ref(null)
const strain = ref(null)
const chats = ref([])
const AMPEL = { unauffaellig: ['Unauffällig', 'ok'], beobachten: ['Beobachten', 'warn'], handeln: ['Handeln', 'bad'] }
const tp = ref(null) // Umtopfen / Umzug
const targets = ref([])
const substrates = ref([])
const nowLocal = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16)
const chatOf = (l) => (l.tags || []).map((t) => /^ai_chat:(\d+)$/.exec(t)).find(Boolean)?.[1]

async function load() {
  const id = route.params.id
  s.value = await api.get(`plants/${id}`)
  logs.value = await api.get(`logs?plant_id=${id}`)
  chats.value = await api.get(`ai/chats?plant_id=${id}&limit=5`)
  training.value = s.value.phase.day ? await api.get(`plants/${id}/training`) : []
  if (!Object.keys(techNames.value).length) techNames.value = Object.fromEntries((await api.get('training')).map((t) => [t.key, t.name]))
  form.value = { ...s.value.plant, soaked_at: s.value.plant.soaked_at ? s.value.plant.soaked_at.slice(0, 16) : null }
  if (!germMethods.value.length) germMethods.value = (await api.get('germination')).methods
  if (s.value.plant.strain_id && strain.value?.id !== s.value.plant.strain_id) strain.value = await api.get(`strains/${s.value.plant.strain_id}`)
  if (route.query.umtopfen && !tp.value && s.value.plant.status === 'aktiv') openTransplant(!!route.query.umzug)
}
async function openTransplant(move = false) {
  if (tp.value) { tp.value = null; return }
  const [runs, setups, soils] = await Promise.all([api.get('runs'), api.get('setups'), api.get('soils')])
  const name = (id) => setups.find((x) => x.id === id)?.name || '?'
  targets.value = runs.filter((r) => r.status === 'aktiv' && r.id !== s.value.plant.run_id)
    .map((r) => ({ id: r.id, label: `${name(r.setup_id)} – ${r.name}`, nursery: setups.find((x) => x.id === r.setup_id)?.kind === 'anzucht' }))
    .sort((a, b) => a.nursery - b.nursery)
  substrates.value = [...new Set([s.value.plant.substrate, ...soils.map((x) => x.name)].filter(Boolean))]
  const first = targets.value.find((t) => !t.nursery)
  tp.value = { ts: nowLocal(), pot_l_from: s.value.plant.pot_l, pot_l_to: null, pot_height_cm: null, substrate: '',
    move: move && !!first, target_run_id: first?.id || null, text: '' }
}
async function doTransplant() {
  const f = tp.value
  const body = { ts: f.ts ? f.ts + ':00' : null, pot_l_from: f.pot_l_from, pot_l_to: f.pot_l_to, pot_height_cm: f.pot_height_cm,
    substrate: f.substrate, text: f.text, target_run_id: f.move ? f.target_run_id : null }
  try {
    await api.post(`plants/${s.value.plant.id}/transplant`, body)
  } catch (e) { say(e.message); return }
  tp.value = null
  say(body.target_run_id ? `${s.value.plant.name} umgezogen` : `${s.value.plant.name} umgetopft`)
  router.replace({ path: route.path })
  load()
}
async function save() {
  const f = form.value
  if (f.soaked_at && f.soaked_at.length === 16) f.soaked_at += ':00'
  const keys = ['germ_method', 'soaked_at', 'name', 'pot_l', 'substrate', 'pot_height_cm', 'soaked_on', 'planted_on', 'sprouted_on', 'preflower_on', 'flip_on',
    'harvested_on', 'feed_factor', 'mg_deficiency_flag', 'notes', 'status']
  const body = Object.fromEntries(keys.map((k) => [k, f[k] === '' ? null : f[k]]))
  await api.patch(`plants/${s.value.plant.id}`, body)
  edit.value = false
  say('Gespeichert')
  load()
}
async function setDate(field, label) {
  await api.patch(`plants/${s.value.plant.id}`, { [field]: today() })
  await api.post('logs', { plant_id: s.value.plant.id, type: 'phase', text: `${label} am ${fmt.date(today())}` })
  say(`${label} eingetragen`)
  load()
}
async function del(l) {
  if (!confirm(`Eintrag vom ${fmt.dt(l.ts)} löschen?`)) return
  await api.del(`logs/${l.id}`)
  say('Eintrag gelöscht')
  load()
}
async function removePlant() {
  if (!confirm(`${s.value.plant.name} mit allen Einträgen und Fotos löschen?`)) return
  await api.del(`plants/${s.value.plant.id}`)
  router.push('/')
}
async function doAbort() {
  if (!confirm(`${s.value.plant.name} abbrechen? Tagebuch und Fotos bleiben erhalten, die Pflanze verschwindet aus „Heute“.`)) return
  await api.post(`plants/${s.value.plant.id}/abort`, abort.value)
  abort.value = null
  edit.value = false
  say(`${s.value.plant.name} abgebrochen`)
  load()
}
async function reactivate() {
  await api.post(`plants/${s.value.plant.id}/reactivate`)
  say(`${s.value.plant.name} wieder aktiv`)
  load()
}
function summary(l) {
  const parts = []
  if (l.volume_l) parts.push(fmt.vol(l.volume_l))
  if (l.ph_in) parts.push(`pH ${fmt.n(l.ph_in)}`)
  if (l.ec_in) parts.push(`EC ${fmt.n(l.ec_in, 2)}`)
  if (l.ph_runoff) parts.push(`Runoff pH ${fmt.n(l.ph_runoff)}`)
  if (l.technique_key) parts.push(techNames.value[l.technique_key] || l.technique_key)
  if (l.height_cm) parts.push(`Höhe ${fmt.n(l.height_cm, 0)} cm`)
  if (l.nodes) parts.push(`${l.nodes} Nodien`)
  if (l.lamp_distance_cm) parts.push(`Lampe ${fmt.n(l.lamp_distance_cm, 0)} cm`)
  if (l.pot_weight_kg) parts.push(`Topf ${fmt.n(l.pot_weight_kg)} kg`)
  return parts.join(', ')
}
onMounted(load)
</script>

<template>
  <main class="page stack-lg" v-if="s">
    <div>
      <router-link to="/" class="small muted">Zurück zu Heute</router-link>
      <div class="row between" style="margin-top:8px">
        <div>
          <h1>{{ s.plant.name }}</h1>
          <p class="muted">{{ s.strain?.name }}<template v-if="s.strain?.breeder">, {{ s.strain.breeder }}</template></p>
        </div>
        <div class="day num" v-if="s.phase.day"><small>Tag</small>{{ s.phase.day }}</div>
      </div>
      <span class="chip ok">{{ s.phase.label }}</span>
      <p class="small muted" style="margin-top:6px">
        Steht in: <strong>{{ s.location?.setup_name }}</strong><template v-if="s.location?.nursery"> (Anzucht)</template>
        <template v-if="s.plant.pot_l"> · {{ fmt.vol(s.plant.pot_l) }} Topf</template><template v-if="s.plant.substrate"> · {{ s.plant.substrate }}</template>
      </p>
      <PhaseBar v-if="s.phase.day" :phase="s.phase" :sprouted="s.plant.sprouted_on" />
      <p v-if="s.phase.auto_mapping_note" class="small muted" style="margin-top:8px">{{ s.phase.auto_mapping_note }}</p>
    </div>

    <div v-if="s.plant.status !== 'aktiv'" class="note bad row between">
      <span><strong>{{ s.plant.status === 'abgebrochen' ? 'Abgebrochen' : s.plant.status }}</strong>
        <template v-if="s.plant.ended_on"> am {{ fmt.date(s.plant.ended_on) }}</template><template v-if="s.plant.end_reason"> – {{ s.plant.end_reason }}</template></span>
      <button class="ghost small" @click="reactivate">Wieder aktivieren</button>
    </div>

    <router-link v-for="c in s.cases" :key="c.id" :to="`/schaedlinge/${c.id}`" class="note casenote" :class="PEST.statusClass[c.status]">
      <strong>{{ c.name }}</strong> – {{ c.scope === 'zelt' ? 'betrifft das ganze Zelt' : 'betrifft diese Pflanze' }}, {{ PEST.status[c.status] }}
    </router-link>
    <router-link :to="{ path: '/schaedlinge', query: { neu: 1, plant: s.plant.id } }" class="small muted">Befall melden</router-link>

    <section class="panel stack ki">
      <div class="row between">
        <h3>KI</h3>
        <div class="row">
          <router-link class="btn primary" :to="{ path: '/ki/neu', query: { pflanze: s.plant.id } }">Begutachten</router-link>
          <router-link class="btn ghost" :to="{ path: '/ki/neu', query: { pflanze: s.plant.id, art: 'frage' } }">Frage stellen</router-link>
        </div>
      </div>
      <router-link v-for="c in chats" :key="c.id" :to="`/ki/${c.id}`" class="kirow">
        <div class="row between">
          <span class="small"><strong>{{ c.kind === 'check' ? 'Check' : 'Frage' }}</strong> · {{ fmt.dt(c.created_at) }}</span>
          <span v-if="c.busy" class="chip">läuft</span>
          <span v-else-if="AMPEL[c.ampel]" class="chip" :class="AMPEL[c.ampel][1]">{{ AMPEL[c.ampel][0] }}</span>
        </div>
        <p v-if="c.summary" class="small muted">{{ c.summary }}</p>
      </router-link>
    </section>

    <details v-if="strain" class="panel">
      <summary><strong>Sorte: {{ strain.name }}</strong> <span class="small muted">– Steckbrief</span></summary>
      <div style="margin-top:12px" class="stack">
        <StrainInfo :strain="strain" compact />
        <router-link :to="`/sorte/${strain.id}`" class="small muted">Ganzer Steckbrief, Training, Quellen</router-link>
      </div>
    </details>

    <section v-if="s.germination && s.plant.status === 'aktiv'" class="panel stack germ">
      <div class="row between">
        <h3>Keimung<template v-if="s.germination.method_name">: {{ s.germination.method_name }}</template></h3>
        <span class="small muted" v-if="s.germination.elapsed">{{ s.germination.elapsed }}</span>
      </div>
      <p v-if="s.germination.hint">{{ s.germination.hint }}</p>
      <p v-if="s.germination.next_hint" class="small muted">In etwa {{ fmt.n(s.germination.next_in_hours, 0) }} h: {{ s.germination.next_hint }}</p>
      <div class="row">
        <router-link class="btn" :to="s.germination.method_key ? { path: `/keimung/${s.germination.method_key}`, query: { plant: s.plant.id } } : { path: '/keimung', query: { plant: s.plant.id } }">
          {{ s.germination.method_key ? 'Anleitung öffnen' : 'Keimmethode wählen' }}
        </router-link>
      </div>
    </section>

    <div class="row">
      <template v-if="s.plant.status === 'aktiv'">
      <button v-if="!s.plant.planted_on" class="primary" @click="setDate('planted_on', 'Gesetzt')">Heute gesetzt</button>
      <button v-else-if="!s.plant.sprouted_on" class="primary" @click="setDate('sprouted_on', 'Aufgelaufen')">Heute aufgelaufen</button>
      <button v-else-if="!s.plant.preflower_on && s.strain?.auto !== false" @click="setDate('preflower_on', 'Vorblüte')">Vorblüte heute bestätigen</button>
      </template>
      <button v-if="s.plant.status === 'aktiv'" :class="s.location?.nursery ? 'primary' : ''" @click="openTransplant(s.location?.nursery)">
        {{ tp ? 'Umtopfen schließen' : s.location?.nursery ? 'Umtopfen / ins Zelt' : 'Umtopfen / Umzug' }}</button>
      <button class="ghost" @click="edit = !edit">{{ edit ? 'Schließen' : 'Daten bearbeiten' }}</button>
    </div>

    <form v-if="tp" class="panel stack tp" @submit.prevent="doTransplant">
      <h3>Umtopfen / Umzug</h3>
      <label class="field"><span>Zeitpunkt</span><input type="datetime-local" v-model="tp.ts" /></label>
      <div class="grid3">
        <label class="field"><span>Topf bisher (l)</span><input type="number" step="any" min="0" v-model.number="tp.pot_l_from" placeholder="unbekannt" /></label>
        <label class="field"><span>Neuer Topf (l)</span><input type="number" step="any" min="0" v-model.number="tp.pot_l_to" placeholder="gleich" /></label>
        <label class="field"><span>Topfhöhe neu (cm)</span><input type="number" min="0" v-model.number="tp.pot_height_cm" placeholder="gleich" /></label>
      </div>
      <label class="field"><span>Substrat</span><input v-model="tp.substrate" list="substrates" :placeholder="s.plant.substrate || 'z. B. Floragard + Wurmhumus'" />
        <datalist id="substrates"><option v-for="x in substrates" :key="x" :value="x" /></datalist></label>
      <label class="row"><input type="checkbox" v-model="tp.move" :disabled="!targets.length" style="width:auto;min-height:auto" />
        Umzug in einen anderen Durchgang (z. B. Anzuchtbox → Zelt)</label>
      <label v-if="tp.move" class="field"><span>Ziel</span>
        <select v-model="tp.target_run_id"><option v-for="t in targets" :key="t.id" :value="t.id">{{ t.label }}</option></select></label>
      <p v-if="!targets.length" class="small muted">Kein anderer aktiver Durchgang – für einen Umzug zuerst im Zielzelt einen Durchgang anlegen.</p>
      <p v-if="tp.move" class="small muted">Das ganze Tagebuch der Pflanze zieht mit, die Tage seit Auflaufen bleiben gleich.</p>
      <label class="field"><span>Notiz</span><input v-model="tp.text" placeholder="z. B. Wurzeln schon am Rand, Ballen fest" /></label>
      <div class="row between">
        <button type="button" class="ghost" @click="tp = null">Abbrechen</button>
        <button class="primary">Speichern</button>
      </div>
    </form>

    <form v-if="edit" class="panel stack" @submit.prevent="save">
      <label class="field"><span>Name</span><input v-model="form.name" /></label>
      <div class="grid2">
        <label class="field"><span>Keimmethode</span>
          <select v-model="form.germ_method"><option :value="null">Keine Angabe</option><option v-for="g in germMethods" :key="g.key" :value="g.key">{{ g.name }}</option></select>
        </label>
        <label class="field"><span>Einweichen gestartet</span><input type="datetime-local" v-model="form.soaked_at" /></label>
      </div>
      <div class="grid3">
        <label class="field"><span>Eingeweicht</span><input type="date" v-model="form.soaked_on" /></label>
        <label class="field"><span>Gesetzt</span><input type="date" v-model="form.planted_on" /></label>
        <label class="field"><span>Aufgelaufen</span><input type="date" v-model="form.sprouted_on" /></label>
      </div>
      <div class="grid3">
        <label class="field"><span>Vorblüte bestätigt</span><input type="date" v-model="form.preflower_on" /></label>
        <label class="field"><span>Umstellung 12/12</span><input type="date" v-model="form.flip_on" /></label>
        <label class="field"><span>Geerntet</span><input type="date" v-model="form.harvested_on" /></label>
      </div>
      <div class="grid3">
        <label class="field"><span>Topf (l)</span><input type="number" step="any" v-model.number="form.pot_l" /></label>
        <label class="field"><span>Topfhöhe (cm)</span><input type="number" v-model.number="form.pot_height_cm" /></label>
        <label class="field"><span>Substrat</span><input v-model="form.substrate" /></label>
        <label class="field"><span>Düngefaktor</span><input type="number" step="any" min="0" max="1.5" v-model.number="form.feed_factor" /></label>
      </div>
      <label class="row"><input type="checkbox" v-model="form.mg_deficiency_flag" style="width:auto;min-height:auto" />
        Magnesium-Mangel beobachtet (CalMag vorziehen)</label>
      <label class="field"><span>Notizen</span><textarea v-model="form.notes"></textarea></label>
      <div class="row between">
        <div class="row">
          <button type="button" class="danger" v-if="s.plant.status === 'aktiv'" @click="abort = abort ? null : { reason: '' }">Pflanze abbrechen</button>
          <button type="button" class="danger" @click="removePlant">Löschen</button>
        </div>
        <button class="primary">Speichern</button>
      </div>
      <p class="small muted">Abbrechen beendet die Pflanze, Tagebuch und Fotos bleiben erhalten. Löschen entfernt alles endgültig.</p>
    </form>

    <section v-if="abort" class="panel stack">
      <h3>{{ s.plant.name }} abbrechen</h3>
      <div class="row">
        <button v-for="r in ABORT_REASONS" :key="r" type="button" class="chip" :class="{ bad: abort.reason === r }" @click="abort.reason = r">{{ r }}</button>
      </div>
      <label class="field"><span>Grund</span><input v-model="abort.reason" placeholder="z. B. zu tief gesetzt, kein Trieb" /></label>
      <div class="row between">
        <button type="button" class="ghost" @click="abort = null">Zurück</button>
        <button type="button" class="danger" @click="doAbort">Endgültig abbrechen</button>
      </div>
    </section>

    <div v-if="s.space.height_cm" class="panel stack">
      <h3>Platz bis zur Lampe</h3>
      <div class="grid3">
        <div><p class="small muted">Höhe</p><p class="num" style="font-size:1.4rem">{{ fmt.n(s.space.height_cm, 0) }} cm</p></div>
        <div><p class="small muted">Max. Abstand</p><p class="num" style="font-size:1.4rem">{{ fmt.n(s.space.max_distance_cm, 0) }} cm</p></div>
        <div><p class="small muted">Wachstum</p><p class="num" style="font-size:1.4rem">{{ s.space.growth_cm_per_day ? fmt.n(s.space.growth_cm_per_day) + ' cm/Tag' : '–' }}</p></div>
      </div>
      <p v-for="m in s.space.messages" :key="m" class="note" :class="rating[s.space.status] || 'info'">{{ m }}</p>
    </div>

    <section v-if="training.length" class="stack">
      <div class="row between">
        <h2>Training</h2>
        <router-link to="/training" class="small muted">Alle Techniken</router-link>
      </div>
      <p v-if="!s.nodes" class="small muted">Tipp: Nodien unter „Höhe“ eintragen, dann wird der richtige Zeitpunkt genauer.</p>
      <template v-for="t in training" :key="t.key">
        <router-link v-if="showAllTraining || ['jetzt', 'warten'].includes(t.status)" :to="{ path: `/training/${t.key}`, query: { plant: s.plant.id } }"
                     class="trow" :class="t.status">
          <div class="row between">
            <strong>{{ t.name }}</strong>
            <span class="chip" :class="TRAINING.status[t.status]">{{ t.status_label }}</span>
          </div>
          <p v-for="r in t.reasons" :key="r" class="small muted">{{ r }}</p>
        </router-link>
      </template>
      <button class="ghost" @click="showAllTraining = !showAllTraining">{{ showAllTraining ? 'Nur passende zeigen' : 'Alle Techniken mit Bewertung zeigen' }}</button>
    </section>

    <section class="stack">
      <div class="row between">
        <h2>Tagebuch</h2>
        <router-link class="btn primary" :to="{ path: '/eintrag', query: { plant: s.plant.id } }">Neuer Eintrag</router-link>
      </div>
      <p v-if="!logs.length" class="muted">Noch keine Einträge.</p>
      <article v-for="l in logs" :key="l.id" class="entry">
        <div class="row between">
          <div>
            <strong>{{ LOG_TYPES[l.type] || (l.type === 'phase' ? 'Phase' : l.type) }}</strong>&nbsp;
            <span class="small muted">{{ fmt.dt(l.ts) }}</span>
          </div>
          <div class="row">
            <router-link v-if="l.type === 'ai_check' && chatOf(l)" :to="`/ki/${chatOf(l)}`" class="btn ghost mini">Gespräch</router-link>
            <router-link v-else :to="`/eintrag/${l.id}`" class="btn ghost mini">Bearbeiten</router-link>
            <button class="ghost mini" @click="del(l)">Löschen</button>
          </div>
        </div>
        <p v-if="summary(l)" class="num">{{ summary(l) }}</p>
        <p v-if="l.products?.length" class="small">
          <span v-for="p in l.products" :key="p.product_key" class="chip" style="margin:2px 4px 2px 0">
            {{ p.name || p.product_key }} {{ p.amount !== null && p.amount !== undefined ? fmt.n(p.amount) + ' ' + (p.unit || 'ml') : '' }}
          </span>
        </p>
        <p v-if="l.text" style="white-space:pre-wrap">{{ l.text }}</p>
        <div v-if="l.photos.length" class="thumbs">
          <img v-for="ph in l.photos" :key="ph" :src="photoUrl(ph, true)" alt="Foto" @click="big = ph" />
        </div>
      </article>
    </section>

    <div v-if="big" class="lightbox" @click="big = null" role="dialog" aria-label="Foto">
      <img :src="photoUrl(big)" alt="Foto groß" />
    </div>
  </main>
</template>

<style scoped>
.day { font-size: 3.2rem; font-weight: 600; line-height: .9; color: var(--leaf); text-align: right; }
.day small { display: block; font-size: .8rem; color: var(--muted); font-weight: 500; line-height: 1.4; }
.mini { min-height: 34px; padding: 4px 10px; font-size: .875rem; }
.casenote { display: block; text-decoration: none; }
.ki { border-color: var(--leaf); }
.kirow { display: block; text-decoration: none; color: inherit; border-left: 3px solid var(--line); padding: 2px 0 4px 12px; }
.germ { border-color: var(--leaf); }
.tp { border-color: var(--leaf); }
.trow { display: block; text-decoration: none; border-left: 3px solid var(--line); padding: 4px 0 6px 12px; }
.trow.jetzt { border-color: var(--leaf); }
.trow.warten { border-color: var(--amber); }
.trow.vorbei, .trow.bald, .trow.nicht_empfohlen { opacity: .7; }
.entry { border-left: 3px solid var(--line); padding: 2px 0 10px 12px; }
.entry > * + * { margin-top: 6px; }
.lightbox { position: fixed; inset: 0; z-index: 30; background: rgba(0, 0, 0, .9); display: flex; align-items: center; justify-content: center; }
.lightbox img { max-width: 100%; max-height: 100%; }
.thumbs img { cursor: zoom-in; }
</style>
