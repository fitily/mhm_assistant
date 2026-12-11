<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

defineProps({
  conversations: { type: Array, required: true },
  activeId: { type: String, default: null },
})

const emit = defineEmits(['new', 'select', 'rename', 'delete'])

const MIN_WIDTH = 200
const MAX_WIDTH = 480
const DEFAULT_WIDTH = 270
const WIDTH_KEY = 'mhm_history_width'

function formatDate(timestamp) {
  return new Date(timestamp).toLocaleDateString('fr-FR', {
    day: 'numeric',
    month: 'short',
  })
}

/* ---------- Redimensionnement (poignée sur le bord droit) ---------- */
function clampWidth(value) {
  return Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.round(value)))
}
function readStoredWidth() {
  try {
    const stored = Number(localStorage.getItem(WIDTH_KEY))
    return stored ? clampWidth(stored) : DEFAULT_WIDTH
  } catch {
    return DEFAULT_WIDTH
  }
}
const width = ref(readStoredWidth())
const resizing = ref(false)
let startX = 0
let startWidth = 0

function startResize(event) {
  startX = event.clientX
  startWidth = width.value
  resizing.value = true
  event.currentTarget.setPointerCapture?.(event.pointerId)
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
}
function moveResize(event) {
  if (!resizing.value) return
  width.value = clampWidth(startWidth + event.clientX - startX)
}
function endResize() {
  if (!resizing.value) return
  resizing.value = false
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
  try {
    localStorage.setItem(WIDTH_KEY, String(width.value))
  } catch {
    /* stockage indisponible : la largeur reste valable pour la session */
  }
}
function keyResize(event) {
  const step = event.shiftKey ? 40 : 10
  if (event.key === 'ArrowLeft') width.value = clampWidth(width.value - step)
  else if (event.key === 'ArrowRight') width.value = clampWidth(width.value + step)
  else return
  event.preventDefault()
  try {
    localStorage.setItem(WIDTH_KEY, String(width.value))
  } catch {
    /* ignoré */
  }
}
function resetWidth() {
  width.value = DEFAULT_WIDTH
  try {
    localStorage.setItem(WIDTH_KEY, String(width.value))
  } catch {
    /* ignoré */
  }
}

/* ---------- Menu ⋯, renommage, suppression ---------- */
const menuId = ref(null)
const editingId = ref(null)
const draft = ref('')
const renameError = ref('')
const confirmId = ref(null)
let renameInput = null // champ actif (ref de fonction : le v-for renverrait un tableau)
function setRenameInput(el) {
  renameInput = el
}

function toggleMenu(id) {
  menuId.value = menuId.value === id ? null : id
  confirmId.value = null
}
function closeMenu() {
  menuId.value = null
}
function onDocumentPointer(event) {
  if (!event.target.closest?.('.item-menu, .menu-button')) closeMenu()
}
function onDocumentKey(event) {
  if (event.key === 'Escape') closeMenu()
}
onMounted(() => {
  document.addEventListener('pointerdown', onDocumentPointer)
  document.addEventListener('keydown', onDocumentKey)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocumentPointer)
  document.removeEventListener('keydown', onDocumentKey)
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
})

async function startRename(conversation) {
  closeMenu()
  editingId.value = conversation.id
  draft.value = conversation.title
  renameError.value = ''
  await nextTick()
  renameInput?.focus()
  renameInput?.select()
}
function commitRename(conversation) {
  if (editingId.value !== conversation.id) return
  const title = draft.value.replace(/\s+/g, ' ').trim()
  if (!title) {
    renameError.value = 'Le titre ne peut pas être vide.'
    renameInput?.focus()
    return
  }
  if (title !== conversation.title) emit('rename', { id: conversation.id, title })
  cancelRename()
}
function cancelRename() {
  editingId.value = null
  renameError.value = ''
}
function onRenameBlur(conversation) {
  // Quitter le champ valide un titre correct, ou annule s'il est vide.
  if (editingId.value !== conversation.id) return
  if (draft.value.trim()) commitRename(conversation)
  else cancelRename()
}

function askDelete(conversation) {
  closeMenu()
  confirmId.value = conversation.id
}
function confirmDelete(conversation) {
  confirmId.value = null
  emit('delete', conversation.id)
}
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
      <div
        v-for="conversation in conversations"
        :key="conversation.id"
        class="conversation-row"
        :class="{ active: conversation.id === activeId, editing: editingId === conversation.id }"
      >
        <!-- Renommage en place -->
        <div v-if="editingId === conversation.id" class="rename-box">
          <input
            :ref="setRenameInput"
            v-model="draft"
            class="rename-input"
            type="text"
            maxlength="80"
            aria-label="Nouveau titre de la conversation"
            @keydown.enter.prevent="commitRename(conversation)"
            @keydown.esc.prevent.stop="cancelRename"
            @blur="onRenameBlur(conversation)"
          />
          <span v-if="renameError" class="rename-error" role="alert">{{ renameError }}</span>
        </div>

        <!-- Confirmation de suppression -->
        <div v-else-if="confirmId === conversation.id" class="confirm-box" role="alertdialog" aria-label="Confirmer la suppression">
          <span class="confirm-text">Supprimer cette conversation ?</span>
          <div class="confirm-actions">
            <button type="button" class="btn-cancel" @click="confirmId = null">Annuler</button>
            <button type="button" class="btn-danger" @click="confirmDelete(conversation)">Supprimer</button>
          </div>
        </div>

        <!-- Affichage normal -->
        <template v-else>
          <button
            type="button"
            class="conversation-item"
            :aria-current="conversation.id === activeId ? 'page' : undefined"
            @click="$emit('select', conversation.id)"
            @dblclick="startRename(conversation)"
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
            :aria-expanded="menuId === conversation.id"
            @click.stop="toggleMenu(conversation.id)"
          >
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M12 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm0 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm0 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z"/></svg>
          </button>
          <div v-if="menuId === conversation.id" class="item-menu" role="menu">
            <button type="button" role="menuitem" @click="startRename(conversation)">Renommer</button>
            <button type="button" role="menuitem" class="danger" @click="askDelete(conversation)">Supprimer</button>
          </div>
        </template>
      </div>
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
.history.resizing {
  transition: none;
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
  .conversation-item {
    padding: 7px 6px 7px 9px;
  }
}
</style>
