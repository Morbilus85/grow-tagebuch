<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, photoUrl } from '../api.js'
import { fmt, LOG_TYPES, milestone, PEST, rating, say, setMilestone } from '../util.js'
import PhaseBar from '../components/PhaseBar.vue'
import ClimateStrip from '../components/ClimateStrip.vue'
import TentTabs from '../components/TentTabs.vue'
import { current, loadTents, tent } from '../tent.js'

const data = ref(null)
const err = ref('')
let timer
// Bei mehreren Zelten nur das gewählte Zelt zeigen
const multi = computed(() => tent.list.length > 1)
const shown = computed(() => !data.value ? [] : multi.value ? data.value.runs.filter((r) => r.run.setup_id === tent.id) : data.value.runs)
const rdwc = (r) => r.medium === 'rdwc'

async function load() {
  try { [data.value] = await Promise.all([api.get('today'), loadTents()]); err.value = '' } catch (e) { err.value = e.message }
}
async function done(t) {
  await api.post(`tasks/${t.id}/done`)
  say(`„${t.title}“ erledigt`)
  load()
}
async function mark(s, m) {
  if (!confirm(`${s.plant.name} ${m.confirm}?`)) return
  await setMilestone(api, s.plant, m)
  say(`${s.plant.name}: ${m.label} eingetragen`)
  load()
}
onMounted(() => { load(); timer = setInterval(load, 60000) })
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <main class="page wide stack-lg">
    <p v-if="err" class="note bad">Daten konnten nicht geladen werden: {{ err }}</p>
    <TentTabs />
    <template v-if="data">
      <div v-if="multi && !shown.length" class="panel empty stack">
        <h2>Kein aktiver Durchgang in {{ current()?.name }}</h2>
        <p class="muted">Das Zelt läuft, aber es gibt noch keinen Durchgang mit Pflanzen.</p>
        <router-link :to="{ path: '/mehr/durchgaenge', query: { neu: 1, zelt: tent.id } }" class="btn primary">Durchgang anlegen</router-link>
      </div>
      <div v-else-if="!data.runs.length" class="panel empty stack">
        <h2>Kein aktiver Durchgang</h2>
        <p class="muted">Lege unter <router-link to="/mehr/durchgaenge">Mehr → Durchgänge</router-link> einen Durchgang an.</p>
      </div>

      <section v-for="r in shown" :key="r.run.id" class="stack">
        <div class="row between">
          <div>
            <h1>{{ r.run.name }}</h1>
            <p class="small muted"><template v-if="r.setup">{{ r.setup.name }} · </template>{{ fmt.dateLong(data.date) }}, Licht {{ r.run.light_hours }}/{{ 24 - r.run.light_hours }}</p>
          </div>
          <router-link :to="`/run/${r.run.id}`" class="btn ghost small">Bearbeiten</router-link>
        </div>
        <p v-if="data.legal && data.legal.status !== 'ok'" class="note" :class="data.legal.status === 'ueber' ? 'bad' : 'warn'">
          {{ data.legal.living_plants }} von {{ data.legal.plant_limit }} erlaubten Pflanzen
          ({{ data.legal.adults }} Erwachsene × 3 nach KCanG){{ data.legal.status === 'ueber' ? ' – Grenze überschritten.' : '.' }}
        </p>

        <router-link v-for="c in r.cases" :key="c.id" :to="`/schaedlinge/${c.id}`" class="note case" :class="PEST.statusClass[c.status]">
          <strong>{{ c.name }}</strong> – {{ PEST.scope(c, r.plants.map((s) => s.plant)) }}, {{ PEST.status[c.status] }}
          <span v-if="c.next_task" class="small muted"><br />Nächster Schritt {{ fmt.date(c.next_task.due_on) }}: {{ c.next_task.title }}</span>
        </router-link>

        <div v-if="r.nursery" class="panel nursery small">
          <strong>Anzuchtbox</strong><template v-if="r.setup?.lamp"> · {{ r.setup.lamp }}</template>
          · Licht {{ fmt.n(r.run.light_hours, 0) }}/{{ fmt.n(24 - r.run.light_hours, 0) }} ab {{ r.run.light_on_time }} Uhr
          <span class="muted"><br />Keine Sensoren – Klima und Licht prüft die App hier nicht. Fertige Pflanzen über „Ins Zelt“ umziehen.</span>
        </div>
        <template v-else>
          <ClimateStrip :climate="r.climate" :light="r.light" :setup-id="r.run.setup_id" :run-id="r.run.id" />
          <p v-for="m in r.light.messages" :key="m" class="note warn small">{{ m }}</p>
        </template>

        <router-link v-if="r.reservoir" :to="{ path: '/giessen', query: { run: r.run.id } }" class="panel res">
          <div class="row between"><strong>Reservoir</strong>
            <span class="chip" :class="r.reservoir.change_due_in == null ? '' : r.reservoir.change_due_in <= 0 ? 'bad' : 'ok'">
              {{ r.reservoir.days_since_change == null ? 'noch kein Ansatz' : r.reservoir.change_due_in <= 0 ? 'Wechsel fällig' : `Wechsel in ${r.reservoir.change_due_in} d` }}</span></div>
          <p v-if="r.reservoir.last" class="small num">EC {{ fmt.n(r.reservoir.last.ec, 2) }} · pH {{ fmt.n(r.reservoir.last.ph) }} · Wasser {{ fmt.n(r.reservoir.live_water_temp ?? r.reservoir.last.water_temp) }} °C
            <span class="muted">({{ fmt.dt(r.reservoir.last.ts) }})</span></p>
          <p v-for="m in r.reservoir.messages" :key="m" class="small" style="color:var(--amber)">{{ m }}</p>
        </router-link>

        <div v-if="r.tasks.length" class="panel stack">
          <h3>Fällig</h3>
          <div v-for="t in r.tasks" :key="t.id" class="row between">
            <span>{{ t.title }}</span>
            <button class="ghost" @click="done(t)">Erledigt</button>
          </div>
        </div>

        <div v-if="!r.plants.length" class="panel empty stack">
          <h2>{{ r.nursery ? 'Nichts in der Anzucht' : 'Noch keine Pflanzen' }}</h2>
          <p class="muted">Trage deine Samen ein – mit Datum Einweichen, Gesetzt und Aufgelaufen.</p>
          <router-link :to="`/run/${r.run.id}`" class="btn primary">Pflanze anlegen</router-link>
        </div>

        <div class="plants">
        <article v-for="s in r.plants" :key="s.plant.id" class="panel plant">
          <div class="headrow">
          <router-link :to="`/pflanze/${s.plant.id}`" class="head">
            <div class="day num" v-if="s.phase.day">
              <small>Tag</small>{{ s.phase.day }}
            </div>
            <div class="grow">
              <h2>{{ s.plant.name }}</h2>
              <p class="small muted">{{ s.strain?.name }}</p>
              <span class="chip ok">{{ s.phase.label }}</span>
            </div>
            <img v-if="s.last_photo_id" :src="photoUrl(s.last_photo_id, true)" alt="" class="thumb" />
          </router-link>
          <button v-if="milestone(s.plant, s.phase, s.strain?.auto !== false)" class="milestone"
                  @click="mark(s, milestone(s.plant, s.phase, s.strain?.auto !== false))">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>
            {{ milestone(s.plant, s.phase, s.strain?.auto !== false).label }}
          </button>
          </div>

          <PhaseBar v-if="s.phase.day" :phase="s.phase" :sprouted="s.plant.sprouted_on" />

          <ul class="todo">
            <li v-for="a in s.actions" :key="a">{{ a }}</li>
            <li v-for="m in s.space.messages" :key="m" :class="rating[s.space.status]">{{ m }}</li>
          </ul>

          <p v-if="s.germination?.next_hint" class="small muted">In etwa {{ fmt.n(s.germination.next_in_hours, 0) }} h: {{ s.germination.next_hint }}</p>
          <router-link v-if="s.germination && !s.germination.method_key" class="btn small" :to="{ path: '/keimung', query: { plant: s.plant.id } }">Keimmethode wählen</router-link>

          <div v-if="s.training_now?.length || s.training_wait" class="training">
            <span class="small muted">Training jetzt möglich:</span>
            <router-link v-for="t in s.training_now" :key="t.key" :to="{ path: `/training/${t.key}`, query: { plant: s.plant.id } }"
                         class="chip" :class="t.priority ? 'ok' : ''">{{ t.name }}</router-link>
            <p v-if="s.training_wait" class="small" style="color:var(--amber)">{{ s.training_wait.reason }}</p>
          </div>

          <router-link v-if="s.last_log" :to="`/pflanze/${s.plant.id}`" class="small muted lastlog">
            Letzter Eintrag: {{ LOG_TYPES[s.last_log.type] || 'Notiz' }}, {{ fmt.dt(s.last_log.ts) }}<template v-if="s.last_log.text"> – {{ s.last_log.text }}</template>
          </router-link>
          <p v-if="s.plant.pot_l || s.plant.substrate" class="small muted">
            {{ s.plant.pot_l ? fmt.vol(s.plant.pot_l) + ' Topf' : '' }}{{ s.plant.pot_l && s.plant.substrate ? ' · ' : '' }}{{ s.plant.substrate }}
          </p>
          <p class="small muted" v-if="s.last_watering && !rdwc(r)">
            Zuletzt gegossen {{ s.last_watering.days_ago === 0 ? 'heute' : s.last_watering.days_ago === 1 ? 'gestern' : `vor ${s.last_watering.days_ago} Tagen` }}
            ({{ fmt.vol(s.last_watering.volume_l) }})
          </p>

          <div class="row actions">
            <router-link class="btn primary" :to="{ path: '/giessen', query: { run: r.run.id, plant: s.plant.id } }">{{ rdwc(r) ? 'Reservoir' : 'Gießen' }}</router-link>
            <router-link class="btn" :to="{ path: '/eintrag', query: { plant: s.plant.id, type: 'observation', photo: 1 } }">Foto</router-link>
            <router-link class="btn" :to="{ path: '/eintrag', query: { plant: s.plant.id, type: 'measurement' } }">Höhe</router-link>
            <router-link class="btn" :to="{ path: '/eintrag', query: { plant: s.plant.id } }">Eintrag</router-link>
          </div>
          <router-link v-if="r.nursery" class="btn move" :to="{ path: `/pflanze/${s.plant.id}`, query: { umtopfen: 1, umzug: 1 } }">Ins Zelt umziehen …</router-link>
        </article>
        </div>
      </section>

      <router-link v-if="data.runs.length && !multi" to="/mehr/durchgaenge?neu=1" class="panel add">
        <span class="plus">+</span><span><strong>Weiterer Durchgang</strong><br /><span class="small muted">z. B. im zweiten Zelt</span></span>
      </router-link>
    </template>
  </main>
</template>

<style scoped>
.res { display: block; text-decoration: none; }
.nursery { border-color: var(--leaf); line-height: 1.5; }
.move { margin-top: 8px; border-color: var(--leaf); color: var(--leaf); }
.res p { margin: 4px 0 0; }
.add { display: flex; gap: 14px; align-items: center; text-decoration: none; border-style: dashed; }
.add .plus { font-size: 1.8rem; line-height: 1; color: var(--leaf); width: 32px; text-align: center; }
.plants { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; align-items: start; }
.plant { display: flex; flex-direction: column; }
.plant .actions { margin-top: auto; padding-top: 12px; }
.headrow { display: flex; gap: 10px; align-items: flex-start; }
.headrow .head { flex: 1; min-width: 0; }
.milestone { flex: none; border-color: var(--leaf); color: var(--leaf); font-weight: 600; padding: 8px 12px; }
.milestone svg { width: 18px; height: 18px; }
.plant .head { display: flex; gap: 14px; align-items: flex-start; text-decoration: none; }
.day { font-size: 3.2rem; font-weight: 600; line-height: .9; min-width: 64px; color: var(--leaf); }
.day small { display: block; font-size: .8rem; font-weight: 500; color: var(--muted); line-height: 1.4; }
.thumb { width: 64px; height: 64px; object-fit: cover; border-radius: 10px; }
.training { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 4px 0 8px; }
.training .chip { text-decoration: none; }
.case { display: block; text-decoration: none; }
.lastlog { display: block; margin: 4px 0; }
.todo { margin: 12px 0 8px; padding-left: 18px; }
.todo li { margin: 4px 0; }
.todo li.warn { color: var(--amber); }
.todo li.bad { color: var(--alarm); font-weight: 600; }
.actions { margin-top: 12px; }
.actions .btn { flex: 1; min-width: 0; padding: 10px 8px; }
</style>
