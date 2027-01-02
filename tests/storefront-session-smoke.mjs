import { existsSync } from "node:fs";
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE || "http://localhost:3000";
const PRODUCT =
  process.env.PRODUCT_PATH ||
  "/product/fl-magda-butrym-womens-knitted-crew-neck-jumper-320493?color=cream";
const ADMIN_PASSWORD = process.env.ADMIN_PASSWORD || "dummy-admin-secret-for-tests";
const CHROME =
  [
    process.env.CHROME_PATH,
    process.env.GOOGLE_CHROME_BIN,
    "/usr/local/bin/google-chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium-browser",
    "/usr/bin/chromium",
  ].find((path) => path && existsSync(path)) || "/usr/bin/google-chrome";

const PAGES = [
  { path: "/", name: "home" },
  { path: PRODUCT, name: "product" },
  { path: "/shop", name: "shop" },
  { path: "/account/login", name: "login" },
  { path: "/account", name: "account" },
];

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function fail(message) {
  throw new Error(message);
}

async function hidePopups(page) {
  await page.evaluateOnNewDocument(() => {
    const until = String(Date.now() + 86400000 * 30);
    localStorage.setItem("briq-welcome-hide-until", until);
    localStorage.setItem("briq-flannels-promo-hide-until", until);
  });
}

async function inspect(page, role, name) {
  const title = await page.title();
  const body = await page.evaluate(() => document.body?.innerText || "");
  if (!title.trim()) fail(`${role} ${name}: empty document title`);
  if (/This page couldn't load|페이지를 불러오지 못했습니다/i.test(body)) {
    fail(`${role} ${name}: error fallback rendered`);
  }
  if (name === "product" && !/상품문의/.test(body)) {
    fail(`${role} product: inquiry panel missing`);
  }
  if (name === "login" && !/로그인/.test(body)) {
    fail(`${role} login: login form missing`);
  }
  return { title, body };
}

async function visitAll(page, role, extra) {
  for (const entry of PAGES) {
    const hits = { session: 0, qa: 0 };
    const onReq = (req) => {
      const url = req.url();
      if (url.includes("/api/admin/session")) hits.session += 1;
      if (url.includes("/api/qa")) hits.qa += 1;
    };
    page.on("request", onReq);
    const errors = [];
    const onErr = (err) => errors.push(String(err));
    page.on("pageerror", onErr);
    await page.goto(BASE + entry.path, {
      waitUntil: "domcontentloaded",
      timeout: 120000,
    });
    await page
      .waitForFunction(() => Boolean(document.title && document.title.trim()), {
        timeout: 30000,
      })
      .catch(() => {});
    await sleep(entry.name === "product" ? 4500 : 2500);
    page.off("request", onReq);
    page.off("pageerror", onErr);
    if (errors.some((e) => /Maximum update depth exceeded/i.test(e))) {
      fail(`${role} ${entry.name}: infinite update loop`);
    }
    const snap = await inspect(page, role, entry.name);
    if (hits.session > 4) {
      fail(`${role} ${entry.name}: /api/admin/session called ${hits.session} times`);
    }
    if (entry.name === "product" && hits.qa > 4) {
      fail(`${role} product: /api/qa called ${hits.qa} times`);
    }
    if (extra) extra(entry, snap, hits);
    console.log(
      JSON.stringify({
        role,
        page: entry.name,
        title: snap.title,
        session: hits.session,
        qa: hits.qa,
      }),
    );
  }
}

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: "new",
  args: ["--no-sandbox", "--disable-gpu", "--window-size=1280,900"],
});

try {
  {
    const page = await browser.newPage();
    await hidePopups(page);
    await visitAll(page, "logged-out", (entry, snap) => {
      if (entry.name === "account" && !/로그인하면/.test(snap.body)) {
        fail("logged-out account: expected login gate");
      }
      if (entry.name === "product" && /관리자 · 답변 모드/.test(snap.body)) {
        fail("logged-out product: admin reply mode leaked");
      }
    });
    await page.close();
  }

  {
    const page = await browser.newPage();
    await hidePopups(page);
    await page.goto(BASE + "/account/signup", {
      waitUntil: "networkidle2",
      timeout: 120000,
    });
    const email = `member-${Date.now()}@example.test`;
    await page.evaluate(async (memberEmail) => {
      const set = (sel, value) => {
        const el = document.querySelector(sel);
        const proto = Object.getOwnPropertyDescriptor(
          window.HTMLInputElement.prototype,
          "value",
        );
        proto.set.call(el, value);
        el.dispatchEvent(new Event("input", { bubbles: true }));
      };
      set("#signup-name", "테스트회원");
      set("#signup-email", memberEmail);
      set("#signup-password", "member-pass");
      document.querySelector("form.account-form")?.requestSubmit();
    }, email);
    await page.waitForFunction(() => location.pathname === "/account", {
      timeout: 20000,
    });
    await visitAll(page, "member", (entry, snap) => {
      if (entry.name === "account" && !/테스트회원/.test(snap.body)) {
        fail("member account: member name missing");
      }
      if (entry.name === "product" && /관리자 · 답변 모드/.test(snap.body)) {
        fail("member product: admin reply mode leaked");
      }
    });
    await page.close();
  }

  {
    const page = await browser.newPage();
    await hidePopups(page);
    await page.goto(BASE + "/account/login", {
      waitUntil: "networkidle2",
      timeout: 120000,
    });
    const login = await page.evaluate(async (password) => {
      const res = await fetch("/api/admin/login", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: "admin@briq.kr", password }),
      });
      return { status: res.status, body: await res.json() };
    }, ADMIN_PASSWORD);
    if (login.status !== 200 || !login.body?.ok) {
      fail(`admin login failed: ${JSON.stringify(login)}`);
    }
    await visitAll(page, "admin", (entry, snap) => {
      if (entry.name === "product" && !/관리자 · 답변 모드/.test(snap.body)) {
        fail("admin product: reply mode missing");
      }
      if (entry.name === "account" && !/관리자/.test(snap.body)) {
        fail("admin account: admin home missing");
      }
    });
    for (const path of ["/cart", "/account/admin/qa", "/account/admin/orders"]) {
      const errors = [];
      page.on("pageerror", (err) => errors.push(String(err)));
      await page.goto(BASE + path, { waitUntil: "domcontentloaded", timeout: 120000 });
      await sleep(2500);
      const title = await page.title();
      const body = await page.evaluate(() => document.body?.innerText || "");
      if (!title.trim()) fail(`admin ${path}: empty document title`);
      if (/This page couldn't load|페이지를 불러오지 못했습니다/i.test(body)) {
        fail(`admin ${path}: error fallback rendered`);
      }
      if (errors.some((e) => /Maximum update depth exceeded/i.test(e))) {
        fail(`admin ${path}: infinite update loop`);
      }
      console.log(JSON.stringify({ role: "admin", page: path, title }));
    }
    await page.close();
  }

  console.log("storefront-session-smoke: ok");
} finally {
  await browser.close();
}
