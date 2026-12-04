// Text effects for SungLine (lyric.ts `mode`): twelve ways a sung line can appear, each a pure function of song time.
// Ideas after the public previews of reactbits.dev (free text animations + Pro "Reveal & Decode"); the code is our own
// (their licence forbids passing on their components, also as ports). See references/engine.md "Text effects".
//
//   blur       words come out of a blur                    calm verses, ballads
//   split      letters rise and tip into place             pop chorus
//   shiny      a light streak runs over each sung word     held notes, titles, gold
//   cipher     scrambled glyphs decode into the letters    tech / AI songs
//   highlight  line blurs in dim, key words get a marker   explainer songs, the message of a chorus
//   luminous   a soft spotlight glides with the voice      karaoke without a ball, thoughtful parts
//   ghost      typed, with a grey "AI completion" ahead    AI, assistant, machine voice
//   lottery    every letter is a slot reel that locks      numbers, years, game show
//   neon       each word flickers on like a neon tube      night, city, retro
//   echo       ghost copies trail in behind each word      echo, backing vocals, call and answer
//   mask       words rise out of a slot, filled with a moving gradient   titles, chapters
//   pressure   weight of the sung word follows the vocal loudness        loud choruses, shouts (needs a variable font)

import { SEED, beatAt } from './lyrics';
import './textfx.css';
import { clamp, easeOut, easeOutBack, hash, mk, prog } from './util';
import { leadEnv } from './vocal';

export const FX_MODES = ['blur', 'split', 'shiny', 'cipher', 'highlight', 'luminous', 'ghost', 'lottery', 'neon', 'echo', 'mask', 'pressure'] as const;
export type FxMode = (typeof FX_MODES)[number];
export const isFxMode = (m: string): m is FxMode => (FX_MODES as readonly string[]).includes(m);

export interface FxChar { span: HTMLElement; at: number; w: number; ch: string }
export interface FxWord { span: HTMLElement; s: number; e: number; text: string; held: boolean }
export interface FxLine {
  el: HTMLElement;
  chars: FxChar[];
  words: FxWord[];
  /** first word start (already minus LEAD) */
  t0: number;
  /** highlight: word indices to mark (default: capitalised words after the first, else the two longest) */
  keys?: number[];
  /** ghost: how many letters the grey completion runs ahead (default 16) */
  ahead?: number;
}

const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#%&@$*+=/<>?';
const glyph = (n: number) => GLYPHS[Math.floor(hash(n + SEED * 7.31) * GLYPHS.length)];
const isLetter = (c: string) => /[\p{L}\p{N}]/u.test(c);
const byWord = (L: FxLine) => L.words.map((_, i) => L.chars.filter((c) => c.w === i));

/** Build the effect on a finished SungLine and return its per-frame update. */
export function makeFx(mode: FxMode, L: FxLine): (t: number) => void {
  L.el.classList.add('fx', `fx-${mode}`);
  return BUILD[mode](L);
}

const BUILD: Record<FxMode, (L: FxLine) => (t: number) => void> = {
  blur: (L) => (t) => {
    for (const w of L.words) {
      if (w.held) continue;
      const p = easeOut(prog(t, w.s, w.s + 0.4));
      w.span.style.opacity = p.toFixed(3);
      w.span.style.filter = p < 1 ? `blur(${((1 - p) * 0.35).toFixed(3)}em)` : '';
      w.span.style.transform = `translateY(${((1 - p) * 0.35).toFixed(3)}em)`;
    }
  },

  split: (L) => (t) => {
    for (const c of L.chars) {
      const p = clamp((t - c.at) / 0.32);
      const b = 1 - easeOutBack(p);
      c.span.style.opacity = clamp(p * 3).toFixed(3);
      c.span.style.transform = `translateY(${(b * 0.9).toFixed(3)}em) rotate(${(b * 12).toFixed(2)}deg)`;
    }
  },

  shiny: (L) => (t) => {
    for (const w of L.words) {
      if (w.held) continue;
      const a = prog(t, w.s, w.s + 0.2);
      const sweep = prog(t, w.s, w.s + Math.max(0.5, w.e - w.s + 0.2));
      w.span.style.opacity = (0.18 + 0.82 * a).toFixed(3);
      w.span.style.backgroundPosition = `${(130 - sweep * 160).toFixed(1)}% 50%`;
    }
  },

  cipher: (L) => {
    const parts = L.chars.map((c) => {
      c.span.textContent = '';
      const real = mk('i', 'fx-real', c.span, c.ch);
      const fake = mk('b', 'fx-fake', c.span);
      return { c, real, fake };
    });
    return (t) => {
      parts.forEach(({ c, real, fake }, k) => {
        const start = c.at - 0.3;
        if (t < start) {
          real.style.visibility = 'hidden';
          fake.textContent = '';
        } else if (t < c.at && isLetter(c.ch)) {
          real.style.visibility = 'hidden';
          fake.textContent = glyph(Math.floor(t * 22) * 13 + k * 7);
        } else {
          real.style.visibility = t >= start ? 'visible' : 'hidden';
          fake.textContent = '';
        }
      });
    };
  },

  highlight: (L) => {
    const clean = (s: string) => s.replace(/[^\p{L}]/gu, '');
    let keys = L.keys;
    if (!keys) {
      keys = L.words.map((w, i) => ({ i, s: clean(w.text) })).filter((o) => o.i > 0 && o.s.length >= 4 && /^\p{Lu}/u.test(o.s)).map((o) => o.i);
      if (!keys.length) keys = L.words.map((w, i) => ({ i, n: clean(w.text).length })).sort((a, b) => b.n - a.n).slice(0, 2).map((o) => o.i);
      keys = keys.slice(0, 3);
    }
    keys.forEach((i) => L.words[i]?.span.classList.add('fx-key'));
    return (t) => {
      const lineIn = easeOut(prog(t, L.t0 - 0.6, L.t0));
      L.el.style.opacity = lineIn.toFixed(3);
      L.el.style.filter = lineIn < 1 ? `blur(${((1 - lineIn) * 8).toFixed(2)}px)` : '';
      L.words.forEach((w, i) => {
        w.span.style.opacity = (0.3 + 0.7 * prog(t, w.s, w.s + 0.15)).toFixed(3);
        if (keys!.includes(i)) w.span.style.backgroundSize = `${(easeOut(prog(t, w.s + LEAD_HL, w.s + LEAD_HL + 0.45)) * 100).toFixed(1)}% 100%`;
      });
    };
  },

  luminous: (L) => {
    let width = -1;
    let cpos: number[][] = [];
    let wpos: number[][] = [];
    let R = 100;
    const measure = () => {
      const r0 = L.el.getBoundingClientRect();
      const k = r0.width / (L.el.offsetWidth || 1) || 1; // undo the scene's scale/bump
      const mid = (e: HTMLElement) => {
        const r = e.getBoundingClientRect();
        return [(r.left + r.width / 2 - r0.left) / k, (r.top + r.height / 2 - r0.top) / k];
      };
      cpos = L.chars.map((c) => mid(c.span));
      wpos = L.words.map((w) => mid(w.span));
      R = 2.4 * (parseFloat(getComputedStyle(L.el).fontSize) || 40);
      width = L.el.offsetWidth;
    };
    return (t) => {
      if (L.el.offsetWidth !== width) measure();
      const ws = L.words;
      let k = ws.findIndex((w) => w.s > t) - 1;
      if (k === -2) k = ws.length - 1;
      let x: number, y: number;
      if (k < 0) [x, y] = wpos[0];
      else if (k >= ws.length - 1) [x, y] = wpos[ws.length - 1];
      else {
        const f = easeInOutQ((t - ws[k].s) / Math.max(0.05, ws[k + 1].s - ws[k].s));
        x = wpos[k][0] + (wpos[k + 1][0] - wpos[k][0]) * f;
        y = wpos[k][1] + (wpos[k + 1][1] - wpos[k][1]) * f;
      }
      const lineIn = prog(t, L.t0 - 0.6, L.t0 - 0.1);
      L.chars.forEach((c, i) => {
        const d = Math.hypot(cpos[i][0] - x, (cpos[i][1] - y) * 1.6) / R;
        const g = Math.exp(-d * d) * (k < 0 ? 0.3 : 1);
        const base = t >= ws[c.w].s ? 0.42 : 0.16;
        c.span.style.opacity = (lineIn * (base + (1 - base) * g)).toFixed(3);
        c.span.style.textShadow = g > 0.05 ? `0 0 ${(0.6 * g).toFixed(2)}em rgba(255, 240, 200, ${(0.8 * g).toFixed(2)})` : 'none';
      });
      for (const w of ws) if (w.held) w.span.style.opacity = lineIn.toFixed(3);
    };
  },

  ghost: (L) => {
    const ahead = L.ahead ?? 16;
    return (t) => {
      let typed = -1;
      L.chars.forEach((c, i) => { if (t >= c.at) typed = i; });
      const lineIn = prog(t, L.t0 - 0.7, L.t0 - 0.5);
      const reach = typed + ahead + Math.floor(hash(typed + SEED) * 5);
      L.chars.forEach((c, i) => {
        c.span.classList.remove('caret');
        c.span.classList.toggle('fx-ghosted', i > typed);
        c.span.style.opacity = i <= typed ? '1' : lineIn > 0 && i <= reach ? (0.32 * lineIn).toFixed(3) : '0';
      });
      const done = typed === L.chars.length - 1;
      const blink = beatAt(t) % 1 < 0.55;
      const at = L.chars[Math.max(0, typed)];
      if (at && lineIn > 0 && (!done || blink)) at.span.classList.add('caret');
    };
  },

  lottery: (L) => {
    const reels = L.chars.map((c) => {
      c.span.textContent = '';
      const reel = mk('span', 'fx-reel', c.span);
      return { c, reel, a: mk('span', '', reel), b: mk('span', '', reel) };
    });
    return (t) => {
      reels.forEach(({ c, reel, a, b }, k) => {
        const lock = c.at, spin = lock - 0.55;
        if (t < spin) {
          c.span.style.opacity = '0';
          return;
        }
        c.span.style.opacity = '1';
        if (t < lock && isLetter(c.ch)) {
          const v = t * 26 + k * 0.37, n = Math.floor(v);
          a.textContent = glyph(n * 17 + k);
          b.textContent = glyph((n + 1) * 17 + k);
          reel.style.transform = `translateY(${(-(v - n)).toFixed(3)}em)`;
          c.span.classList.add('fx-spin');
        } else {
          a.textContent = c.ch;
          b.textContent = '';
          reel.style.transform = `translateY(${((1 - easeOutBack(prog(t, lock, lock + 0.3))) * -0.35).toFixed(3)}em)`;
          c.span.classList.remove('fx-spin');
        }
      });
    };
  },

  neon: (L) => (t) => {
    const pulse = 0.85 + 0.15 * leadEnv(t);
    L.words.forEach((w, i) => {
      const p = (t - w.s) / 0.4;
      const on = p < 0 ? 0 : p >= 1 ? 1 : hash(Math.floor(t * 30) + i * 31 + SEED) < 0.25 + p * 0.7 ? 1 : 0.12;
      const o = on * pulse;
      w.span.style.opacity = (0.14 + 0.86 * o).toFixed(3);
      w.span.style.textShadow = o > 0.2 ? `0 0 ${(0.25 * o).toFixed(2)}em var(--neon, #ff3fa0), 0 0 ${(0.7 * o).toFixed(2)}em var(--neon, #ff3fa0)` : 'none';
      w.span.classList.toggle('fx-lit', on > 0.5);
    });
  },

  echo: (L) => {
    const sets = L.words.map((w) => {
      if (w.held) return null;
      const ghosts = [3, 2, 1].map((k) => mk('span', `fx-echo g${k}`, w.span, w.text));
      w.span.prepend(...ghosts);
      return ghosts.reverse(); // g1 nearest
    });
    const chars = byWord(L);
    return (t) => {
      L.words.forEach((w, i) => {
        const g = sets[i];
        if (!g) return;
        const p = prog(t, w.s, w.s + 0.55);
        for (const c of chars[i]) {
          c.span.style.opacity = clamp(p * 4).toFixed(3);
          c.span.style.transform = `translateX(${((1 - easeOut(p)) * 0.6).toFixed(3)}em)`;
        }
        g.forEach((el, k) => {
          const d = (k + 1) * 0.12;
          const lag = easeOut(clamp((p - d) / (1 - d)));
          el.style.opacity = p > 0 && p < 1 ? ((0.5 - k * 0.13) * (1 - p) * 1.6).toFixed(3) : '0';
          el.style.transform = `translateX(${((1 - lag) * (0.6 + (k + 1) * 0.55)).toFixed(3)}em)`;
        });
      });
    };
  },

  mask: (L) => {
    const inner = L.words.map((w) => {
      if (w.held) return null;
      const box = mk('span', 'fx-in');
      box.append(...Array.from(w.span.childNodes));
      w.span.appendChild(box);
      return box;
    });
    return (t) => {
      L.words.forEach((w, i) => {
        const box = inner[i];
        if (!box) return;
        const p = easeOut(prog(t, w.s, w.s + 0.45));
        box.style.transform = `translateY(${((1 - p) * 110).toFixed(1)}%)`;
        box.style.backgroundPosition = `${((t * 9) % 200).toFixed(1)}% ${(50 + 30 * Math.sin(t * 0.7)).toFixed(1)}%`;
      });
    };
  },

  pressure: (L) => {
    const chars = byWord(L);
    return (t) => {
      const e = leadEnv(t);
      L.words.forEach((w, i) => {
        const active = t >= w.s && t < w.e + 0.15;
        const done = t >= w.e + 0.15;
        chars[i].forEach((c, ci) => {
          let wght = 250;
          if (active) wght = 250 + 750 * Math.pow(e, 0.8) * (0.7 + 0.3 * Math.sin(ci * 1.3 - t * 9));
          else if (done) wght = 250 + 400 * leadEnv(w.e - 0.1);
          c.span.style.opacity = prog(t, w.s, w.s + 0.12).toFixed(3);
          c.span.style.fontWeight = String(Math.round(clamp(wght, 200, 900))); // variable fonts take any weight
          c.span.style.transform = active ? `scaleY(${(1 + 0.18 * e).toFixed(3)})` : 'none';
        });
      });
    };
  },
};

const LEAD_HL = 0.08; // the marker starts when the word is really sung (w.s already includes LEAD)
const easeInOutQ = (x: number) => {
  x = clamp(x);
  return x * x * (3 - 2 * x);
};
