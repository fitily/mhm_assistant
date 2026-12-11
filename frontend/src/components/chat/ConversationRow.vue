<script setup>
import { nextTick, ref } from 'vue'

const props = defineProps({
  conversation: { type: Object, required: true },
  active: { type: Boolean, default: false },
  menuOpen: { type: Boolean, default: false },
})
const emit = defineEmits(['select', 'rename', 'delete', 'toggle-menu', 'close-menu'])

const editing = ref(false)
const confirming = ref(false)
const draft = ref('')
const error = ref('')
const input = ref(null)

function formatDate(timestamp) {
  return new Date(timestamp).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
}

async function startRename() {
  emit('close-menu')
  editing.value = true
  draft.value = props.conversation.title
  error.value = ''
  await nextTick()
  input.value?.focus()
  input.value?.select()
}
function cancelRename() {
  editing.value = false
  error.value = ''
}
function commitRename() {
  if (!editing.value) return
  const title = draft.value.replace(/\s+/g, ' ').trim()
  if (!title) {
    error.value = 'Le titre ne peut pas être vide.'
    input.value?.focus()
    return
  }
  if (title !== props.conversation.title) emit('rename', { id: props.conversation.id, title })
  cancelRename()
}
function onBlur() {
  // Quitter le champ valide un titre correct, ou annule s'il est vide.
  if (!editing.value) return
  if (draft.value.trim()) commitRename()
  else cancelRename()
}
function askDelete() {
  emit('close-menu')
  confirming.value = true
}
function confirmDelete() {
  confirming.value = false
  emit('delete', props.conversation.id)
}
</script>

<template>
  <div class="conversation-row" :class="{ active, editing }">
    <div v-if="editing" class="rename-box">
      <input
        ref="input"
        v-model="draft"
        class="rename-input"
        type="text"
        maxlength="80"
        aria-label="Nouveau titre de la conversation"
        @keydown.enter.prevent="commitRename"
        @keydown.esc.prevent.stop="cancelRename"
        @blur="onBlur"
      />
      <span v-if="error" class="rename-error" role="alert">{{ error }}</span>
    </div>

    <div v-else-if="confirming" class="confirm-box" role="alertdialog" aria-label="Confirmer la suppression">
      <span class="confirm-text">Supprimer cette conversation ?</span>
      <div class="confirm-actions">
        <button type="button" class="btn-cancel" @click="confirming = false">Annuler</button>
        <button type="button" class="btn-danger" @click="confirmDelete">Supprimer</button>
      </div>
    </div>

    <template v-else>
      <button
        type="button"
        class="conversation-item"
        :aria-current="active ? 'page' : undefined"
        @click="emit('select', conversation.id)"
        @dblclick="startRename"
      >
        <span class="conversation-title">{{ conversation.title }}</span>
        <time :datetime="new Date(conversation.updatedAt).toISOString()">
          {{ formatDate(conversation.updatedAt) }}
        </time>
      </button>
      <button
        type="button"
        class="menu-button"
        :aria-label="`Actions pour ${conversation.title}`"
        aria-haspopup="menu"
        :aria-expanded="menuOpen"
        @click.stop="emit('toggle-menu', conversation.id)"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M12 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm0 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm0 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z"/></svg>
      </button>
      <div v-if="menuOpen" class="item-menu" role="menu">
        <button type="button" role="menuitem" @click="startRename">Renommer</button>
        <button type="button" role="menuitem" class="danger" @click="askDelete">Supprimer</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.conversation-row {
  position: relative;
  display: flex;
  align-items: center;
  border: 1px solid transparent;
  border-radius: 10px;
}
.conversation-row:hover {
  background: var(--mhm-blue-50);
}
.conversation-row.active {
  border-color: var(--mhm-blue-100);
  background: var(--mhm-blue-50);
}
.conversation-item {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 6px 10px 11px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  text-align: left;
}
.conversation-title {
  overflow: hidden;
  color: var(--text);
  font-size: 0.86rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.conversation-item time {
  color: var(--muted);
  font-size: 0.72rem;
}
.menu-button {
  flex: none;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  margin-right: 4px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  opacity: 0;
}
.conversation-row:hover .menu-button,
.conversation-row.active .menu-button,
.menu-button:focus-visible,
.menu-button[aria-expanded='true'] {
  opacity: 1;
}
.menu-button:hover {
  background: var(--mhm-blue-100);
  color: var(--mhm-slate);
}
/* Écrans tactiles : pas de survol, le bouton ⋯ reste visible. */
@media (hover: none) {
  .menu-button {
    opacity: 1;
  }
}
.item-menu {
  position: absolute;
  top: calc(100% - 4px);
  right: 6px;
  z-index: 5;
  min-width: 150px;
  display: flex;
  flex-direction: column;
  padding: 5px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  box-shadow: var(--shadow-lg);
}
.item-menu button {
  padding: 10px 12px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--text);
  font-size: 0.85rem;
  text-align: left;
}
.item-menu button:hover {
  background: var(--mhm-blue-50);
}
.item-menu button.danger {
  color: var(--danger);
}
.item-menu button.danger:hover {
  background: var(--danger-bg);
}
.rename-box,
.confirm-box {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px;
}
.rename-input {
  width: 100%;
  box-sizing: border-box;
  padding: 8px 9px;
  border: 1px solid var(--mhm-blue);
  border-radius: 8px;
  background: var(--surface);
  color: var(--text);
  font: inherit;
  font-size: 0.86rem;
}
.rename-error {
  color: var(--danger);
  font-size: 0.74rem;
}
.confirm-text {
  color: var(--text);
  font-size: 0.82rem;
  font-weight: 600;
}
.confirm-actions {
  display: flex;
  gap: 6px;
}
.confirm-actions button {
  flex: 1;
  padding: 8px 6px;
  border-radius: 8px;
  font-size: 0.8rem;
  font-weight: 600;
}
.btn-cancel {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
}
.btn-danger {
  border: 1px solid var(--danger);
  background: var(--danger);
  color: #fff;
}

@media (max-width: 640px) {
  .conversation-item {
    padding: 7px 6px 7px 9px;
  }
}
</style>
