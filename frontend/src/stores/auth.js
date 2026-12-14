import { defineStore } from 'pinia'
import * as api from '@/services/api'
import { ROLE_ADMIN, ROLE_DOCTOR, roleLabel } from '@/utils/roles'

const KEY = 'mhm_auth'

// La session est gardée dans sessionStorage : propre à chaque onglet. Avec localStorage (partagé par tous les onglets du
// navigateur), se connecter en « doctor » dans un onglet remplaçait la connexion « admin » d'un autre onglet.
// L'ancienne entrée partagée est supprimée : sinon un jeton resterait indéfiniment lisible par tous les onglets.
try {
  localStorage.removeItem(KEY)
} catch {
  /* stockage indisponible : sans effet */
}

function load() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY)) || null
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => {
    const saved = load()
    return { token: saved?.token || null, user: saved?.user || null }
  },
  getters: {
    isAuthenticated: (state) => !!state.token,
    displayName: (state) => state.user?.name || state.user?.email || 'Utilisateur',
    // Nom pour s'adresser à l'utilisateur : « Dr Finiavana » pour un médecin (sans doubler un « Dr » déjà présent dans le
    // nom), le nom seul pour un autre profil. Vide si le nom est inconnu (l'e-mail n'est pas affiché dans un message d'accueil).
    greetingName: (state) => {
      const name = (state.user?.name || '').trim()
      if (!name) return ''
      const alreadyTitled = /^dr\.?(\s|$)/i.test(name)
      return state.user?.role === ROLE_DOCTOR && !alreadyTitled ? `Dr ${name}` : name
    },
    role: (state) => state.user?.role || null,
    isAdmin: (state) => state.user?.role === ROLE_ADMIN,
    isDoctor: (state) => state.user?.role === ROLE_DOCTOR,
    roleLabel: (state) => roleLabel(state.user?.role),
  },
  actions: {
    async login(username, password) {
      const { token, user } = await api.login(username.trim(), password)
      this.token = token
      this.user = user
      sessionStorage.setItem(KEY, JSON.stringify({ token, user }))
    },
    logout() {
      this.token = null
      this.user = null
      sessionStorage.removeItem(KEY)
    },
  },
})
