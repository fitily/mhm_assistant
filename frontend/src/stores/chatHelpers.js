import * as api from '@/services/api'

// Utilitaires du store de chat : conversations, titres, lecture du sessionStorage.
export const KEY = 'mhm_chat'
export const MAX_CONVERSATIONS = 20
export const MAX_MESSAGES_PER_CONVERSATION = 100
export const MAX_TITLE_LENGTH = 80
export const EMPTY_MESSAGES = []
let counter = 0

export const newId = () => `m${Date.now()}-${counter++}`
export const newSessionId = () =>
  globalThis.crypto?.randomUUID?.() || `s${Date.now()}-${Math.random().toString(16).slice(2)}`

export function titleFromMessages(messages) {
  const firstQuestion = messages.find((message) => message.role === 'user')?.content?.trim()
  if (!firstQuestion) return 'Nouvelle conversation'
  const title = firstQuestion.replace(/\s+/g, ' ')
  return title.length > 60 ? `${title.slice(0, 59).trimEnd()}…` : title
}

export function makeConversation(sessionId = newSessionId(), messages = []) {
  return {
    id: sessionId,
    sessionId,
    title: titleFromMessages(messages),
    titleLocked: false, // true : titre choisi par l'utilisateur (le titre automatique ne le remplace plus)
    messages: messages.slice(-MAX_MESSAGES_PER_CONVERSATION),
    updatedAt: messages.at(-1)?.time || Date.now(),
  }
}

export function load() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY))
    if (Array.isArray(saved?.conversations)) {
      const conversations = saved.conversations
        .filter((conversation) =>
          conversation && typeof conversation.id === 'string'
          && Array.isArray(conversation.messages))
        .map((conversation) => {
          const messages = conversation.messages.slice(-MAX_MESSAGES_PER_CONVERSATION)
          return {
            id: conversation.id,
            sessionId: typeof conversation.sessionId === 'string'
              ? conversation.sessionId
              : conversation.id,
            title: typeof conversation.title === 'string' && conversation.title.trim()
              ? conversation.title
              : titleFromMessages(messages),
            titleLocked: conversation.titleLocked === true,
            messages,
            updatedAt: Number(conversation.updatedAt) || Date.now(),
          }
        })
        .sort((a, b) => b.updatedAt - a.updatedAt)
        .slice(0, MAX_CONVERSATIONS)
      const activeId = conversations.some(
        (conversation) => conversation.id === saved.activeConversationId,
      )
        ? saved.activeConversationId
        : conversations[0]?.id || null
      return { conversations, activeConversationId: activeId }
    }

    if (Array.isArray(saved?.messages) && (saved.messages.length || saved.sessionId)) {
      const conversation = makeConversation(
        typeof saved.sessionId === 'string' ? saved.sessionId : newSessionId(),
        saved.messages,
      )
      return { conversations: [conversation], activeConversationId: conversation.id }
    }
  } catch {
    return { conversations: [], activeConversationId: null }
  }
  return { conversations: [], activeConversationId: null }
}

export function appendMessage(conversation, message) {
  conversation.messages.push(message)
  if (conversation.messages.length > MAX_MESSAGES_PER_CONVERSATION) {
    conversation.messages.splice(0, conversation.messages.length - MAX_MESSAGES_PER_CONVERSATION)
  }
}

export function clearRemoteSession(sessionId, token) {
  if (sessionId) api.clearSession({ sessionId, token })
}
