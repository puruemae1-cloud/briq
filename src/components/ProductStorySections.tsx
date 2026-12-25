import { ProductImage } from "@/components/ProductImage";
import type {  ProductStorySection  } from "@/data/product-types";
import { mediaUrl } from "@/lib/product-image";

function isVimeoEmbed(url: string) {
  return /(?:player\.)?vimeo\.com/i.test(url);
}

function vimeoEmbed(url: string) {
  // Accept full player URL or bare video id path
  if (url.includes("player.vimeo.com")) return url;
  const m = url.match(/vimeo\.com\/(?:video\/)?(\d+)/);
  if (m) return `https://player.vimeo.com/video/${m[1]}`;
  return url;
}

/** NORQAIN / Shopify (and similar) ship autoplay loop MP4s — not Vimeo embeds. */
function isDirectVideo(url: string) {
  return /\.(mp4|webm|mov)(\?|#|$)/i.test(url);
}

export function ProductStorySections({
  sections,
}: {
  sections: ProductStorySection[];
}) {
  if (!sections.length) return null;

  const fallbackStoryImage =
    sections.find((section) => section.image)?.image ?? null;

  return (
    <section className="product-story" aria-label="상품 스토리">
      {sections.map((section, idx) => {
        // Vimeo embeds can render a privacy/terms error panel
        // ("죄송합니다. 약관의 문제가 생겼습니다.") instead of the film.
        // Prefer the official still so that panel never appears on a PDP.
        const vimeoBlocked = Boolean(
          section.videoUrl &&
            !isDirectVideo(section.videoUrl) &&
            isVimeoEmbed(section.videoUrl),
        );
        const stillSrc = vimeoBlocked
          ? section.image || fallbackStoryImage
          : section.image;
        const showVideo = Boolean(section.videoUrl) && !vimeoBlocked;
        const hasMedia = Boolean(stillSrc || showVideo);
        const layout = section.layout ?? "default";
        return (
          <article
            key={`${section.titleKo}-${idx}`}
            className={[
              "product-story__block",
              section.reverse ? "product-story__block--reverse" : "",
              hasMedia ? "" : "product-story__block--text",
              layout === "wide" ? "product-story__block--wide" : "",
              layout === "caption" ? "product-story__block--caption" : "",
              showVideo ? "product-story__block--video" : "",
            ]
              .filter(Boolean)
              .join(" ")}
          >
            {showVideo && section.videoUrl ? (
              <div className="product-story__media product-story__media--video">
                <div
                  className={
                    isDirectVideo(section.videoUrl)
                      ? "product-story__video product-story__video--direct"
                      : "product-story__video"
                  }
                >
                  {isDirectVideo(section.videoUrl) ? (
                    <video
                      src={mediaUrl(section.videoUrl)}
                      poster={section.image ? mediaUrl(section.image) : undefined}
                      title={section.titleKo}
                      controls={Boolean(section.videoAudio)}
                      autoPlay={!section.videoAudio}
                      muted={!section.videoAudio}
                      loop={!section.videoAudio}
                      playsInline
                      preload="metadata"
                    />
                  ) : (
                    <iframe
                      src={vimeoEmbed(section.videoUrl)}
                      title={section.titleKo}
                      allow="autoplay; fullscreen; picture-in-picture"
                      allowFullScreen
                      loading="lazy"
                    />
                  )}
                </div>
              </div>
            ) : stillSrc ? (
              <div className="product-story__media">
                <ProductImage
                  src={stillSrc}
                  alt={section.imageAlt ?? section.titleKo}
                  tone="detail"
                />
              </div>
            ) : null}
            <div className="product-story__copy">
              {section.titleKo ? (
                layout === "caption" ? (
                  <h3>{section.titleKo}</h3>
                ) : (
                  <h2>{section.titleKo}</h2>
                )
              ) : null}
              {section.bodyKo
                ? section.bodyKo
                    .split(/\n\n+/)
                    .map((para) => para.trim())
                    .filter(Boolean)
                    .map((para, paraIdx) => {
                      const lines = para
                        .split(/\n+/)
                        .map((l) => l.trim())
                        .filter(Boolean);
                      const bullets = lines.filter((l) => /^[•\-\*·]/.test(l));
                      if (bullets.length >= 2 && bullets.length === lines.length) {
                        return (
                          <ul key={`bullets-${paraIdx}`} className="product-story__bullets">
                            {bullets.map((line) => (
                              <li key={line}>{line.replace(/^[•\-\*·]\s*/, "")}</li>
                            ))}
                          </ul>
                        );
                      }
                      return (
                        <p key={para.slice(0, 32)} style={{ whiteSpace: "pre-line" }}>
                          {para}
                        </p>
                      );
                    })
                : null}
            </div>
          </article>
        );
      })}
    </section>
  );
}
