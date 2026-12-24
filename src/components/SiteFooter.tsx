import Link from "next/link";
import { ShopFastLink } from "@/components/ShopFastLink";
import { navCategories } from "@/data/categories";

const bizNo = "725-86-02737";
const bizNoDigits = bizNo.replace(/-/g, "");

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="site-footer__grid">
        <div>
          <p className="brand-mark__word">Briq</p>
          <p className="site-footer__tag">British + Boutique / Unique</p>
          <p className="site-footer__copy">
            영국 현지 기준의 까다로운 셀렉션,
            <br />
            오직 당신만을 위한 직배송.
          </p>
          <div className="site-footer__policy-links">
            <Link href="/terms">이용약관</Link>
            <span aria-hidden className="site-footer__policy-sep">
              ·
            </span>
            <Link href="/privacy">개인정보처리방침</Link>
          </div>
        </div>
        <div>
          <h4>Shop</h4>
          <ShopFastLink href="/shop">Shop (전체상품)</ShopFastLink>
          {navCategories.map((c) => (
            <ShopFastLink key={c.id} href={c.href}>
              {c.labelKo}
            </ShopFastLink>
          ))}
        </div>
        <div>
          <h4>Customer Care</h4>
          <a href="mailto:support@hjstoryltd.com">support@hjstoryltd.com</a>
          <a href="tel:+4407897535888">+44 7897 535888</a>
          <p>결제: 네이버페이</p>
        </div>
      </div>

      <div className="site-footer__biz">
        <div className="site-footer__biz-lines" aria-label="사업자 정보">
          <p>
            <span>UK Company: HJ STORY LIMITED</span>
          </p>
          <p>
            <span>
              Vox Studios, 1-45 Durham Street, Vauxhall,
              <br />
              United Kingdom, SE11 5JH
            </span>
          </p>
          <p>
            <span>상호명: (주)리치몬드인터내셔널 (브릭)</span>
            <span className="site-footer__biz-sep" aria-hidden>
              |
            </span>
            <span>메일: support@hjstoryltd.com</span>
          </p>
          <p>
            <span>전화번호: +44 7897 535888</span>
          </p>
          <p>
            <span>주소: 경기도 김포시 고촌읍 은행영사정로23번길 46</span>
          </p>
          <p>
            <span>사업자등록번호: {bizNo}</span>
          </p>
          <p>
            <span>통신판매업신고: 제 2023-경기김포-1258 호</span>
            <span className="site-footer__biz-sep" aria-hidden>
              |
            </span>
            <a
              className="site-footer__biz-check"
              href={`https://www.ftc.go.kr/bizCommPop.do?wrkr_no=${bizNoDigits}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              사업자정보확인
            </a>
          </p>
          <p>
            <span>대표자: 이정현</span>
            <span className="site-footer__biz-sep" aria-hidden>
              |
            </span>
            <span>개인정보책임자: 홍화연</span>
          </p>
        </div>

        <div className="site-footer__bottom">
          <div className="site-footer__bottom-links">
            <Link href="/terms">이용약관</Link>
            <Link href="/privacy">개인정보처리방침</Link>
          </div>
          <a
            className="site-footer__instagram"
            href="https://www.instagram.com/briq.kr/"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Briq 인스타그램"
          >
            <svg
              aria-hidden
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.25}
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <rect width="20" height="20" x="2" y="2" rx="5" ry="5" />
              <path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z" />
              <line x1="17.5" x2="17.51" y1="6.5" y2="6.5" />
            </svg>
            <span>Instagram</span>
          </a>
          <p className="site-footer__legal">
            © {new Date().getFullYear()} Briq. All rights reserved.
          </p>
        </div>
      </div>
    </footer>
  );
}
