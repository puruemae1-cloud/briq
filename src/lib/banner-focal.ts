import bannerFocals from "@/data/banner-refresh-manifest.json";

type ManifestSlot = {
  focal?: string;
};

type Manifest = {
  slots?: Record<string, ManifestSlot>;
};

/** Locked creatives with a preferred object-position (head/product framing). */
const FOCAL_OVERRIDES: Record<string, string> = {
  /* Homepage hero — Burberry trench pair; keep both faces in the 3:2 PC crop.
     Mobile uses the grey-trench 4:5 file; CSS object-position handles that crop. */
  "hero-burberry-trench.jpg": "50% 18%",
  "hero-burberry-trench.webp": "50% 18%",
  /* Burberry RTW — scarf hood; eyes to mouth on 1920 PC */
  "bicester-village-gucci.jpg": "50% 50%",
  "brand-flannels.jpg": "center 42%",
  "brand-flannels.webp": "center 42%",
  "brand-burberry-scarf.jpg": "center 46%",
  "brand-burberry-scarf.webp": "center 46%",
  /* Bags PLP night check tote — face + tote */
  /* Burberry night check tote — keep bag body + knight medallion (lower mid) */
  "brand-burberry-bags.jpg": "50% 70%",
  "brand-burberry-bags.webp": "50% 70%",
  /* Mulberry bags PLP — Bayswater satchel on fountain rim */
  "brand-mulberry-bags.jpg": "50% 48%",
  "brand-mulberry-bags.webp": "50% 48%",
  /* Mulberry accessories PLP — Lily snakeskin red / face + bag */
  "brand-mulberry-accessories.jpg": "50% 38%",
  "brand-mulberry-accessories.webp": "50% 38%",
  /* Shoes PLP — Vintage Check platform sneakers */
  "brand-burberry-shoes.jpg": "50% 72%",
  "brand-burberry-shoes.webp": "50% 72%",
  /* CC logo sits ~36% x / 42% y after crop — keep it in the shop-hero strip */
  "brand-chanel.jpg": "62% 22%",
  "brand-chanel.webp": "62% 22%",
  /* J12 new-watches PLP — watch fills height; subject sits left-centre */
  "brand-chanel-premiere.jpg": "27% 50%",
  "brand-chanel-premiere.webp": "27% 50%",
  "brand-chanel-como-bag.jpg": "36% 42%",
  "brand-chanel-como-bag.webp": "36% 42%",
  /* Shoes barefoot sandals — CC heel + feet (mobile/tablet). PC overrides to 42% 88% in globals.css */
  "brand-chanel-shoes.jpg": "42% 55%",
  "brand-chanel-shoes.webp": "42% 55%",
  /* Linea Rossa model — keep crown + red temple mark in frame */
  "brand-prada-linea-rossa.jpg": "48% 18%",
  "brand-prada-linea-rossa.webp": "48% 18%",
  /* Prada RTW — FW26 women's card; face near the top, m/ is the portrait creative's top */
  "brand-prada-rtw-fw26.jpg": "54% 6%",
  "brand-prada-rtw-fw26.webp": "54% 6%",
  /* Women's bags PLP — crocodile bag + PRADA MILANO logo */
  "brand-prada-bags.jpg": "70% 50%",
  "brand-prada-bags.webp": "70% 50%",
  /* Women's shoes — green slingbacks / floral socks */
  "brand-prada-shoes.jpg": "52% 72%",
  "brand-prada-shoes.webp": "52% 72%",
  /* Who We Are ridge — keep climbers on the diagonal */
  "brand-arcteryx-ridge.jpg": "38% 55%",
  "brand-arcteryx-ridge.webp": "38% 55%",
  /* Arc'teryx shoes — trail runners on rock; mid-lower footwear */
  "brand-arcteryx-shoes.jpg": "48% 70%",
  "brand-arcteryx-shoes.webp": "48% 70%",
  /* Belstaff shoes — Munro Boot lifestyle; full boots lower crop */
  "brand-belstaff-shoes.jpg": "42% 72%",
  "brand-belstaff-shoes.webp": "42% 72%",
  /* Primavera handbags — model face + GG Marmont bag */
  "brand-gucci.jpg": "48% 20%",
  "brand-gucci.webp": "48% 20%",
  "brand-gucci-handbags.jpg": "52% 42%",
  "brand-gucci-handbags.webp": "52% 42%",
  /* Women's shoes PLP — GG Supreme slingbacks on carpet */
  "brand-gucci-shoes.jpg": "38% 58%",
  "brand-gucci-shoes.webp": "38% 58%",
  /* Gucci accessories — sunglasses model placed at 62% across a grey studio extension */
  "brand-gucci-accessories.jpg": "62% 45%",
  "brand-gucci-accessories.webp": "62% 45%",
  /* All Bags forest bench — keep models + Promenade bag centred */
  "brand-dior-bags.jpg": "50% 58%",
  "brand-dior-bags.webp": "50% 58%",
  /* Men's RTW boat campaign — model + jacket on the right */
  "brand-dior-mens-rtw.jpg": "68% 46%",
  "brand-dior-mens-rtw.webp": "68% 46%",
  /* Women's shoes — keep Dior boots / footwear at bottom edge */
  "brand-dior-shoes.jpg": "50% 88%",
  "brand-dior-shoes.webp": "50% 88%",
  /* Women's RTW grass campaign — three models centred in the strip */
  "brand-dior-womens-rtw.jpg": "50% 52%",
  "brand-dior-womens-rtw.webp": "50% 52%",
  /* New Arrivals — Dior FW26 grass / pink Lady Dior (face + bag) */
  "shop-new-arrivals.jpg": "48% 40%",
  "shop-new-arrivals.webp": "48% 40%",
  /* Accessories jewelry — Rose des Vents necklace + face */
  "brand-dior-accessories.jpg": "66% 34%",
  "brand-dior-accessories.webp": "66% 34%",
  /* Celine accessories — Francoise temple still; keep CELINE gold wordmark */
  "brand-celine-accessories.jpg": "39% 58%",
  "brand-celine-accessories.webp": "39% 58%",
  /* Celine accessories — whole sunglasses placed at 60% across a grey studio extension */
  "brand-celine-accessories-frame.jpg": "60% 50%",
  "brand-celine-accessories-frame.webp": "60% 50%",
  /* Louis Vuitton — blanket hem wordmark sits low; phones (m/) also show the yellow dots */
  "brand-louis-vuitton-blanket.jpg": "50% 65%",
  "brand-louis-vuitton-blanket.webp": "50% 65%",
  /* AllSaints clothing — AW26 campaign denim; top-anchored face */
  "brand-all-saints.jpg": "52% 18%",
  "brand-all-saints.webp": "52% 18%",
  /* AllSaints shoes — Lila W129FF-5 side packshot; centered full shoe */
  "brand-all-saints-shoes.jpg": "50% 50%",
  "brand-all-saints-shoes.webp": "50% 50%",
  /* AllSaints bags — black field + white ALLSAINTS wordmark */
  "brand-all-saints-bags.jpg": "50% 50%",
  "brand-all-saints-bags.webp": "50% 50%",
  /* AllSaints accessories — Emrys Aviator M203XF-5 3/4 still; mid-lower + temple wordmark */
  "brand-all-saints-accessories.jpg": "43% 64%",
  "brand-all-saints-accessories.webp": "43% 64%",
  /* Celine signature RTW — Hiver 2026 lying model; keep face on the right */
  /* Bags PLP — Chanel FW26 header; bag sits in the lower frame (PC shows the bottom). PC height in globals.css */
  "shop-bags-chanel.jpg": "30% 90%",
  "shop-bags-chanel.webp": "30% 90%",
  /* Chanel bags brand PLP — croc flap sits right of centre; m/ is a taller crop with the hand */
  "brand-chanel-bags-croc-flap.jpg": "60% 50%",
  "brand-chanel-bags-croc-flap.webp": "60% 50%",
  /* Chanel accessories — wing tiara framed inside every tier's cover crop (backdrop widened) */
  "brand-chanel-acc-wing-tiara.jpg": "50% 50%",
  "brand-chanel-acc-wing-tiara.webp": "50% 50%",
  /* Burberry accessories — face sits at the top of the frame; keep hair in on wide PC */
  "brand-burberry-acc-fur-scarf.jpg": "50% 0%",
  "brand-burberry-acc-fur-scarf.webp": "50% 0%",
  /* Paul Smith accessories — Floral Street sign + door 43 sit right of centre */
  "brand-paul-smith-acc-floral-st.jpg": "70% 35%",
  "brand-paul-smith-acc-floral-st.webp": "70% 35%",
  /* Arc'teryx accessories — fitting still; 33% keeps the hood + both faces at 2560px */
  "brand-arcteryx-acc-fitting.jpg": "50% 33%",
  "brand-arcteryx-acc-fitting.webp": "50% 33%",
  /* London Undercover — crook + hand sit right and at the top; keep both on every width */
  "brand-london-undercover-tube-crook.jpg": "80% 0%",
  "brand-london-undercover-tube-crook.webp": "80% 0%",
  /* Belstaff Phoenix trench — belt band sits low; keep it in at 5.7:1 */
  "brand-belstaff-phoenix.jpg": "55% 60%",
  "brand-belstaff-phoenix.webp": "55% 60%",
  /* Shoes PLP — Prada slingbacks; bows + toes low in frame. PC height in globals.css */
  "shop-shoes-prada.jpg": "50% 60%",
  "shop-shoes-prada.webp": "50% 60%",
  /* Watches PLP — Christopher Ward panorama; phones (m/) show the red-bezel dial */
  "shop-watches-cw.jpg": "50% 50%",
  "shop-watches-cw.webp": "50% 50%",
  /* Sports PLP — Galvin Green golfer on the links; m/ is a tighter crop on the golfer. PC height in globals.css */
  "shop-sports-galvin-green.jpg": "50% 55%",
  "shop-sports-galvin-green.webp": "50% 55%",
  /* Accessories PLP — Prada fine jewellery (Rings); eyes → earring drops + ring. PC height in globals.css */
  "shop-accessories-prada.jpg": "50% 45%",
  "shop-accessories-prada.webp": "50% 45%",
  /* Signature clothing PLP — face sits in the top ~31%; pin to top. PC height in globals.css */
  "shop-luxury-signature.jpg": "30% 0%",
  "shop-luxury-signature.webp": "30% 0%",
  "brand-celine-signature.jpg": "73% 28%",
  "brand-celine-signature.webp": "73% 28%",
  /* Saint Laurent RTW — Winter 26 lookbook #44; top-anchored faces + jewelry */
  "brand-saint-laurent.jpg": "48% 18%",
  "brand-saint-laurent.webp": "48% 18%",
  /* Saint Laurent bags — Icare quilted hobo; mid-lower Cassandre logo */
  "brand-saint-laurent-bags.jpg": "42% 66%",
  "brand-saint-laurent-bags.webp": "42% 66%",
  /* Saint Laurent shoes — red croc peep-toe; upper shoe stays whole in the wide PC strip */
  "brand-saint-laurent-shoes.jpg": "42% 33%",
  "brand-saint-laurent-shoes.webp": "42% 33%",
  /* Paul Smith AW26 campaign — headphones still; bias low so nose→mouth stay in
     the wide PC strip (top of hair may clip) */
  "brand-paul-smith-1.jpg": "50% 55%",
  "brand-paul-smith-1.webp": "50% 55%",
  /* Paul Smith AW26 campaign — tailoring still; face sits right-upper */
  "brand-paul-smith-2.jpg": "62% 18%",
  "brand-paul-smith-2.webp": "62% 18%",
  /* Paul Smith shoes — Cream Chilly trainers; red tongue logo lower-left */
  "brand-paul-smith-shoes.jpg": "40% 72%",
  "brand-paul-smith-shoes.webp": "40% 72%",
  /* Celine handbags — Small Flair open-bag still; mid-upper Triomphe / CELINE PARIS */
  "brand-celine-bags.jpg": "50% 32%",
  "brand-celine-bags.webp": "50% 32%",
  /* Celine shoes — Runner calfskin/suede/mesh top-down pair */
  "brand-celine-shoes.jpg": "50% 48%",
  "brand-celine-shoes.webp": "50% 48%",
  /* Vivienne Westwood x George Cox — bias lower so embossed Vivienne strap stays in PC strip */
  "brand-vivienne-westwood-shoes.jpg": "50% 66%",
  "brand-vivienne-westwood-shoes.webp": "50% 66%",
  /* Vivienne Westwood Tasha pastel pink — mid-frame Orb logo */
  "brand-vivienne-westwood-bags.jpg": "42% 55%",
  "brand-vivienne-westwood-bags.webp": "42% 55%",
  /* Galvin Green DryVR Two hero — poster still behind autoplay video */
  "brand-galvin-green.jpg": "50% 45%",
  "brand-galvin-green.webp": "50% 45%",
  "brand-galvin-green-1.jpg": "50% 45%",
  "brand-galvin-green-1.webp": "50% 45%",
  "brand-galvin-green-2.jpg": "50% 45%",
  "brand-galvin-green-2.webp": "50% 45%",
  "brand-galvin-green-3.jpg": "50% 45%",
  "brand-galvin-green-3.webp": "50% 45%",
  /* Vivienne Westwood Spring Cherubs — keep face and upper torso in frame */
  "brand-vivienne-westwood-womens-rtw.jpg": "50% 23%",
  "brand-vivienne-westwood-womens-rtw.webp": "50% 23%",
  /* Vivienne Westwood mens RTW — keep face and jacket torso in frame */
  "brand-vivienne-westwood-mens-rtw.jpg": "50% 24%",
  "brand-vivienne-westwood-mens-rtw.webp": "50% 24%",
  /* Vivienne Westwood Tavistock watch — keep the watch centered in frame */
  "brand-vivienne-westwood-watches.jpg": "43% 50%",
  "brand-vivienne-westwood-watches.webp": "43% 50%",
  /* Vivienne Westwood homepage accessories — keep the lower jewelry detail visible */
  "brand-vivienne-westwood-accessories.jpg": "52% 60%",
  "brand-vivienne-westwood-accessories.webp": "52% 60%",
  /* Moncler clothing — official 16:9; keep the beanie tip if the strip clips */
  "brand-moncler.jpg": "50% 38%",
  "brand-moncler.webp": "50% 38%",
  /* Moncler accessories — men's campaign; keep the hat bow */
  "brand-moncler-accessories.jpg": "50% 36%",
  "brand-moncler-accessories.webp": "50% 36%",
  /* Moncler shoes — keep the sole and toe in the frame */
  "brand-moncler-shoes.jpg": "50% 58%",
  "brand-moncler-shoes.webp": "50% 58%",
};

/**
 * CSS object-position computed during weekly banner refresh so faces/products
 * stay framed under object-fit: cover on PC / tablet / mobile.
 */
export function bannerFocalForSrc(src: string, fallback?: string): string | undefined {
  const name = src.split("/").pop() || "";
  if (FOCAL_OVERRIDES[name]) return FOCAL_OVERRIDES[name];
  const slots = (bannerFocals as Manifest).slots || {};
  return slots[name]?.focal || fallback;
}
