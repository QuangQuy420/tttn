"use client";

import Link from "next/link";
import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { useChat } from "@/hooks/useChat";
import { onOpenChat } from "@/lib/chat-events";
import { formatPriceVnd } from "@/lib/format/price";
import { formatFrameShapeVi } from "@/lib/labels";
import { findPersonalData } from "@/lib/personal-data";
import type { ChatMessage, ChatProduct, ChatStockStatus } from "@/types/chat";

const MAX_MESSAGE_LENGTH = 500;

const SUGGESTIONS = [
  "Mặt tròn hợp gọng nào?",
  "Kính đen dưới 1 triệu còn hàng",
  "Chính sách bảo hành thế nào?",
];

// Floating AI assistant of the storefront (bottom right). Needs a signed-in user: the free Gemini
// quota is shared by the whole shop, so questions are limited per user.
export function ChatWidget() {
  const [isOpen, setIsOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const { isSignedIn, messages, pendingQuestion, isLoading, error, send, erase } =
    useChat(isOpen);
  const personalData = findPersonalData(draft);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => onOpenChat(() => setIsOpen(true)), []);

  useEffect(() => {
    if (isOpen) inputRef.current?.focus();
  }, [isOpen, isSignedIn]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages, pendingQuestion, error, isOpen]);

  function close() {
    setIsOpen(false);
    toggleRef.current?.focus();
  }

  function handleErase() {
    if (window.confirm("Xoá toàn bộ cuộc trò chuyện và sở thích kính đã nhớ?")) void erase();
  }

  async function submit(text: string) {
    const message = text.trim();
    if (findPersonalData(message).length > 0) return;
    if (!message || pendingQuestion !== null || isLoading) return;
    setDraft("");
    // Keep a question that failed, unless the user already typed something else.
    if (!(await send(message))) setDraft((current) => current || message);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(draft);
  }

  function handleInputKeyDown(event: KeyboardEvent) {
    // `isComposing`: Enter that only confirms a Vietnamese input-method word must not send.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit(draft);
    }
  }

  return (
    <div className="chat-widget">
      {isOpen && (
        <section
          id="chat-widget-panel"
          className="chat-widget__panel"
          aria-label="Trợ lý tư vấn kính"
          onKeyDown={(event) => event.key === "Escape" && close()}
        >
          <header className="chat-widget__header">
            <h2 className="chat-widget__title">Trợ lý tư vấn kính</h2>
            {messages.length > 0 && (
              <button
                type="button"
                className="chat-widget__header-button"
                onClick={handleErase}
                disabled={pendingQuestion !== null}
              >
                Xoá cuộc trò chuyện
              </button>
            )}
            <button
              type="button"
              className="chat-widget__header-button"
              onClick={close}
              aria-label="Đóng khung chat"
            >
              ✕
            </button>
          </header>

          {!isSignedIn ? (
            <div className="chat-widget__signed-out">
              <p>Bạn đăng nhập để chat với trợ lý nhé.</p>
              <Link href="/login" className="btn btn--primary">
                Đăng nhập
              </Link>
            </div>
          ) : (
            <>
              <div ref={logRef} className="chat-widget__log" role="log" aria-live="polite">
                {isLoading && <p className="chat-widget__hint">Đang tải cuộc trò chuyện...</p>}
                {!isLoading && messages.length === 0 && pendingQuestion === null && (
                  <div className="chat-widget__welcome">
                    <p>
                      Chào bạn! Mình giúp tìm kính theo giá, dáng, màu, hãng, xem còn hàng không và
                      giải đáp chính sách bảo hành, đổi trả.
                    </p>
                    {SUGGESTIONS.map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        className="chat-widget__suggestion"
                        onClick={() => void submit(suggestion)}
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                )}
                {messages.map((message) => (
                  <Message key={message.id} message={message} />
                ))}
                {pendingQuestion !== null && (
                  <>
                    <p className="chat-widget__bubble chat-widget__bubble--user">
                      {pendingQuestion}
                    </p>
                    <p className="chat-widget__hint">Đang tìm kính cho bạn...</p>
                  </>
                )}
                {error && (
                  <p className="chat-widget__error" role="alert">
                    {error}
                  </p>
                )}
              </div>

              {personalData.length > 0 && (
                <p className="chat-widget__warning" role="alert">
                  Không gửi được: câu hỏi có {personalData.join(", ")}. Bạn xoá thông tin cá nhân
                  rồi gửi lại nhé.
                </p>
              )}
              <form className="chat-widget__form" onSubmit={handleSubmit}>
                <textarea
                  ref={inputRef}
                  className="chat-widget__input"
                  aria-label="Câu hỏi của bạn"
                  placeholder="Hỏi về kính..."
                  rows={2}
                  maxLength={MAX_MESSAGE_LENGTH}
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={handleInputKeyDown}
                />
                <button
                  type="submit"
                  className="btn btn--primary chat-widget__send"
                  disabled={
                    !draft.trim() || personalData.length > 0 || pendingQuestion !== null || isLoading
                  }
                >
                  Gửi
                </button>
              </form>
              <p className="chat-widget__notice">
                AI có thể sai. Nội dung chat được gửi tới dịch vụ AI của bên thứ ba và tự xoá sau 14
                ngày. Đừng nhập thông tin cá nhân.
              </p>
            </>
          )}
        </section>
      )}

      <button
        ref={toggleRef}
        type="button"
        className="chat-widget__toggle"
        aria-expanded={isOpen}
        aria-controls="chat-widget-panel"
        onClick={() => (isOpen ? close() : setIsOpen(true))}
      >
        {isOpen ? "Đóng chat" : "Hỏi trợ lý AI"}
      </button>
    </div>
  );
}

const STOCK_STATUS_LABELS: Record<ChatStockStatus, string> = {
  IN_STOCK: "Còn hàng",
  LOW_STOCK: "Sắp hết",
  OUT_OF_STOCK: "Hết hàng",
};

function Message({ message }: { message: ChatMessage }) {
  const role = message.role === "USER" ? "user" : "assistant";
  return (
    <>
      {/* Plain text on purpose: the answer comes from an AI model, so it is never parsed as HTML. */}
      <p className={`chat-widget__bubble chat-widget__bubble--${role}`}>{message.content}</p>
      {message.products.map((product) => (
        <ProductLink key={product.id} product={product} />
      ))}
    </>
  );
}

function ProductLink({ product }: { product: ChatProduct }) {
  return (
    <Link href={`/products/${product.slug}`} className="chat-widget__product">
      {product.thumbnailUrl ? (
        <ImageWithFallback
          src={product.thumbnailUrl}
          alt=""
          className="chat-widget__thumb"
          placeholderClassName="chat-widget__thumb"
        />
      ) : (
        <span className="chat-widget__thumb" />
      )}
      <span className="chat-widget__product-body">
        <span className="chat-widget__product-name">{product.name}</span>
        <span className="chat-widget__product-meta">
          {product.brand} · {formatFrameShapeVi(product.frameShape)}
        </span>
        <span>
          {formatPriceVnd(product.price)}
          {product.stockStatus && (
            <span className="chat-widget__product-meta">
              {` · ${STOCK_STATUS_LABELS[product.stockStatus]}`}
            </span>
          )}
        </span>
      </span>
    </Link>
  );
}
