<script setup>
// Accueil commun aux deux rôles : accès aux espaces et au chat. (Les actualités médicales sont dans /news.)
import { computed } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useChatStore } from '@/stores/chat'
import AppShell from '@/components/layout/AppShell.vue'
import AppIcon from '@/components/ui/AppIcon.vue'

const auth = useAuthStore()
const chat = useChatStore()

// Espace propre à chaque rôle (le router vérifie aussi l'accès).
const WORKSPACES = [
  {
    title: 'Analytics',
    text: 'Explore MHM indicators through interactive dashboards.',
    to: { name: 'analytics' },
    icon: 'chart',
    roles: ['admin'],
  },
  {
    title: 'Medical news',
    text: 'Stay up to date with medical news, research and updates.',
    to: { name: 'news' },
    icon: 'news',
    roles: ['doctor'],
  },
]

const shortcuts = [
  {
    title: 'Want to know the data?',
    text: 'Get statistics about MHM in a simple question.',
    question: 'Give me the number of female patients at MHM.',
    roles: ['admin'],
    icon: 'chart',
  },
  {
    title: 'Want to search any documents?',
    text: 'Find information in the MHM Quality Metrics (QM) documents and get the corresponding sources',
    question: 'What is a pediatric service?',
    roles: ['doctor'],
    icon: 'doc',
  },
  {
    title: "Want to discover iA'mbovo",
    text: "Know who iA'mbovo is.",
    question: 'Who are you?',
    roles: ['admin', 'doctor'],
    icon: 'help',
  },
  {
    title: "Want to use iA'mbovo?",
    text: 'Follow a short step-by-step guide: ask questions, check the sources and get the most out of the assistant.',
    question: 'How do I use you?',
    roles: ['admin', 'doctor'],
    icon: 'guidance',
  },
]

// Chaque profil ne voit que ce qui lui est utile (le backend vérifie aussi les droits).
const workspaces = computed(() => WORKSPACES.filter((w) => w.roles.includes(auth.role)))
const visibleShortcuts = computed(() => shortcuts.filter((s) => s.roles.includes(auth.role)))
</script>

<template>
  <AppShell>
    <section class="welcome">
      <p class="role-chip" v-if="auth.roleLabel">{{ auth.roleLabel }}</p>
      <h1>Welcome {{ auth.displayName }} 👋</h1>
      <p>
        <template v-if="auth.isDoctor">
          Find the latest health updates in <strong>Medical news</strong>, and ask <strong>iA'mbovo</strong> about
          the Quality Metrics (QM) documents any time.
        </template>
        <template v-else>
          Welcome to <strong>iA'mbovo</strong>. Ask about MHM statistics or the Quality Metrics (QM) documents:
          click the blue bubble at the bottom right to chat with the assistant, or choose a question below.
        </template>
      </p>
      <button class="btn" type="button" @click="chat.openFullscreen()">iA'mbovo</button>
    </section>

    <section v-if="workspaces.length" aria-labelledby="workspace-title">
      <h2 id="workspace-title" class="section-title">Your workspace</h2>
      <div class="grid one">
        <RouterLink v-for="w in workspaces" :key="w.title" :to="w.to" class="space">
          <span class="tile-icon"><AppIcon :name="w.icon" :size="24" /></span>
          <span class="space-text">
            <strong>{{ w.title }}</strong>
            <span>{{ w.text }}</span>
          </span>
          <AppIcon name="arrow" :size="20" />
        </RouterLink>
      </div>
    </section>

    <section aria-labelledby="shortcuts-title">
      <h2 id="shortcuts-title" class="section-title">Get started</h2>
      <div class="grid shortcuts">
        <button v-for="s in visibleShortcuts" :key="s.title" class="shortcut" type="button" @click="chat.ask(s.question)">
          <span class="shortcut-head">
            <span class="shortcut-icon"><AppIcon :name="s.icon" :size="22" /></span>
            <span class="shortcut-go" aria-hidden="true"><AppIcon name="arrow" :size="18" /></span>
          </span>
          <strong class="shortcut-title">{{ s.title }}</strong>
          <span class="shortcut-text">{{ s.text }}</span>
          <span class="shortcut-q">
            <AppIcon name="chat" :size="14" />
            <span>« {{ s.question }} »</span>
          </span>
        </button>
      </div>
    </section>
  </AppShell>
</template>

<style scoped src="./HomeView.css"></style>
