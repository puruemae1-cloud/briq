"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { MessageCircleQuestion } from "lucide-react";
import { isAdminUser, useAuthStore, useCurrentUser } from "@/lib/auth-store";
import { maskInquiryEmail } from "@/lib/qa-privacy";
import { qaStaffHeaders, refreshQa, useQaStore, type QaItem } from "@/lib/qa-store";
import {
  rememberQaEmail,
  rememberQaViewer,
  savedQaEmail,
} from "@/lib/qa-viewer-client";


export function ProductQA({
  productId,
  productName,
  initialItems = [],
}: {
  productId: string;
  productName: string;
  initialItems?: QaItem[];
}) {
  const items = useQaStore((s) => s.items);
  const answerQa = useQaStore((s) => s.answer);
  const ensureAdminSeeded = useAuthStore((s) => s.ensureAdminSeeded);
  const user = useCurrentUser();
  const isAdmin = isAdminUser(user);
  const userId = user?.id ?? null;
  const userEmail = user?.email ?? "";
  const userName = user?.name ?? "";

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [secret, setSecret] = useState(false);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [synced, setSynced] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [replyingId, setReplyingId] = useState<string | null>(null);
  const [lookupEmail, setLookupEmail] = useState("");

  useEffect(() => {
    ensureAdminSeeded();
    let cancel = false;
    const email = userId && !isAdmin ? userEmail : savedQaEmail();
    if (email) rememberQaEmail(email);
    const view = new URLSearchParams(window.location.search).get("qaView") || "";
    const cut = view.indexOf(".");
    if (cut > 0) rememberQaViewer(view.slice(0, cut), view.slice(cut + 1));
    void refreshQa(productId, { staff: isAdmin, email }).finally(() => {
      if (!cancel) setSynced(true);
    });
    return () => {
      cancel = true;
    };
  }, [ensureAdminSeeded, productId, isAdmin, userId, userEmail]);

  useEffect(() => {
    if (userId && !isAdmin) {
      setName(userName || "");
      setEmail((current) => current || userEmail || "");
    }
  }, [userId, userEmail, userName, isAdmin]);

  const list = useMemo(() => {
    const fromStore = items.filter((i) => i.productId === productId);
    if (!synced && fromStore.length === 0) return initialItems;
    return fromStore;
  }, [items, productId, initialItems, synced]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);

    const authorName = name.trim() || "고객";
    const q = question.trim();
    const authorEmail = email.trim();
    if (!q) {
      setError("문의 내용을 입력해 주세요.");
      return;
    }
    if (authorEmail && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(authorEmail)) {
      setError("이메일 형식을 확인해 주세요.");
      return;
    }

    setBusy(true);
    try {
      const res = await fetch("/api/qa", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          productId,
          productName,
          authorName,
          authorEmail: authorEmail || undefined,
          question: q,
          visibility: secret ? "private" : "public",
        }),
      });
      const data = (await res.json()) as {
        ok?: boolean;
        message?: string;
        viewerToken?: string;
        item?: QaItem | null;
      };
      if (!res.ok || !data.ok) {
        setError(data.message || "문의를 등록하지 못했습니다.");
        return;
      }
      if (data.item?.id && data.viewerToken) {
        rememberQaViewer(data.item.id, data.viewerToken);
      }
      if (authorEmail) rememberQaEmail(authorEmail);
      setQuestion("");
      setSecret(false);
      setEmail("");
      await refreshQa(productId, { staff: isAdmin, email: authorEmail || savedQaEmail() });
      const mailed = authorEmail ? " 답글이 등록되면 입력하신 이메일로 보내 드립니다." : "";
      setNotice(
        secret
          ? `비밀 문의로 등록되었습니다. 다른 고객에게는 문의가 있다는 사실만 보이고, 문의하신 고객님만 답글을 확인할 수 있습니다.${mailed || " 지금 사용하신 브라우저로 이 페이지에 다시 오시면 답글을 보실 수 있습니다."}`
          : `질문이 등록되었습니다. 이 페이지를 보는 누구나 확인할 수 있습니다.${mailed}`,
      );
    } catch {
      setError("문의를 등록하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  async function onReply(e: FormEvent, qaId: string) {
    e.preventDefault();
    if (!isAdmin || !user) return;
    setError(null);
    const text = (drafts[qaId] || "").trim();
    if (!text) {
      setError("답변 내용을 입력해 주세요.");
      return;
    }
    const res = await fetch("/api/qa", {
      method: "PATCH",
      credentials: "include",
      headers: qaStaffHeaders(),
      body: JSON.stringify({ id: qaId, answer: text, answeredBy: user.name }),
    });
    const data = (await res.json()) as { ok?: boolean; message?: string };
    if (!res.ok || !data.ok) {
      setError(data.message || "답변을 저장하지 못했습니다.");
      return;
    }
    const result = answerQa(qaId, text, user.name);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    await refreshQa(productId, { staff: true });
    setDrafts((d) => {
      const next = { ...d };
      delete next[qaId];
      return next;
    });
    setReplyingId(null);
    setNotice("답변이 등록되었습니다.");
  }

  return (
    <div className="engage-panel">
      <div className="engage-panel__toolbar">
        <p className="engage-panel__count">
          <MessageCircleQuestion size={16} aria-hidden />
          등록된 문의 {list.length}
          {isAdmin ? (
            <Link href="/account/admin/qa" className="engage-admin-link">
              관리 목록
            </Link>
          ) : null}
        </p>
        {isAdmin ? (
          <span className="engage-admin-badge">관리자 · 답변 모드</span>
        ) : null}
      </div>

      {notice ? <p className="engage-banner engage-banner--ok">{notice}</p> : null}
      {error ? <p className="engage-banner engage-banner--err">{error}</p> : null}

      {!isAdmin ? (
        <form className="engage-form" onSubmit={onSubmit}>
          <label className="engage-field">
            <span>문의 내용</span>
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              required
              rows={4}
              maxLength={2000}
              placeholder="사이즈, 배송, 구성품 등 궁금한 점을 남겨 주세요."
            />
          </label>

          <label className="engage-check">
            <input
              type="checkbox"
              checked={secret}
              onChange={(e) => setSecret(e.target.checked)}
            />
            <span>비밀 문의로 남기기. 내용은 숨기고, 문의가 있다는 사실만 표시됩니다. 답글은 작성하신 고객님만 볼 수 있습니다.</span>
          </label>

          <p className="engage-form__note">
            답글을 이메일로 받아보시려면 주소를 남겨 주십시오. 답변이 등록되면 그 주소로 내용을 보내 드립니다.
          </p>

          <div className="engage-form__grid engage-form__grid--2">
            <label className="engage-field">
              <span>이름 (선택)</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="비워 두면 고객으로 표시됩니다"
                autoComplete="name"
              />
            </label>
            <label className="engage-field">
              <span>이메일 (선택)</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="답글을 받으실 주소"
                autoComplete="email"
                inputMode="email"
              />
            </label>
          </div>

          {secret ? (
            <p className="engage-form__hint">
              비밀 문의는 내용은 공개되지 않고 등록 여부만 표시됩니다. 문의하신 고객님은 이 페이지에서 답글을 확인할 수 있습니다. 이메일을 남기지 않으시면 지금 사용 중인 브라우저에서만 답글을 보실 수 있습니다.
            </p>
          ) : null}

          <button type="submit" className="btn btn-solid" disabled={busy}>
            {busy ? "등록 중…" : "문의 남기기"}
          </button>
        </form>
      ) : null}

      {!isAdmin ? (
        <form
          className="engage-form"
          onSubmit={(e) => {
            e.preventDefault();
            const next = lookupEmail.trim().toLowerCase();
            if (!next || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(next)) {
              setError("문의 때 남긴 이메일을 입력해 주세요.");
              return;
            }
            setError(null);
            rememberQaEmail(next);
            void refreshQa(productId, { email: next });
          }}
        >
          <label className="engage-field">
            <span>내 비밀 문의 답글 확인</span>
            <input
              type="email"
              value={lookupEmail}
              onChange={(e) => setLookupEmail(e.target.value)}
              placeholder="문의 때 남긴 이메일"
              autoComplete="email"
              inputMode="email"
            />
          </label>
          <button type="submit" className="btn btn-outline">
            내 답글 보기
          </button>
        </form>
      ) : null}

      <ul className="engage-list">
        {list.length === 0 ? (
          <li className="engage-empty">아직 등록된 문의가 없습니다.</li>
        ) : (
          list.map((item) => {
            const isPrivate = item.visibility === "private";
            const ownPrivate = isPrivate && item.question !== "비밀 문의입니다.";
            const shownEmail =
              item.authorEmail && (!isPrivate || isAdmin || ownPrivate)
                ? isAdmin || ownPrivate
                  ? item.authorEmail
                  : maskInquiryEmail(item.authorEmail)
                : undefined;
            return (
            <li key={item.id} className="engage-item">
              <div className="engage-item__meta">
                <span className="engage-item__author">
                  {isAdmin ? item.authorName : maskName(item.authorName)}
                </span>
                <span className="engage-item__dot" aria-hidden>
                  ·
                </span>
                <time dateTime={item.createdAt}>
                  {formatDate(item.createdAt)}
                </time>
                {isPrivate ? (
                  <span className="engage-pill">비밀</span>
                ) : null}
              </div>
              {shownEmail || (isAdmin && item.authorPhone) ? (
                <p className="engage-item__contact">
                  {[shownEmail, isAdmin ? item.authorPhone : undefined]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              ) : null}
              <p className="engage-item__body">{item.question}</p>
              {item.answer ? (
                <div className="engage-answer">
                  <p className="engage-answer__label">
                    Briq 답변
                    {isAdmin && item.answeredBy ? ` · ${item.answeredBy}` : ""}
                  </p>
                  <p>{item.answer}</p>
                  {isAdmin ? (
                    <button
                      type="button"
                      className="engage-answer__edit"
                      onClick={() => {
                        setReplyingId(item.id);
                        setDrafts((d) => ({
                          ...d,
                          [item.id]: item.answer || "",
                        }));
                      }}
                    >
                      답변 수정
                    </button>
                  ) : null}
                </div>
              ) : (
                <p className="engage-item__pending">답변 대기 중</p>
              )}

              {isAdmin && (replyingId === item.id || !item.answer) ? (
                <form
                  className="engage-reply"
                  onSubmit={(e) => onReply(e, item.id)}
                >
                  <label className="engage-field">
                    <span>관리자 답변</span>
                    <textarea
                      value={drafts[item.id] || ""}
                      onChange={(e) =>
                        setDrafts((d) => ({ ...d, [item.id]: e.target.value }))
                      }
                      rows={3}
                      required
                      placeholder="고객에게 전달할 답변을 작성해 주세요."
                    />
                  </label>
                  <div className="engage-reply__actions">
                    <button type="submit" className="btn btn-solid">
                      {item.answer ? "답변 저장" : "답변 등록"}
                    </button>
                    {item.answer ? (
                      <button
                        type="button"
                        className="btn btn-outline"
                        onClick={() => setReplyingId(null)}
                      >
                        취소
                      </button>
                    ) : null}
                  </div>
                </form>
              ) : null}
            </li>
            );
          })
        )}
      </ul>
    </div>
  );
}

function maskName(name: string) {
  const t = name.trim();
  if (t.length <= 1) return "*";
  if (t.length === 2) return `${t[0]}*`;
  return `${t[0]}${"*".repeat(Math.min(3, t.length - 2))}${t[t.length - 1]}`;
}

function formatDate(iso: string) {
  try {
    return new Intl.DateTimeFormat("ko-KR", {
      year: "numeric",
      month: "short",
      day: "numeric",
    }).format(new Date(iso));
  } catch {
    return iso.slice(0, 10);
  }
}
