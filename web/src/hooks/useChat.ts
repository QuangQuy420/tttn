"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ApiError, eraseChats, getLatestChat, sendChatMessage } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { ChatMessage } from "@/types/chat";

interface UseChatResult {
  isSignedIn: boolean;
  messages: ChatMessage[];
  // The question being answered, shown until the saved one comes back.
  pendingQuestion: string | null;
  isLoading: boolean;
  error: string | null;
  // Resolves to false when the question could not be answered (the caller keeps its text).
  send: (message: string) => Promise<boolean>;
  // Erases the conversation on the server too. Resolves to false when that failed.
  erase: () => Promise<boolean>;
}

function subscribeToAuth(onChange: () => void): () => void {
  window.addEventListener("auth-change", onChange);
  return () => window.removeEventListener("auth-change", onChange);
}

// State of the assistant window. The last conversation is loaded the first time the window is
// open (`isOpen`) for the signed-in user.
export function useChat(isOpen: boolean): UseChatResult {
  const token = useSyncExternalStore(subscribeToAuth, getAccessToken, () => null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const loadedTokenRef = useRef<string | null>(null);
  // Bumped on sign-in/out and erasing: a response from before that is dropped, so one user's
  // answer never shows up in another user's window.
  const sessionRef = useRef(0);

  const reset = useCallback(() => {
    sessionRef.current += 1;
    setMessages([]);
    setConversationId(null);
    setPendingQuestion(null);
    setIsLoading(false);
    setError(null);
  }, []);

  useEffect(() => {
    async function load() {
      if (loadedTokenRef.current !== null && loadedTokenRef.current !== token) {
        loadedTokenRef.current = null;
        reset();
      }
      if (!isOpen || !token || loadedTokenRef.current === token) return;

      loadedTokenRef.current = token;
      const session = sessionRef.current;
      setIsLoading(true);
      try {
        const conversation = await getLatestChat(token);
        if (session !== sessionRef.current) return;
        setMessages(conversation.messages);
        setConversationId(conversation.conversationId);
      } catch (err) {
        if (session !== sessionRef.current) return;
        setError(err instanceof ApiError ? err.message : "Không tải được cuộc trò chuyện cũ.");
      }
      setIsLoading(false);
    }

    void load();
  }, [isOpen, token, reset]);

  const send = useCallback(
    async (message: string) => {
      if (!token) return false;
      const session = sessionRef.current;
      setError(null);
      setPendingQuestion(message);
      try {
        const result = await sendChatMessage(token, message, conversationId);
        if (session !== sessionRef.current) return true;
        setConversationId(result.conversationId);
        setMessages((current) => [...current, result.userMessage, result.answer]);
        setPendingQuestion(null);
        return true;
      } catch (err) {
        if (session !== sessionRef.current) return false;
        setPendingQuestion(null);
        setError(err instanceof ApiError ? err.message : "Không gửi được câu hỏi, bạn thử lại nhé.");
        return false;
      }
    },
    [token, conversationId],
  );

  const erase = useCallback(async () => {
    if (!token) return false;
    const session = sessionRef.current;
    setError(null);
    try {
      await eraseChats(token);
    } catch (err) {
      if (session === sessionRef.current) {
        setError(err instanceof ApiError ? err.message : "Chưa xoá được cuộc trò chuyện.");
      }
      return false;
    }
    if (session === sessionRef.current) reset();
    return true;
  }, [token, reset]);

  return {
    isSignedIn: token !== null,
    messages,
    pendingQuestion,
    isLoading,
    error,
    send,
    erase,
  };
}
