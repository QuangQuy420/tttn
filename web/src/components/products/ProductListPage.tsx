"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PageSizeSelect } from "@/components/common/PageSizeSelect";
import { Pagination } from "@/components/common/Pagination";
import { useAvailableFrameShapes } from "@/hooks/useAvailableFrameShapes";
import { useBrands } from "@/hooks/useBrands";
import { useCategories } from "@/hooks/useCategories";
import { usePageParam } from "@/hooks/usePageParam";
import { useProducts } from "@/hooks/useProducts";
import type { FrameShape, GenderTarget, MaterialType, ProductSort } from "@/types/product";
import { ForYouSection } from "./ForYouSection";
import { HeroCarousel } from "./HeroCarousel";
import { ProductFilters } from "./ProductFilters";
import { ProductGrid } from "./ProductGrid";

// FR2/T7: how long to wait after the last keystroke before pushing the search term to the URL.
const SEARCH_DEBOUNCE_MS = 300;

// Products per page on the home catalog, kept in the URL as `?limit=` (the default stays out of it).
export const PAGE_SIZE_OPTIONS = [8, 12, 24, 48] as const;
export const DEFAULT_PAGE_SIZE = 8;

// Any `limit` that is not one of PAGE_SIZE_OPTIONS (missing, 7, "abc", …) falls back to the default.
export function parsePageSize(value: string | null): number {
  const parsed = Number(value);
  return (PAGE_SIZE_OPTIONS as readonly number[]).includes(parsed) ? parsed : DEFAULT_PAGE_SIZE;
}

interface FilterUpdate {
  categoryId?: string;
  brandIds?: string[];
  frameShape?: FrameShape;
  materialType?: MaterialType;
  color?: string;
  genderTarget?: GenderTarget;
  sort?: ProductSort;
  minPrice?: number;
  maxPrice?: number;
  search?: string;
}

// Reads/writes filters via the URL search params so filtered views are shareable/bookmarkable
// and the browser back button works as expected.
export function ProductListPage() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const categoryId = searchParams.get("categoryId") ?? undefined;
  // `brandIds` is comma-separated; a legacy single `brandId` link is merged in so old
  // bookmarks keep working (it is rewritten as `brandIds` on the next filter change).
  const brandIds = [
    ...(searchParams.get("brandIds")?.split(",") ?? []),
    ...(searchParams.get("brandId") ? [searchParams.get("brandId") as string] : []),
  ].filter((id, index, all) => id && all.indexOf(id) === index);
  const frameShape = (searchParams.get("frameShape") as FrameShape | null) ?? undefined;
  const materialType = (searchParams.get("materialType") as MaterialType | null) ?? undefined;
  const color = searchParams.get("color") ?? undefined;
  const genderTarget = (searchParams.get("genderTarget") as GenderTarget | null) ?? undefined;
  const sort = (searchParams.get("sort") as ProductSort | null) ?? undefined;
  const minPrice = searchParams.has("minPrice") ? Number(searchParams.get("minPrice")) : undefined;
  const maxPrice = searchParams.has("maxPrice") ? Number(searchParams.get("maxPrice")) : undefined;
  const search = searchParams.get("search") ?? undefined;
  const [page, setPage] = usePageParam();
  const limit = parsePageSize(searchParams.get("limit"));

  const { products, meta, isLoading, error } = useProducts({
    categoryId,
    brandIds,
    frameShape,
    materialType,
    color,
    genderTarget,
    sort,
    minPrice,
    maxPrice,
    search,
    page,
    limit,
  });
  const { categories } = useCategories();
  const { brands } = useBrands();
  const { frameShapes } = useAvailableFrameShapes();

  const [searchInput, setSearchInput] = useState(search ?? "");
  // Tracks the last `search` URL param value we've synced `searchInput` from, so we can react to
  // it changing from outside a keystroke here (e.g. browser back/forward — NFR4) without an
  // effect. This is React's documented "adjust state during render" pattern, not a plain
  // setState-in-effect (which cascades an extra render for no benefit).
  const [syncedSearch, setSyncedSearch] = useState(search);
  // Terms this input pushed to the URL ("" for none) that the URL has not reflected yet. When the
  // URL catches up with one of our own pushes, the input keeps whatever the user typed meanwhile
  // instead of being reset to the (now older) pushed term — fast typing never loses characters
  // (AC61). Any other change (back / forward, a link) still overwrites the input.
  const [pendingSearches, setPendingSearches] = useState<string[]>([]);
  if (search !== syncedSearch) {
    setSyncedSearch(search);
    const pushedIndex = pendingSearches.indexOf(search ?? "");
    if (pushedIndex === -1) {
      setSearchInput(search ?? "");
      setPendingSearches([]);
    } else {
      setPendingSearches(pendingSearches.slice(pushedIndex + 1));
    }
  }

  function updateFilters(next: FilterUpdate) {
    const params = new URLSearchParams(searchParams.toString());
    const nextCategoryId = "categoryId" in next ? next.categoryId : categoryId;
    const nextBrandIds = "brandIds" in next ? next.brandIds : brandIds;
    const nextFrameShape = "frameShape" in next ? next.frameShape : frameShape;
    const nextMaterialType = "materialType" in next ? next.materialType : materialType;
    const nextColor = "color" in next ? next.color : color;
    const nextGenderTarget = "genderTarget" in next ? next.genderTarget : genderTarget;
    const nextSort = "sort" in next ? next.sort : sort;
    const nextMinPrice = "minPrice" in next ? next.minPrice : minPrice;
    const nextMaxPrice = "maxPrice" in next ? next.maxPrice : maxPrice;
    const nextSearch = "search" in next ? next.search : search;

    if (nextCategoryId) params.set("categoryId", nextCategoryId);
    else params.delete("categoryId");

    params.delete("brandId");
    if (nextBrandIds && nextBrandIds.length > 0) params.set("brandIds", nextBrandIds.join(","));
    else params.delete("brandIds");

    if (nextFrameShape) params.set("frameShape", nextFrameShape);
    else params.delete("frameShape");

    if (nextMaterialType) params.set("materialType", nextMaterialType);
    else params.delete("materialType");

    if (nextColor) params.set("color", nextColor);
    else params.delete("color");

    if (nextGenderTarget) params.set("genderTarget", nextGenderTarget);
    else params.delete("genderTarget");

    // "newest" is the backend default — keep it out of the URL.
    if (nextSort && nextSort !== "newest") params.set("sort", nextSort);
    else params.delete("sort");

    if (nextMinPrice !== undefined) params.set("minPrice", String(nextMinPrice));
    else params.delete("minPrice");

    if (nextMaxPrice !== undefined) params.set("maxPrice", String(nextMaxPrice));
    else params.delete("maxPrice");

    if (nextSearch) params.set("search", nextSearch);
    else params.delete("search");

    // A new filter set starts again from page 1.
    params.delete("page");

    const query = params.toString();
    router.push(query ? `/?${query}` : "/");
  }

  // A new page size starts again from page 1; every other param (filters, search) is kept.
  function setPageSize(nextLimit: number) {
    const params = new URLSearchParams(searchParams.toString());
    if (nextLimit === DEFAULT_PAGE_SIZE) params.delete("limit");
    else params.set("limit", String(nextLimit));
    params.delete("page");
    const query = params.toString();
    router.push(query ? `/?${query}` : "/");
  }

  // updateFilters closes over this render's categoryId/brandIds/frameShape/minPrice/maxPrice/searchParams.
  // The debounce timer below can fire well after a later render (e.g. a pill click) has moved
  // those values on — reading it through a ref kept fresh every render (instead of calling the
  // directly-closed-over updateFilters) means the timer always applies the search term on top of
  // whatever filters are current when it actually fires, not whatever they were when it was set.
  const updateFiltersRef = useRef(updateFilters);
  useEffect(() => {
    updateFiltersRef.current = updateFilters;
  });

  // Debounce: only push the search term to the URL (and trigger a refetch) after the user
  // stops typing for SEARCH_DEBOUNCE_MS, so we don't fire a request per keystroke.
  useEffect(() => {
    if (searchInput === (search ?? "")) return;
    const timer = setTimeout(() => {
      setPendingSearches((current) => [...current, searchInput]);
      updateFiltersRef.current({ search: searchInput || undefined });
    }, SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- debounce keys off searchInput only.
  }, [searchInput]);

  return (
    <>
      <section className="hero">
        <div className="hero__content">
          <p className="hero__eyebrow">Bộ sưu tập kính mắt</p>
          <h1 id="catalog-heading" className="hero__title">
            Tìm gọng kính
            <br />
            phù hợp với khuôn mặt bạn
          </h1>
          <p className="hero__subtext">
            Tải lên 1 ảnh chân dung, chúng tôi sẽ phân tích dáng khuôn mặt của bạn và gợi ý những
            gọng kính phù hợp nhất — sau đó thử ngay trên trình duyệt trước khi mua.
          </p>
          <Link href="/face-analysis" className="btn btn--primary">
            Bắt đầu phân tích khuôn mặt
          </Link>
        </div>
        <div className="hero__visual">
          <HeroCarousel />
        </div>
      </section>

      <ForYouSection />

      <section aria-labelledby="all-products-heading">
        <h2 id="all-products-heading" className="catalog__title">
          Tất cả sản phẩm
        </h2>
        <div className="search-field">
          <svg
            className="search-field__icon"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.3-4.3" />
          </svg>
          <input
            type="search"
            className="search-input"
            aria-label="Tìm sản phẩm"
            placeholder="Tìm theo tên hoặc kiểu gọng kính"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
        </div>

        <ProductFilters
          brands={brands}
          categories={categories}
          frameShapes={frameShapes}
          brandIds={brandIds}
          categoryId={categoryId}
          frameShape={frameShape}
          materialType={materialType}
          color={color}
          genderTarget={genderTarget}
          sort={sort}
          minPrice={minPrice}
          maxPrice={maxPrice}
          onApplyFilters={(filters) =>
            updateFilters({
              brandIds: filters.brandIds,
              categoryId: filters.categoryId,
              frameShape: filters.frameShape,
              materialType: filters.materialType,
              color: filters.color?.trim() || undefined,
              genderTarget: filters.genderTarget,
              sort: filters.sort,
              minPrice: filters.minPrice,
              maxPrice: filters.maxPrice,
            })
          }
        />
        {isLoading && <LoadingState label="Đang tải sản phẩm..." />}
        {!isLoading && error && <ErrorState message={error} />}
        {!isLoading && !error && <ProductGrid products={products} />}
        {!isLoading && !error && meta && (
          <div className="catalog__footer">
            <Pagination page={page} totalPages={meta.totalPages} onPageChange={setPage} />
            <PageSizeSelect value={limit} options={PAGE_SIZE_OPTIONS} onChange={setPageSize} />
          </div>
        )}
      </section>
    </>
  );
}
