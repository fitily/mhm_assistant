<script setup>
// Espace « Analytics » de l'administrateur : tableaux de bord Superset intégrés.
//  - le catalogue vient du backend (/v1/superset/dashboards)
//  - le dashboard affiché est dans le store (stores/dashboards.js) : le chat peut l'ouvrir, le changer
//    ou le fermer ; l'URL (?d=clé) le reflète (lien partageable, retour arrière)
//  - composables/useSupersetEmbed monte le dashboard dans <DashboardViewport>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useDashboardStore } from '@/stores/dashboards'
import AppShell from '@/components/layout/AppShell.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import StatTile from '@/components/ui/StatTile.vue'
import DashboardSwitcher from '@/components/analytics/DashboardSwitcher.vue'
import DashboardViewport from '@/components/analytics/DashboardViewport.vue'
import { useSupersetEmbed } from '@/composables/useSupersetEmbed'
import { getDashboardSync, listDashboards, SUPERSET_LIVE } from '@/services/analytics'
import { listKpis } from '@/services/kpis'
import { formatNumber, formatTrend } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const dash = useDashboardStore()

const dashboards = ref([])
const listState = ref('loading') // loading | ready | error
const listError = ref('')
const viewport = ref(null)

// Synchronisation avec Superset : la liste est relue toute seule (ajout, renommage, suppression de dashboards).
const SYNC_INTERVAL_MS = 35_000
const sync = ref({ source: 'superset', synced_at: null, stale: false })
const syncWarning = computed(() => {
  if (!sync.value.stale) return ''
  const when = sync.value.synced_at ? new Date(sync.value.synced_at * 1000).toLocaleString() : 'unknown'
  return `The dashboard list could not be refreshed from Superset (last sync: ${when}). It may be out of date.`
})
let syncTimer = null

// Indicateurs clés (GET /v1/kpis). Un indicateur en panne s'affiche « Unavailable » sans bloquer les autres.
const kpis = ref([])
const kpiState = ref('loading') // loading | ready | error
const KPI_SKELETON = ['new_obstetrical_7d', 'dentists_7d', 'pediatric_last_month']

async function loadKpis() {
  kpiState.value = 'loading'
  try {
    kpis.value = await listKpis({ token: auth.token })
    kpiState.value = 'ready'
  } catch (err) {
    if (err?.status === 401) auth.logout()
    kpiState.value = 'error'
  }
}
const trendDirection = (kpi) => (kpi.delta_percent > 0 ? 'up' : kpi.delta_percent < 0 ? 'down' : 'flat')

const embed = useSupersetEmbed({ getToken: () => auth.token, onUnauthorized: () => auth.logout() })

const urlKey = computed(() => (typeof route.query.d === 'string' ? route.query.d : null))
const selectedKey = computed(() => dash.current)
const selected = computed(() => dashboards.value.find((d) => d.key === dash.current) || null)
const selectedRevision = computed(() => {
  const dashboard = selected.value
  return dashboard
    ? { key: dashboard.key, details: JSON.stringify([dashboard.changed_on, dashboard.title, dashboard.tags, dashboard.charts]) }
    : null
})

const viewportState = computed(() => {
  if (listState.value !== 'ready') return listState.value
  if (dash.closed && !dash.current) return 'closed'
  if (!selected.value) return 'empty'
  if (!selected.value.available) return 'coming-soon'
  return embed.state.value === 'idle' ? 'loading' : embed.state.value
})
const viewportMessage = computed(() => (listState.value === 'error' ? listError.value : embed.error.value))

// Pastille d'état de la liaison avec Superset
const connection = computed(() => {
  if (!SUPERSET_LIVE) return { on: false, text: 'Demo mode: Superset not connected' }
  if (viewportState.value === 'ready') return { on: true, text: 'Connected to Superset' }
  if (viewportState.value === 'error') return { on: false, text: 'Superset unavailable' }
  return { on: false, text: 'Connecting to Superset…' }
})

async function load() {
  listState.value = 'loading'
  listError.value = ''
  try {
    dashboards.value = await listDashboards({ token: auth.token })
    listState.value = 'ready'
    loadSync()
  } catch (err) {
    if (err?.status === 401) auth.logout()
    listError.value = err?.message || ''
    listState.value = 'error'
  }
}

async function loadSync() {
  try {
    sync.value = await getDashboardSync({ token: auth.token })
  } catch {
    /* l'état de synchro est un plus : son échec ne bloque pas la page */
  }
}

// Relecture silencieuse (sans écran de chargement) : nouveaux dashboards, noms modifiés, dashboards supprimés.
async function refreshList() {
  if (!SUPERSET_LIVE || document.hidden) return
  if (listState.value !== 'ready') {
    await load()
    return
  }
  try {
    dashboards.value = await listDashboards({ token: auth.token })
    await loadSync()
    reconcileSelection()
  } catch (err) {
    if (err?.status === 401) auth.logout()
    else sync.value = { ...sync.value, stale: true } // backend injoignable : on garde la liste mais on prévient
  }
}

// Le dashboard affiché a-t-il été supprimé dans Superset ? On passe au premier restant. Liste vide au départ ? On ouvre le premier.
function reconcileSelection() {
  if (dash.current && !dashboards.value.some((d) => d.key === dash.current)) {
    const next = dashboards.value[0]?.key
    if (next) dash.open(next, { remember: false })
    else dash.current = null
  } else if (!dash.current) {
    initSelection()
  }
}

async function showSelected() {
  await nextTick()
  const el = viewport.value?.mountEl
  const d = selected.value
  if (d?.available && el) embed.mount(d, el)
  else embed.reset()
}

function retry() {
  if (listState.value === 'error') load()
  else showSelected()
}

function select(key) {
  dash.open(key)
}

// Au chargement du catalogue : lien direct (?d=) > dernier dashboard ouvert > le premier.
function initSelection() {
  if (dash.closed) return
  const wanted = urlKey.value ?? dash.current ?? dashboards.value[0]?.key
  if (wanted && wanted !== dash.current) dash.open(wanted, { remember: false })
}

// Le store pilote l'affichage ; l'URL suit.
watch([() => dash.current, listState], () => {
  if (listState.value !== 'ready') return
  showSelected()
})
watch(selectedRevision, (current, previous) => {
  if (current && previous && current.key === previous.key && current.details !== previous.details) showSelected()
})
watch(
  () => dash.current,
  (key) => {
    if (key === urlKey.value || (!key && urlKey.value === null)) return
    const { d: _ignored, ...rest } = route.query
    router.replace({ query: key ? { ...rest, d: key } : rest })
  },
)
// Retour arrière / lien modifié à la main
watch(urlKey, (key) => {
  if (key && key !== dash.current && listState.value === 'ready') dash.open(key)
})
watch(listState, (state) => {
  if (state === 'ready') initSelection()
})

onMounted(() => {
  dash.closed = false // une nouvelle visite de la page ne reste pas « fermée »
  load()
  loadKpis()
  syncTimer = setInterval(refreshList, SYNC_INTERVAL_MS)
  document.addEventListener('visibilitychange', refreshList) // retour sur l'onglet : liste remise à jour tout de suite
})
onBeforeUnmount(() => {
  clearInterval(syncTimer)
  document.removeEventListener('visibilitychange', refreshList)
})
</script>

<template>
  <AppShell>
    <PageHeader
      eyebrow="Administration"
      title="Analytics"
      subtitle="Explore MHM indicators through interactive dashboards."
    >
      <template #actions>
        <span class="status" :class="{ on: connection.on }"><i aria-hidden="true" />{{ connection.text }}</span>
      </template>
    </PageHeader>

    <p v-if="syncWarning" class="sync-warning" role="status">{{ syncWarning }}</p>

    <!-- Indicateurs clés : calculés par le backend (GET /v1/kpis) -->
    <section class="kpis" aria-label="Key indicators" :aria-busy="kpiState === 'loading'">
      <template v-if="kpiState === 'ready'">
        <StatTile
          v-for="kpi in kpis"
          :key="kpi.key"
          :label="kpi.label"
          :value="kpi.error ? '—' : formatNumber(kpi.value)"
          :hint="kpi.hint"
          :trend="formatTrend(kpi.delta_percent)"
          :trend-direction="trendDirection(kpi)"
          :error="kpi.error"
          :placeholder="kpi.value === null && !kpi.error"
        />
      </template>
      <template v-else-if="kpiState === 'error'">
        <StatTile v-for="key in KPI_SKELETON" :key="key" label="Indicator" value="—" hint="Unavailable" error />
      </template>
      <template v-else>
        <StatTile v-for="key in KPI_SKELETON" :key="key" label="Loading…" hint=" " placeholder />
      </template>
    </section>

    <section class="board" aria-label="Dashboards">
      <DashboardSwitcher
        v-if="dashboards.length"
        :dashboards="dashboards"
        :model-value="selectedKey"
        @update:model-value="select"
      />
      <DashboardViewport
        ref="viewport"
        :state="viewportState"
        :title="selected?.title"
        :message="viewportMessage"
        @retry="retry"
      />
    </section>
  </AppShell>
</template>

<style scoped>
.status {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 999px;
  background: var(--warning-bg);
  color: var(--warning);
  font-size: 0.82rem;
  font-weight: 600;
}
.status i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}
.status.on {
  background: var(--success-bg);
  color: var(--success);
}
.sync-warning {
  margin: 0 0 16px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--warning-bg);
  color: var(--warning);
  font-size: 0.88rem;
  font-weight: 600;
}
.kpis {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 22px;
}
.board {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
@media (max-width: 900px) {
  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 480px) {
  .kpis {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
