const OPEN_CHAT_EVENT = "open-chat";

// Lets any part of the storefront (e.g. the footer) open the floating AI assistant.
export function openChat(): void {
  window.dispatchEvent(new Event(OPEN_CHAT_EVENT));
}

export function onOpenChat(listener: () => void): () => void {
  window.addEventListener(OPEN_CHAT_EVENT, listener);
  return () => window.removeEventListener(OPEN_CHAT_EVENT, listener);
}
