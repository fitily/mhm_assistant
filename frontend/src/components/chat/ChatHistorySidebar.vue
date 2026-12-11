<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import ConversationRow from './ConversationRow.vue'
import { MAX_WIDTH, MIN_WIDTH, useSidebarResize } from '@/composables/useSidebarResize'

defineProps({
  conversations: { type: Array, required: true },
  activeId: { type: String, default: null },
})
defineEmits(['new', 'select', 'rename', 'delete'])

const { width, resizing, startResize, moveResize, endResize, keyResize, resetWidth } = useSidebarResize()

// Un seul menu ⋯ ouvert à la fois ; il se ferme au clic ailleurs ou avec Échap.
const menuId = ref(null)
const toggleMenu = (id) => (menuId.value = menuId.value === id ? null : id)
const closeMenu = () => (menuId.value = null)
const onPointer = (event) => {
  if (!event.target.closest?.('.item-menu, .menu-button')) closeMenu()
}
const onKey = (event) => {
  if (event.key === 'Escape') closeMenu()
}
onMounted(() => {
  document.addEventListener('pointerdown', onPointer)
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointer)
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <aside
    class="history"
    :class="{ resizing }"
    :style="{ '--history-width': width + 'px' }"
    aria-label="Historique des conversations"
  >
    <div class="history-heading">
      <h2>Conversations</h2>
      <button type="button" class="new-chat" @click="$emit('new')">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6V5Z"/></svg>
        New
      </button>
    </div>

    <p v-if="!conversations.length" class="empty-history">
      Your conversations appear here.
    </p>
    <nav v-else class="conversation-list" aria-label="Conversations précédentes">
      <ConversationRow
        v-for="conversation in conversations"
        :key="conversation.id"
        :conversation="conversation"
        :active="conversation.id === activeId"
        :menu-open="menuId === conversation.id"
        @select="$emit('select', $event)"
        @rename="$emit('rename', $event)"
        @delete="$emit('delete', $event)"
        @toggle-menu="toggleMenu"
        @close-menu="closeMenu"
      />
    </nav>

    <div
      class="resize-handle"
      role="separator"
      aria-orientation="vertical"
      aria-label="Redimensionner l'historique"
      tabindex="0"
      :aria-valuemin="MIN_WIDTH"
      :aria-valuemax="MAX_WIDTH"
      :aria-valuenow="width"
      @pointerdown.prevent="startResize"
      @pointermove="moveResize"
      @pointerup="endResize"
      @pointercancel="endResize"
      @keydown="keyResize"
      @dblclick="resetWidth"
    ></div>
  </aside>
</template>

<style scoped>
.history {
  position: relative;
  flex: none;
  width: var(--history-width, 270px);
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 22px 14px;
  border-right: 1px solid var(--border);
  background: var(--surface);
}
.history-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 18px;
}
.history-heading h2 {
  margin: 0;
  color: var(--mhm-slate);
  font-size: 0.95rem;
}
.new-chat {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 9px;
  border: 1px solid var(--mhm-blue-100);
  border-radius: 9px;
  background: var(--mhm-blue-50);
  color: var(--mhm-slate);
  font-size: 0.8rem;
  font-weight: 600;
}
.new-chat:hover {
  border-color: var(--mhm-blue);
}
.empty-history {
  margin: 0;
  color: var(--muted);
  font-size: 0.85rem;
}
.conversation-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 5px;
  min-height: 0;
  overflow-y: auto;
}
.resize-handle {
  position: absolute;
  top: 0;
  right: -4px;
  bottom: 0;
  z-index: 6;
  width: 9px;
  cursor: col-resize;
  touch-action: none;
}
.resize-handle::after {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: 4px;
  width: 2px;
  background: transparent;
  transition: background 0.15s;
}
.resize-handle:hover::after,
.resize-handle:focus-visible::after,
.history.resizing .resize-handle::after {
  background: var(--mhm-blue);
}

@media (max-width: 640px) {
  .history {
    width: 100%;
    height: 170px;
    padding: 12px 14px;
    border-right: 0;
    border-bottom: 1px solid var(--border);
  }
  .resize-handle {
    display: none; /* redimensionnement désactivé sur mobile */
  }
  .history-heading {
    margin-bottom: 8px;
  }
  .conversation-list {
    gap: 2px;
  }
}
</style>
