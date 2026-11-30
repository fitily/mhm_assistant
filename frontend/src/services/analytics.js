// Point d'entrée unique des données « analytics » (tableaux de bord Superset).
//
//  - Mode réel : le catalogue et les jetons invités viennent du backend (/v1/superset/..., admin uniquement).
//    Le navigateur ne reçoit qu'un jeton invité limité à UN dashboard et de courte durée : jamais de secret.
//  - Mode démonstration (VITE_MOCK_AUTH=true) : trois emplacements vides, aucun appel réseau.
import { fetchDashboards, fetchDashboardSync, fetchGuestAccess, isMockAuth } from './api'

export const SUPERSET_LIVE = !isMockAuth

const PLACEHOLDER_DASHBOARDS = [
  { key: 'dashboard-1', title: 'Dashboard 1', description: 'Reserved slot', available: false },
  { key: 'dashboard-2', title: 'Dashboard 2', description: 'Reserved slot', available: false },
  { key: 'dashboard-3', title: 'Dashboard 3', description: 'Reserved slot', available: false },
]

/** @returns {Promise<Array<{key:string,title:string,description:string,available:boolean}>>} */
export async function listDashboards({ token } = {}) {
  if (isMockAuth) return PLACEHOLDER_DASHBOARDS
  return fetchDashboards({ token })
}

/** État de la synchronisation avec Superset : la liste peut-elle être périmée ? */
export async function getDashboardSync({ token } = {}) {
  if (isMockAuth) return { source: 'superset', synced_at: null, stale: false, count: PLACEHOLDER_DASHBOARDS.length }
  return fetchDashboardSync({ token })
}

/** Jeton invité + informations d'intégration pour le dashboard `key`. */
export function requestGuestAccess({ key, token }) {
  return fetchGuestAccess({ key, token })
}
