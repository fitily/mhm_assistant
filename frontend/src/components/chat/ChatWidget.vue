<script setup>
import { computed, ref } from 'vue'
import { useChatStore } from '@/stores/chat'
import { useMediaQuery } from '@/composables/useMediaQuery'
import ChatHeader from './ChatHeader.vue'
import ChatHistorySidebar from './ChatHistorySidebar.vue'
import ChatConversation from './ChatConversation.vue'

const chat = useChatStore()
// L'état vit dans le store : une commande du chat (ex. ouvrir un dashboard) peut repasser en mode bulle.
const isFullscreen = computed({
  get: () => chat.fullscreen,
  set: (value) => {
    chat.fullscreen = value
  },
})

// Historique des conversations : masqué par défaut, ouvert à la demande par l'icône de l'en-tête (comme Claude.ai).
// Il existe en plein écran (ordinateur) et sur mobile, où le panneau occupe déjà tout l'écran ; sur mobile il s'ouvre
// en tiroir par-dessus la conversation.
const isMobile = useMediaQuery('(max-width: 640px)')
const historyAvailable = computed(() => isFullscreen.value || isMobile.value)
const historyOpen = ref(false)
const showHistory = computed(() => historyAvailable.value && historyOpen.value)
const closeHistory = () => (historyOpen.value = false)
// Sur mobile, choisir ou créer une conversation referme le tiroir pour montrer la conversation.
const afterPick = () => {
  if (isMobile.value) closeHistory()
}
function newConversation() {
  chat.startConversation()
  afterPick()
}
function selectConversation(id) {
  chat.selectConversation(id)
  afterPick()
}

function handleEscape() {
  if (showHistory.value && isMobile.value) {
    closeHistory()
    return
  }
  if (isFullscreen.value && !isMobile.value) {
    isFullscreen.value = false
    return
  }
  chat.minimize()
}
</script>

<template>
  <div class="chat-root">
    <Transition name="pop">
      <section
        v-if="chat.isOpen"
        class="panel"
        :class="{ fullscreen: isFullscreen }"
        role="dialog"
        aria-label="iA'mbovo"
        @keydown.esc="handleEscape"
      >
        <ChatHeader
          :fullscreen="isFullscreen"
          :show-fullscreen-toggle="!isMobile"
          :show-history-toggle="historyAvailable"
          :history-open="showHistory"
          @toggle-history="historyOpen = !historyOpen"
          @minimize="chat.minimize()"
          @toggle-fullscreen="isFullscreen = !isFullscreen"
          @close="chat.closeCurrent()"
        />
        <div class="layout" :class="{ fullscreen: isFullscreen }">
          <Transition name="fade">
            <div v-if="showHistory && isMobile" class="history-backdrop" aria-hidden="true" @click="closeHistory"></div>
          </Transition>
          <Transition :name="isMobile ? 'drawer' : 'history-slide'">
            <ChatHistorySidebar
              v-if="showHistory"
              :drawer="isMobile"
              :conversations="chat.conversationHistory"
              :active-id="chat.activeConversationId"
              @new="newConversation"
              @select="selectConversation"
              @rename="chat.renameConversation($event.id, $event.title)"
              @delete="chat.removeFromHistory($event)"
              @close="closeHistory"
            />
          </Transition>
          <ChatConversation :fullscreen="isFullscreen" />
        </div>
      </section>
    </Transition>

    <button
      class="launcher"
      :class="{ hidden: chat.isOpen }"
      type="button"
      :aria-expanded="chat.isOpen"
      aria-label="Ouvrir iA'mbovo"
      @click="chat.toggle()"
    >
      <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true"><path fill="currentColor" d="M4 2h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H8l-5 4V4a2 2 0 0 1 1-2Zm3 6v2h10V8H7Zm0 4v2h7v-2H7Z"/></svg>
      <span v-if="chat.unread" class="badge" aria-label="Nouveau message">{{ chat.unread }}</span>
    </button>
  </div>
</template>

<style scoped src="./ChatWidget.css"></style>
