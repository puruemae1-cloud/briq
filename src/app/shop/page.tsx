import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { BannerImage } from "@/components/BannerImage";
import { BannerCarousel, type CarouselSlide } from "@/components/BannerCarousel";
import { BrandWordmark } from "@/components/BrandWordmark";
import { ShareLinkButton } from "@/components/ShareLinkButton";
import { ShopNavLink } from "@/components/ShopNavLink";
import { ShopProductGrid } from "@/components/ShopProductGrid";
import {
  categoryLabel,
  findCategory,
  findNavPath,
  findSubcategory,
  navCategories,
  type NavChild,
} from "@/data/categories";
import { pickBanner } from "@/data/home-banners";
import { pickShopHero } from "@/data/shop-heroes";
import { bannerFocalForSrc } from "@/lib/banner-focal";
import { mediaUrl } from "@/lib/product-image";
import { resolveShopBrand } from "@/lib/shop-brand";
import {
  SHOP_PAGE_SIZE,
  getShopProductList,
  sliceShopPage,
} from "@/lib/shop-list";
import { toCardProduct } from "@/lib/product-card-dto";
import { getSiteUrl, seoTitle } from "@/lib/site";
import { DEFAULT_OG_IMAGE } from "@/lib/seo-metadata";
import { sortNavChildrenByBrandOrder } from "@/lib/brand-nav-order";
import { getProductsByCategory } from "@/data/products";
import {
  filterStockedSsenseNav,
  ssenseStockedIds,
} from "@/lib/ssense-nav";
import { BrandChipContent, isBrandChipNavId } from "@/components/BrandChip";
import { BrandChipRail } from "@/components/BrandChipRail";

/** Shop HTML is deploy-stable; edge-cache for Naver Yeti download time. */
export const revalidate = 3600;

/** Official mismo.dk homepage slider, in the same order. */
const MISMO_HERO_SLIDES: Omit<CarouselSlide, "image">[] = [
  {
    id: "ms-hero-brief",
    labelKo: "브리프케이스",
    href: "/shop?category=bags&sub=ms-briefcases",
  },
  {
    id: "ms-hero-jacquard",
    labelKo: "자카드",
    href: "/shop?category=bags&sub=mismo",
  },
  {
    id: "ms-hero-tote",
    labelKo: "토트백",
    href: "/shop?category=bags&sub=ms-totes",
  },
  {
    id: "ms-hero-storage",
    labelKo: "홈 스토리지",
    href: "/shop?category=bags&sub=ms-home-storage",
  },
  {
    id: "ms-hero-small",
    labelKo: "파우치와 소품",
    href: "/shop?category=bags&sub=ms-pouches",
  },
  {
    id: "ms-hero-navy",
    labelKo: "네이비 나일론",
    href: "/shop?category=bags&sub=mismo",
  },
];
import {
  NEW_ARRIVALS_LIMIT,
  PRODUCT_SORTS,
  buildShopHref,
  parseProductSort,
} from "@/lib/product-sort";

const NEW_ARRIVALS_HERO_IMAGES = [
  "/banners/shop-new-arrivals.jpg",
];

const ALL_PRODUCTS_HERO_IMAGES = ["/banners/rot-hero-1.jpg"];

type Props = {
  searchParams: Promise<{
    category?: string;
    sub?: string;
    q?: string;
    sort?: string;
    offset?: string;
  }>;
};

export async function generateMetadata({
  searchParams,
}: Props): Promise<Metadata> {
  const params = await searchParams;
  const offset = Math.max(0, Number.parseInt(params.offset || "0", 10) || 0);
  const category = params.category ?? "all";
  const sub = params.sub;
  const brand = resolveShopBrand(category, sub);
  const current = category !== "all" ? findCategory(category) : undefined;
  const subNode = sub && current ? findSubcategory(category, sub) : undefined;
  const isNew =
    params.sort === "new" && !params.q?.trim() && category === "all" && !sub;

  let titleBare: string;
  let description: string;
  if (params.q?.trim()) {
    titleBare = `‘${params.q.trim()}’ 검색 · 명품직구`;
    description = `${params.q.trim()} 검색 결과 — Briq 영국 명품의류·명품직구·명품구매대행.`;
  } else if (isNew) {
    titleBare = "신상품 New Arrivals · 명품직구";
    description =
      "Briq 신상품 — 브랜드 주간 업데이트로 새로 등록된 최신 100개. 영국 명품직구·구매대행, 관부가세 포함.";
  } else if (brand) {
    if (brand.key === "flannels") {
      titleBare = "플라날스 세일 명품직구";
      description =
        "플라날스(Flannels) 영국 현지 세일. 구찌·오프화이트·톰포드 코트, 니트, 패딩. 배송비·관부가세 포함 Briq.";
    } else if (brand.key === "ssense") {
      titleBare = "SSENSE 디자이너 명품직구";
      description =
        "SSENSE 디자이너 의류·슈즈·가방·액세서리. 배송비·관부가세 포함 Briq.";
    } else {
      titleBare = `${brand.nameKo} ${brand.nameEn} 명품직구`;
      description = `${brand.nameKo}(${brand.nameEn}) 영국 정품 셀렉션 — 관부가세·항공배송 포함 명품직구 Briq.`;
    }
  } else if (subNode && current) {
    titleBare = `${current.labelKo} · ${subNode.labelKo} 명품직구`;
    description = `${current.labelKo} ${subNode.labelKo} — 영국 셀렉트숍 Briq, 관부가세 포함 명품직구.`;
  } else if (current) {
    titleBare = `${current.labelKo} 명품직구`;
    description =
      current.id === "watches"
        ? "롤렉스·오메가·IWC·태그호이어 등 영국 정품 시계 명품직구 — 관부가세·항공배송 포함 Briq."
        : `${current.labelKo} 명품 쇼핑 — 샤넬·구찌·버버리 등 Briq 영국 직구.`;
  } else {
    titleBare = "전체상품 · 명품의류·명품직구";
    description =
      "Briq 전체 카탈로그 — 명품의류·가방·시계·악세서리 명품직구·구매대행, 관부가세 포함.";
  }

  const sort = parseProductSort(params.sort);
  const hasQuery = Boolean(params.q?.trim());
  const canonicalPath = buildShopHref({
    category: category === "all" ? undefined : category,
    sub,
    // Search result URLs stay noindex; canonical points at the filtered PLP.
    q: undefined,
    sort,
    offset: 0, // paginated pages noindex; canonical always points at first page
    forCanonical: true,
  });
  const title = seoTitle(titleBare);
  const pageUrl = `${getSiteUrl()}${canonicalPath}`;

  return {
    title,
    description,
    robots:
      offset > 0 || hasQuery ? { index: false, follow: true } : undefined,
    alternates: { canonical: pageUrl },
    openGraph: {
      title: title.absolute,
      description,
      url: pageUrl,
      locale: "ko_KR",
      type: "website",
      images: [DEFAULT_OG_IMAGE],
    },
  };
}

function chipClass(node: NavChild, sub: string | undefined, pathIds: Set<string>) {
  const active = sub === node.id || pathIds.has(node.id);
  const clearance =
    node.id === "cw-clearance" || node.id === "gg-sale" ? " chip--clearance" : "";
  return `chip chip--sub chip--nested${clearance}${active ? " is-active" : ""}`;
}

export default async function ShopPage({ searchParams }: Props) {
  const params = await searchParams;
  const offset = Math.max(0, Number.parseInt(params.offset || "0", 10) || 0);
  const category = params.category ?? "all";
  const sub = params.sub;
  if (sub === "belstaff-bags") {
    // Belstaff bags moved to 악세서리 · 벨스타프 · 가방 (Sep 2026); keep old links working.
    redirect(
      buildShopHref({
        category: "accessories",
        sub: "bs-acc-bags",
        sort: params.sort === "new" ? "new" : undefined,
      }),
    );
  }
  if (
    category === "sports" &&
    (sub === "running" || sub === "swimming" || sub === "cycling" || sub === "tennis")
  ) {
    // Sports is golf-only (Galvin Green) since Sep 2026; old sport links land on the hub.
    redirect(buildShopHref({ category: "sports" }));
  }
  const sort = parseProductSort(params.sort);

  /** New Arrivals = newest 100 only (신상 보러가기); full catalogue stays on /shop. */
  const isNewArrivals = Boolean(
    params.sort === "new" &&
      !params.q?.trim() &&
      category === "all" &&
      !sub,
  );

  // Never ship the full filtered catalogue to the client — mobile soft-nav
  // OOMs on category-wide PLPs. SSR page 1 only; "더보기" loads via API
  // (page-2 SSR doubled /shop HTML ~300KB and inflated Naver download size).
  const list = getShopProductList({
    category,
    sub,
    q: params.q,
    sort: params.sort,
  });
  const pageProducts = sliceShopPage(list, offset, SHOP_PAGE_SIZE).map(toCardProduct);
  const nextOffset = offset + SHOP_PAGE_SIZE;
  const nextHref =
    nextOffset < list.length
      ? buildShopHref({
          category,
          sub,
          q: params.q,
          sort,
          offset: nextOffset,
        })
      : null;

  const current = category !== "all" ? findCategory(category) : undefined;
  const subNode = sub && current ? findSubcategory(category, sub) : undefined;
  const baseTitle = isNewArrivals
    ? "New Arrivals"
    : subNode
      ? `${current!.labelKo} · ${subNode.labelKo}`
      : categoryLabel(category);
  const title = params.q?.trim()
    ? `‘${params.q.trim()}’ 검색 결과`
    : baseTitle;

  const openPath =
    current?.children && sub
      ? findNavPath(current.children, sub)
      : undefined;
  const pathIds = new Set((openPath ?? []).map((n) => n.id));
  const nestedRows: NavChild[][] = [];
  const ssenseStocked =
    category === "luxury" && sub && (sub === "ssense" || sub.startsWith("ss-"))
      ? ssenseStockedIds(getProductsByCategory("luxury", "ssense"))
      : null;
  if (openPath) {
    for (const node of openPath) {
      if (node.children?.length) {
        nestedRows.push(
          ssenseStocked
            ? filterStockedSsenseNav(node.children, ssenseStocked)
            : node.children,
        );
      }
    }
  }

  const isAllCatalogue =
    category === "all" && !sub && !params.q?.trim() && !isNewArrivals;
  const shopBrand = !isNewArrivals && !isAllCatalogue
    ? resolveShopBrand(category, sub)
    : null;
  const mismoSlides: CarouselSlide[] | null =
    shopBrand?.key === "mismo" && shopBrand.images.length > 1
      ? shopBrand.images.slice(0, MISMO_HERO_SLIDES.length).map((image, i) => ({
          ...MISMO_HERO_SLIDES[i],
          image,
        }))
      : null;
  const heroImage = isNewArrivals
    ? pickBanner(NEW_ARRIVALS_HERO_IMAGES)
    : isAllCatalogue
      ? pickBanner(ALL_PRODUCTS_HERO_IMAGES)
      : pickShopHero(category, sub);
  const heroFile = heroImage.split("/").pop() || "";
  const isChanelShoesHero = /brand-chanel-shoes\.(jpg|webp)$/.test(heroFile);
  const isTallWideHero = /^shop-(luxury-signature|bags-chanel)\.(jpg|webp)$/.test(heroFile);
  const isPortraitWideHero = /^shop-accessories-prada\.(jpg|webp)$/.test(heroFile);
  const isSubjectTallHero = /^shop-shoes-prada\.(jpg|webp)$/.test(heroFile);
  const isPanoramaHero = /^shop-watches-cw\.(jpg|webp)$/.test(heroFile);
  const isScenicHero = /^shop-sports-galvin-green\.(jpg|webp)$/.test(heroFile);
  const isBicesterHero = /^bicester-village-gucci\.(jpg|webp)$/.test(heroFile);
  const isMonclerHero = /^brand-moncler(-shoes|-accessories)?\.(jpg|webp)$/.test(
    heroFile,
  );
  const heroVideoSrc = shopBrand?.videoSrc
    ? mediaUrl(shopBrand.videoSrc)
    : null;
  const heroPosterSrc = heroVideoSrc ? mediaUrl(heroImage) : null;
  const heroEyebrow = isNewArrivals
    ? "New Season Edit"
    : isAllCatalogue
      ? "Briq Catalogue"
      : shopBrand
        ? shopBrand.nameEn
        : (subNode?.labelKo ?? current?.labelKo ?? "Shop");
  const heroTitle = isNewArrivals ? "New Arrivals" : title;
  const heroSupport = isNewArrivals
    ? `브랜드 주간 업데이트 신상 · 최대 ${NEW_ARRIVALS_LIMIT}개`
    : isAllCatalogue
      ? "시그니처부터 입문까지 — 영국 셀렉션 전체"
      : shopBrand
        ? `${shopBrand.nameKo} · Briq edit`
        : null;

  const sortBase = {
    category,
    sub,
    q: params.q,
  };

  return (
    <>
      <section
        className={`shop-hero${shopBrand ? " shop-hero--brand" : ""}${
          mismoSlides ? " shop-hero--carousel" : ""
        }${
          heroVideoSrc ? " shop-hero--video" : ""
        }${isChanelShoesHero ? " shop-hero--chanel-shoes" : ""}${
          isTallWideHero ? " shop-hero--tall-wide" : ""
        }${isPortraitWideHero ? " shop-hero--portrait-wide" : ""}${
          isSubjectTallHero ? " shop-hero--subject-tall" : ""
        }${isPanoramaHero ? " shop-hero--panorama" : ""}${
          isScenicHero ? " shop-hero--scenic" : ""
        }${isBicesterHero ? " shop-hero--bicester" : ""}
        }${isMonclerHero ? " shop-hero--moncler" : ""}`}
        aria-label={heroTitle}
      >
        {heroVideoSrc ? (
          <video
            className="shop-hero__img shop-hero__video"
            src={heroVideoSrc}
            poster={heroPosterSrc || undefined}
            autoPlay
            muted
            loop
            playsInline
            preload="metadata"
            aria-hidden
          />
        ) : mismoSlides ? (
          <BannerCarousel
            slides={mismoSlides}
            autoplay="always"
            showLabels={false}
            dotsLabel="미스모 배너"
          />
        ) : (
          <BannerImage
            className="shop-hero__img"
            src={heroImage}
            alt={`${heroTitle} 배너`}
            loading="eager"
            fetchPriority="high"
            style={{
              objectPosition: bannerFocalForSrc(heroImage, "center 45%"),
            }}
          />
        )}
        <div className="shop-hero__shade" aria-hidden />
        <div className="shop-hero__content">
          {shopBrand ? (
            <BrandWordmark
              nameEn={shopBrand.nameEn}
              className="shop-hero__logo"
            />
          ) : (
            <p className="shop-hero__eyebrow">{heroEyebrow}</p>
          )}
          <div className="shop-hero__title-row">
            <h1 className="shop-hero__title">{heroTitle}</h1>
            <ShareLinkButton
              title={`Briq · ${heroTitle}`}
              url={buildShopHref({
                category,
                sub,
                q: params.q,
                sort: isNewArrivals ? "new" : sort,
              })}
              compact
              className="shop-hero__share"
            />
          </div>
          {heroSupport ? (
            <p className="shop-hero__support">{heroSupport}</p>
          ) : null}
        </div>
      </section>

      <section className="section shop-browse">
        <div className="section__head">
          <div className="section__head-title">
            <h2>{title}</h2>
            <ShareLinkButton
              title={`Briq · ${title}`}
              url={buildShopHref({
                category,
                sub,
                q: params.q,
                sort: isNewArrivals ? "new" : sort,
              })}
              compact
              className="shop-browse__share"
            />
          </div>
        </div>

        <div className="shop-browse__layout">
          <div className="shop-browse__main">
            <div className="category-row">
              <ShopNavLink
                href="/shop"
                scroll={false}
                replace
                className={`chip ${category === "all" && !sub && !isNewArrivals ? "is-active" : ""}`}
              >
                Shop (전체상품)
              </ShopNavLink>
              {navCategories.map((c) => (
                <ShopNavLink
                  key={c.id}
                  href={buildShopHref({
                    category: c.id,
                    sort,
                  })}
                  scroll={false}
                  replace
                  className={`chip ${category === c.id && !sub ? "is-active" : ""}`}
                >
                  {c.labelKo}
                </ShopNavLink>
              ))}
            </div>

            {current?.children ? (
              (() => {
                const kids = sortNavChildrenByBrandOrder(current.children);
                const isBrandRow = kids.some((c) => isBrandChipNavId(c.id));
                const rowClass = `category-row category-row--sub${
                  isBrandRow ? " category-row--brands" : ""
                }`;
                const chips = kids.map((child) => {
                  const isBrand = isBrandChipNavId(child.id);
                  const active =
                    sub === child.id || pathIds.has(child.id);
                  return (
                    <ShopNavLink
                      key={child.id}
                      href={buildShopHref({
                        category,
                        sub: child.id,
                        sort,
                      })}
                      scroll={false}
                      replace
                      className={
                        isBrand
                          ? `chip chip--brand${active ? " is-active" : ""}`
                          : `chip chip--sub ${active ? "is-active" : ""}`
                      }
                      aria-label={child.labelKo}
                    >
                      {isBrand ? (
                        <BrandChipContent
                          navId={child.id}
                          label={child.labelKo}
                        />
                      ) : (
                        child.labelKo
                      )}
                    </ShopNavLink>
                  );
                });
                return isBrandRow ? (
                  <BrandChipRail as="div" className={rowClass}>
                    {chips}
                  </BrandChipRail>
                ) : (
                  <div className={rowClass}>{chips}</div>
                );
              })()
            ) : null}

            {nestedRows.map((row, rowIndex) => {
              const parent = openPath?.[rowIndex];
              return (
                <div
                  key={`nested-${rowIndex}-${row.map((n) => n.id).join("-")}`}
                  className="category-nest"
                >
                  {parent ? (
                    <p className="category-nest__label">
                      <span className="category-nest__brand">
                        {parent.labelKo}
                      </span>
                      <span className="category-nest__rule" aria-hidden />
                      <span className="category-nest__hint">하위 컬렉션</span>
                    </p>
                  ) : null}
                  <div className="category-row category-row--sub category-row--nested category-row--nest-chips">
                    {row.map((nested) => (
                      <ShopNavLink
                        key={nested.id}
                        href={buildShopHref({
                          category,
                          sub: nested.id,
                          sort,
                        })}
                        scroll={false}
                        replace
                        className={chipClass(nested, sub, pathIds)}
                      >
                        {nested.labelKo}
                      </ShopNavLink>
                    ))}
                  </div>
                </div>
              );
            })}

            <div className="shop-browse__controls" aria-label="상품 정렬 필터">
              <p className="shop-browse__count">
                총 {list.length.toLocaleString()}개 상품
              </p>
              <div className="shop-browse__sort" role="list">
                {PRODUCT_SORTS.map((option) => (
                  <ShopNavLink
                    key={option.id}
                    href={buildShopHref({ ...sortBase, sort: option.id })}
                    scroll={false}
                    replace
                    role="listitem"
                    className={`shop-browse__sort-btn ${
                      sort === option.id ? "is-active" : ""
                    }`}
                  >
                    {option.label}
                  </ShopNavLink>
                ))}
              </div>
            </div>

            <ShopProductGrid
              key={`${category}-${sub ?? ""}-${sort}-${params.q ?? ""}-${offset}`}
              products={pageProducts}
              totalCount={list.length}
              pageSize={SHOP_PAGE_SIZE}
              query={{
                category,
                sub,
                q: params.q,
                sort: isNewArrivals ? "new" : sort,
              }}
              liveOrdersRank={sort === "orders"}
              startOffset={offset}
            />
            {nextHref ? (
              <p className="shop-browse__count">
                <a href={nextHref}>다음 상품</a>
              </p>
            ) : null}
          </div>
        </div>
      </section>
    </>
  );
}
