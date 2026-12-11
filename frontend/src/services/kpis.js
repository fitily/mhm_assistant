// Indicateurs clés de la page Analytics (admin) : valeurs calculées par le backend (GET /v1/kpis).
//  - Mode réel : le backend compte dans la base ; le navigateur ne reçoit que des nombres.
//  - Mode démonstration (VITE_MOCK_AUTH=true) : trois tuiles vides, aucun appel réseau.
import { fetchKpis, isMockAuth } from './api'

const DEMO_KPIS = [
  { key: 'new_obstetrical_7d', label: 'Obstetrical Consultations (Last 7 Days)', value: null, hint: 'Demo mode', delta_percent: null, error: false },
  { key: 'dentists_7d', label: 'Dental Consultations (Last 7 Days)', value: null, hint: 'Demo mode', delta_percent: null, error: false },
  { key: 'pediatric_last_month', label: 'Pediatric Consultations (Last Complete Month)', value: null, hint: 'Demo mode', delta_percent: null, error: false },
]

/** @returns {Promise<Array<{key:string,label:string,value:number|null,hint:string,delta_percent:number|null,error:boolean}>>} */
export async function listKpis({ token } = {}) {
  if (isMockAuth) return DEMO_KPIS
  return fetchKpis({ token })
}
