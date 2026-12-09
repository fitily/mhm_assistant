// Point d'entrée unique des données « analytics » (tableaux de bord Superset).
//
//  - Mode réel : le catalogue et les jetons invités viennent du backend (/v1/superset/..., admin uniquement).
//    Le navigateur ne reçoit qu'un jeton invité limité à UN dashboard et de courte durée : jamais de secret.
//  - Mode démonstration (VITE_MOCK_AUTH=true) : aucun dashboard Superset simulé ni appel réseau.
import { fetchDashboards, fetchDashboardSync, fetchGuestAccess, isMockAuth } from './api'

export const SUPERSET_LIVE = !isMockAuth

/** @returns {Promise<Array<{key:string,title:string,description:string,available:boolean}>>} */
export async function listDashboards({ token } = {}) {
  if (isMockAuth) return []
  return fetchDashboards({ token })
}

/** État de la synchronisation avec Superset : la liste peut-elle être périmée ? */
export async function getDashboardSync({ token } = {}) {
  if (isMockAuth) return { source: 'superset', synced_at: null, stale: false, count: 0 }
  return fetchDashboardSync({ token })
}

/** Jeton invité + informations d'intégration pour le dashboard `key`. */
export function requestGuestAccess({ key, token }) {
  return fetchGuestAccess({ key, token })
}
