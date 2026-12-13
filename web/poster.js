// 공고 하나를 포스터 한 장으로 그린다. 그림은 활동 유형이, 색과 글꼴은 공고 번호가 정하므로 같은 공고는 언제나 같은 모습이다.

import { el } from "./dom.js";

const PALETTES = [
  { bg: "#2d4bff", ink: "#ffffff", a: "#ff8ac0", b: "#ffd9e8", c: "#0f1f8f", d: "#b9c6ff" },
  { bg: "#ff5b36", ink: "#191817", a: "#ffe1d6", b: "#ffb39f", c: "#191817", d: "#8f1f06" },
  { bg: "#ffc2da", ink: "#191817", a: "#191817", b: "#e0173f", c: "#ff7fb0", d: "#ffffff" },
  { bg: "#ffd02e", ink: "#191817", a: "#e0401a", b: "#ffffff", c: "#191817", d: "#c98f00" },
  { bg: "#9fd8ff", ink: "#10204a", a: "#10204a", b: "#ff5b36", c: "#ffffff", d: "#4b9be0" },
  { bg: "#f4f2ee", ink: "#191817", a: "#e0173f", b: "#2d4bff", c: "#191817", d: "#ffc2da" },
  { bg: "#c8102e", ink: "#ffffff", a: "#ffc2da", b: "#ffffff", c: "#191817", d: "#8f0a24" },
];
const FONTS = ["Gasoek One", "Black Han Sans", "Bagel Fat One"];

// 300 x 360 좌표. 제목이 놓이는 위쪽 절반은 비워 둔다.
const ART = {
  해커톤: (p) => `<circle cx="214" cy="290" r="112" fill="${p.a}"/><path d="M102 290a112 112 0 0 1 224 0z" fill="${p.b}"/>
    <path d="M0 290h150v70H0z" fill="${p.c}"/><circle cx="54" cy="290" r="54" fill="${p.ink === "#ffffff" ? "#ffffff" : p.d}"/><path d="M0 290h108a54 54 0 0 1-108 0z" fill="${p.d}"/>`,
  창업: (p, n) => n
    ? `<text x="312" y="374" text-anchor="end" class="numeral" fill="${p.a}">${n}</text>`
    : `<path d="M300 176v184H116z" fill="${p.a}"/><path d="M0 360 176 184l28 28L56 360z" fill="${p.c}"/><path d="M128 168h92v92z" fill="${p.c}"/>`,
  공모전: (p) => [[20, 48], [73, 92], [126, 68], [179, 132]].map(([x, h]) => `<path d="M${x} ${360 - h}h45v${h}h-45z" fill="${p.a}"/>`).join("")
    + `<path d="M232 162h45v198h-45z" fill="${p.b}"/>`,
  서포터즈: (p) => `<path d="M96 190h204v140H150l-34 30v-30H96z" fill="${p.a}"/><path d="M0 248h168v84H62l-28 28v-28H0z" fill="${p.b}"/>`,
  봉사: (p) => `<path d="M168 360C60 286 60 190 128 190c26 0 40 22 40 40 0-18 14-40 40-40 68 0 68 96-40 170z" fill="${p.b}"/><path d="M0 300h300v60H0z" fill="${p.a}"/>`,
  인턴: (p) => `<path d="M120 170h180v190H120z" fill="${p.a}"/><path d="M0 254h120v106H0z" fill="${p.d}"/>`
    + [0, 1, 2, 3].flatMap((r) => [0, 1, 2].map((c) => `<path d="M${142 + c * 50} ${192 + r * 42}h28v24h-28z" fill="${(r + c) % 3 ? p.bg : p.b}"/>`)).join(""),
  교육: (p) => `<path d="M0 316h262v44H0z" fill="${p.a}"/><path d="M28 272h236v44H28z" fill="${p.b}"/><path d="M0 228h212v44H0z" fill="${p.c}"/><path d="M60 184h176v44H60z" fill="${p.d}"/>`,
  기타: (p) => `<circle cx="300" cy="360" r="190" fill="${p.a}"/><circle cx="300" cy="360" r="128" fill="${p.b}"/><circle cx="300" cy="360" r="66" fill="${p.bg}"/>`,
};

const width = (s) => [...s].reduce((w, ch) => w + (/[ㄱ-￿]/.test(ch) ? 0.95 : ch === " " ? 0.3 : /[A-Z0-9]/.test(ch) ? 0.68 : 0.56), 0);

/** 제목이 포스터 위쪽 절반 안에 들어가는 가장 큰 글자 크기(포스터 너비의 %). */
export function fit(title) {
  const words = title.split(/\s+/).map(width);
  for (let size = 14; size > 6; size -= 0.5) {
    const room = 86 / size;
    let lines = 1, x = 0;
    for (const w of words) {
      if (x && x + 0.3 + w > room) { lines++; x = 0; }
      x += (x ? 0.3 : 0) + w;
    }
    if (Math.max(...words) <= room && lines * size * 1.08 <= 46) return size;
  }
  return 6;
}

export const plainTitle = (t) => t.replace(/^\s*[[(【][^\])】]*[\])】]\s*/, "").trim() || t;

export function look(card) {
  const n = Number((card.opp_id.match(/\d+/) || [1])[0]) - 1;
  return { ...PALETTES[n % PALETTES.length], font: FONTS[n % FONTS.length] };
}

export function poster(card) {
  const p = look(card);
  const title = plainTitle(card.title);
  const edition = card.category === "창업" ? (title.match(/(\d{1,2})\s*기(?!\S)/) || [])[1] : null;
  const shown = edition ? title.replace(/\s*\d{1,2}\s*기(?!\S)/, "") : title;

  const art = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  art.setAttribute("viewBox", "0 0 300 360");
  art.setAttribute("aria-hidden", "true");
  art.innerHTML = (ART[card.category] || ART.기타)(p, edition); // 고정된 도형과 숫자만 들어간다

  const name = el("span", { class: "poster-title" }, shown);
  const box = el("span", { class: "poster" }, art, name, card.host && el("span", { class: "poster-host" }, card.host));
  box.style.setProperty("--bg", p.bg);
  box.style.setProperty("--ink", p.ink);
  box.style.setProperty("--font", `"${p.font}"`);
  box.style.setProperty("--size", fit(shown));
  return box;
}
