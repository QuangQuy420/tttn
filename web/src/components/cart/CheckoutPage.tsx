"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AddressBook } from "@/components/account/AddressBook";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { useAddresses } from "@/hooks/useAddresses";
import { dispatchCartChange, useCart } from "@/hooks/useCart";
import { ApiError, checkout, refreshCart } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { formatPriceVnd } from "@/lib/format/price";
import { PAYMENT_METHOD_LABELS_VI } from "@/lib/labels";
import { randomUuid } from "@/lib/uuid";
import type { CartRefreshResult } from "@/types/cart";
import type { CheckoutPayload } from "@/types/order";

// CheckoutRequest.paymentMethod (order-service) is a free-form @NotBlank String, not an enum —
// so any non-empty string works; these are the ones payment-service supports.
const PAYMENT_METHODS = Object.entries(PAYMENT_METHOD_LABELS_VI).map(([value, label]) => ({
  value,
  label,
}));

const CART_CHANGED_MESSAGE = "Giỏ hàng đã thay đổi, vui lòng kiểm tra lại";
const ADDRESS_FORM_OPEN_MESSAGE = "Vui lòng lưu hoặc hủy địa chỉ đang nhập trước khi đặt hàng.";

function parseVariantIds(value: string): string[] {
  return value
    .split(",")
    .map((id) => id.trim())
    .filter((id) => id.length > 0);
}

// True when a refresh changed the price/availability of a selected item, or a selected item is
// now unavailable — the user must re-check the cart before ordering (AC13).
function hasSelectedChanges(result: CartRefreshResult, selectedVariantIds: string[]): boolean {
  const priceOrAvailabilityChanged = result.changedVariantIds.some((id) =>
    selectedVariantIds.includes(id),
  );
  const selectedUnavailable = result.cart.items.some(
    (item) => selectedVariantIds.includes(item.variantId) && !item.available,
  );
  return priceOrAvailabilityChanged || selectedUnavailable;
}

// FR2/T17: checkout form + order summary from the current cart. Redirects to the new order's
// detail page on success and clears the cart badge via dispatchCartChange (order-service itself
// removes just the checked-out items from the cart server-side — see
// CartServiceImpl.removeItems, called from OrderSagaEventListener post-payment).
//
// T-checkout-select: only checks out the variants the user selected on /cart, carried here via
// the `variantIds` query param (CartPage builds that URL) — never the whole cart.
//
// T-address-book: receiver/address fields are no longer typed by hand every time. The user
// picks one of their saved addresses via AddressBook (also used, in "manage" mode, on the
// profile page) — the chosen address's fields are copied into the CheckoutPayload at submit time
// (order-service still stores a denormalized snapshot per order, unrelated to the address book).
//
// AC13/AC14: the cart is re-synced with product-service (refreshCart) on mount and again right
// before placing the order. If a selected item's price/availability changed — or checkout itself
// answers 409 CART_CHANGED — the order is not placed and the user is sent back to /cart.
export function CheckoutPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { cart, isLoading, error: cartError } = useCart();
  const {
    addresses,
    isLoading: isLoadingAddresses,
    error: addressesError,
    refetch: refetchAddresses,
  } = useAddresses();

  const variantIdsParam = searchParams.get("variantIds") ?? "";
  const selectedVariantIds = parseVariantIds(variantIdsParam);

  const [selectedAddressId, setSelectedAddressId] = useState<string | null>(null);
  // True while AddressBook shows an unsaved add / edit form (AC60).
  const [isEditingAddress, setIsEditingAddress] = useState(false);

  const [note, setNote] = useState("");
  const [paymentMethod, setPaymentMethod] = useState(PAYMENT_METHODS[0].value);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(true);
  const [cartChanged, setCartChanged] = useState(false);
  // Idempotency-Key of the last unfinished checkout and the payload it was sent with (AC12): a
  // retry with the same payload reuses the key; any change (items, address, note, payment,
  // prices) gets a new one, so the server never sees one key with two different bodies (AC3).
  const pendingCheckoutRef = useRef<{ key: string; payload: string } | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function refreshOnMount() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) setIsRefreshing(false);
        return;
      }

      try {
        const result = await refreshCart(token);
        if (cancelled) return;
        // The refresh rewrote the stored cart — reload it everywhere (this page, Header badge).
        dispatchCartChange();
        if (hasSelectedChanges(result, parseVariantIds(variantIdsParam))) setCartChanged(true);
      } catch (err) {
        if (!cancelled) {
          setSubmitError(
            err instanceof ApiError ? err.message : "Không thể kiểm tra lại giỏ hàng. Vui lòng thử lại.",
          );
        }
      } finally {
        if (!cancelled) setIsRefreshing(false);
      }
    }

    void refreshOnMount();

    return () => {
      cancelled = true;
    };
  }, [variantIdsParam]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (isEditingAddress) {
      setSubmitError(ADDRESS_FORM_OPEN_MESSAGE);
      return;
    }

    const selectedAddress = addresses.find((address) => address.id === effectiveSelectedAddressId);
    if (!selectedAddress) {
      setSubmitError("Vui lòng chọn địa chỉ giao hàng.");
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setSubmitError("Bạn cần đăng nhập để thanh toán.");
      return;
    }

    // Unit prices of the selected items as shown on screen, captured before the refresh — the
    // background cart sync may already have stored a new price, which the refresh alone won't
    // report as a change.
    const expectedUnitPrices: Record<string, number> = {};
    for (const item of cart?.items ?? []) {
      if (selectedVariantIds.includes(item.variantId)) {
        expectedUnitPrices[item.variantId] = item.unitPrice;
      }
    }

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const refreshed = await refreshCart(token);
      const displayedPriceChanged = refreshed.cart.items.some(
        (item) =>
          item.variantId in expectedUnitPrices &&
          item.unitPrice !== expectedUnitPrices[item.variantId],
      );
      if (displayedPriceChanged || hasSelectedChanges(refreshed, selectedVariantIds)) {
        setCartChanged(true);
        dispatchCartChange();
        return;
      }

      const payload: CheckoutPayload = {
        receiverName: selectedAddress.receiverName,
        receiverPhone: selectedAddress.receiverPhone,
        shippingAddress: selectedAddress.address,
        note: note.trim() || undefined,
        paymentMethod,
        variantIds: selectedVariantIds,
        expectedUnitPrices,
      };
      const serializedPayload = JSON.stringify(payload);
      if (pendingCheckoutRef.current?.payload !== serializedPayload) {
        pendingCheckoutRef.current = { key: randomUuid(), payload: serializedPayload };
      }

      const result = await checkout(token, payload, pendingCheckoutRef.current.key);
      pendingCheckoutRef.current = null;
      dispatchCartChange();
      router.push(`/orders/${result.orderId}`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "CART_CHANGED") {
        setCartChanged(true);
        dispatchCartChange();
        return;
      }
      setSubmitError(err instanceof ApiError ? err.message : "Đặt hàng thất bại. Vui lòng thử lại.");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (isLoading) return <LoadingState label="Đang tải giỏ hàng..." />;
  if (cartError) return <ErrorState message={cartError} />;

  const allItems = cart?.items ?? [];

  if (allItems.length === 0) {
    return <p className="cart-page__empty">Giỏ hàng của bạn đang trống. Không có gì để thanh toán.</p>;
  }

  const items = allItems.filter((item) => selectedVariantIds.includes(item.variantId));

  if (items.length === 0) {
    return (
      <p className="cart-page__empty">
        Chưa chọn sản phẩm nào để thanh toán.{" "}
        <Link href="/cart">Quay lại giỏ hàng để chọn sản phẩm</Link>.
      </p>
    );
  }

  const totalAmount = items.reduce((sum, item) => sum + item.subtotal, 0);

  const effectiveSelectedAddressId =
    selectedAddressId ?? (addresses.find((address) => address.isDefault) ?? addresses[0])?.id ?? null;

  return (
    <section aria-labelledby="checkout-heading" className="checkout-page">
      <h1 id="checkout-heading">Thanh toán</h1>

      <div className="checkout-page__layout">
        <form className="checkout-form" onSubmit={handleSubmit} noValidate>
          <p className="address-picker__label">Địa chỉ giao hàng</p>

          <AddressBook
            mode="picker"
            addresses={addresses}
            isLoading={isLoadingAddresses}
            error={addressesError}
            onAddressesChange={refetchAddresses}
            selectedAddressId={effectiveSelectedAddressId}
            onSelectAddress={(address) => setSelectedAddressId(address.id)}
            onEditingChange={setIsEditingAddress}
          />

          <label htmlFor="checkout-note">
            Ghi chú (không bắt buộc)
            <textarea
              id="checkout-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>

          <label htmlFor="checkout-payment-method">
            Phương thức thanh toán
            <select
              id="checkout-payment-method"
              value={paymentMethod}
              onChange={(event) => setPaymentMethod(event.target.value)}
            >
              {PAYMENT_METHODS.map((method) => (
                <option key={method.value} value={method.value}>
                  {method.label}
                </option>
              ))}
            </select>
          </label>

          <button
            type="submit"
            className="btn btn--primary"
            disabled={isSubmitting || isRefreshing || cartChanged || isEditingAddress}
          >
            {isSubmitting ? "Đang đặt hàng..." : "Đặt hàng"}
          </button>

          {isEditingAddress && addresses.length > 0 && (
            <p className="field-error">{ADDRESS_FORM_OPEN_MESSAGE}</p>
          )}

          {cartChanged && (
            <p role="alert" className="error-state">
              {CART_CHANGED_MESSAGE}. <Link href="/cart">Quay lại giỏ hàng</Link>
            </p>
          )}

          {submitError && (
            <p role="alert" className="error-state">
              {submitError}
            </p>
          )}
        </form>

        <aside className="checkout-summary" aria-label="Tóm tắt đơn hàng">
          <h2>Tóm tắt đơn hàng</h2>
          <ul className="checkout-summary__items">
            {items.map((item) => (
              <li key={item.variantId}>
                {item.productImageUrl ? (
                  <ImageWithFallback
                    src={item.productImageUrl}
                    alt={item.productName}
                    className="checkout-summary__item-image"
                    placeholderClassName="checkout-summary__item-image checkout-summary__item-image--placeholder"
                  />
                ) : (
                  <div className="checkout-summary__item-image checkout-summary__item-image--placeholder" />
                )}
                <span className="checkout-summary__item-info">
                  {item.productName} ({item.color}, {item.size}) x{item.quantity}
                </span>
                <span>{formatPriceVnd(item.subtotal)}</span>
              </li>
            ))}
          </ul>
          <p className="checkout-summary__total">
            Tổng cộng: <strong>{formatPriceVnd(totalAmount)}</strong>
          </p>
        </aside>
      </div>
    </section>
  );
}
