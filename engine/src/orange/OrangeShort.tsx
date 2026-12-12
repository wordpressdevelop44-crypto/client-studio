import React, { useMemo } from "react";
import { Audio } from "@remotion/media";
import type { Caption } from "@remotion/captions";
import { loadFont as loadArchivoBlack } from "@remotion/google-fonts/ArchivoBlack";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { TransitionSeries, springTiming } from "@remotion/transitions";
import {
  AbsoluteFill,
  CalculateMetadataFunction,
  Easing,
  Img,
  interpolate,
  Sequence,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  CurtainUnveilPresentation,
  DepthPushUpPresentation,
  ZoomBlurPresentation,
} from "../components/ModernTransitions";
import type { Bg, Cue, HeadlineLine, ResolvedBrief, ResolvedScene } from "./types";

/* ================================================================== */
/* Theme: "Editorial Orange" (client sample style)                     */
/* ================================================================== */

const { fontFamily: DISPLAY } = loadArchivoBlack("normal", { weights: ["400"], subsets: ["latin"] });
const { fontFamily: SANS } = loadInter("normal", { weights: ["500", "600", "700", "800"], subsets: ["latin"] });

export const ORANGE = {
  accent: "#E8663A",
  peach: "#F4A97F",
  navy: "#16242F",
  cream: "#EFE6DA",
  ink: "#1B2630",
  white: "#FFFFFF",
  muted: "rgba(255,255,255,0.62)",
  inkMuted: "rgba(27,38,48,0.55)",
};

export const ORANGE_FPS = 30;
export const ORANGE_TRANSITION = 16;

// Instagram, Facebook, TikTok and YouTube lay the account name, caption and buttons over the video: seen on Facebook
// 2026-12-12 over the lowest ~330 px, and buttons along the right edge. No text of ours goes there.
const SOURCE_BOTTOM = 380;
const CAPTION_BOTTOM = 430;
const CAPTION_SIDE = 120;

/* ================================================================== */
/* Timing helpers                                                      */
/* ================================================================== */

const norm = (s: string) => s.toLowerCase().replace(/[^\w']/g, "");

/** Resolve a cue (word in the voiceover, "word+N", frame number) to a frame. */
const cueFrame = (cue: Cue | undefined, captions: Caption[], fallback: number): number => {
  if (cue === undefined) return fallback;
  if (typeof cue === "number") return cue;
  const m = cue.match(/^(.*?)([+-]\d+)?$/);
  const word = norm(m?.[1] ?? cue);
  const offset = m?.[2] ? parseInt(m[2], 10) : 0;
  const cap = captions.find((c) => norm(c.text).startsWith(word));
  if (!cap) return fallback;
  return Math.max(0, Math.round((cap.startMs / 1000) * ORANGE_FPS) + offset);
};

/* ================================================================== */
/* Building blocks                                                     */
/* ================================================================== */

const useEntrance = (delay: number) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping: 200 }, durationInFrames: 18 });
};

const Reveal: React.FC<{ delay: number; children: React.ReactNode; y?: number; blur?: boolean }> = ({
  delay,
  children,
  y = 28,
  blur = true,
}) => {
  const p = useEntrance(delay);
  return (
    <div
      style={{
        opacity: p,
        translate: `0px ${interpolate(p, [0, 1], [y, 0])}px`,
        filter: blur ? `blur(${interpolate(p, [0, 1], [12, 0])}px)` : undefined,
      }}
    >
      {children}
    </div>
  );
};

const PAGE_SPEED = 3; // px per frame (90 px/s): a calm scroll
const PAGE_CLEAR = 10; // frames the page is shown (lightly dimmed) before it darkens under the text

/** A real dreamsalesjobs.com page section: shown clearly first, then dimmed under the text while it keeps scrolling. */
const PageScroll: React.FC<{ bg: Extract<Bg, { page: string }>; slug: string }> = ({ bg, slug }) => {
  const frame = useCurrentFrame();
  const { durationInFrames, width, height } = useVideoConfig();
  const pageH = ((bg.pageHeight ?? height) * width) / (bg.pageWidth ?? width);
  const room = Math.max(0, pageH - height);
  const travel = Math.min(room, PAGE_SPEED * durationInFrames);
  const y = interpolate(frame, [8, durationInFrames], [0, -travel], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.quad) });
  const dim = interpolate(frame, [PAGE_CLEAR, PAGE_CLEAR + 24], [0.25, 0.78], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const host = bg.url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
  return (
    <AbsoluteFill style={{ backgroundColor: ORANGE.white, overflow: "hidden" }}>
      <Img src={staticFile(`images/${slug}/${bg.page}`)} style={{ position: "absolute", left: 0, top: 0, width, translate: `0px ${y}px` }} />
      <AbsoluteFill style={{ backgroundColor: `rgba(10,18,24,${dim})` }} />
      <AbsoluteFill
        style={{ background: "linear-gradient(180deg, rgba(10,18,24,0) 55%, rgba(10,18,24,0.75) 100%)", opacity: dim / 0.78 }}
      />
      <div
        style={{
          position: "absolute", top: 162, left: 72, display: "flex", alignItems: "center", gap: 10,
          padding: "8px 16px", borderRadius: 999, backgroundColor: "rgba(10,18,24,0.72)", color: ORANGE.white,
          fontFamily: SANS, fontSize: 26, fontWeight: 600, letterSpacing: 0.2,
        }}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M7 10V7a5 5 0 0 1 10 0v3" fill="none" stroke="currentColor" strokeWidth="2.4" />
          <rect x="4.5" y="10" width="15" height="11" rx="2.5" fill="currentColor" />
        </svg>
        {host}
      </div>
    </AbsoluteFill>
  );
};

/* Scenes without a photo: a moving design background in the house colours (made here, nothing downloaded).
   Two soft glows drift slowly and a faint diagonal line pattern slides, so the picture is never static. */
const hashSeed = (s: string) => {
  let h = 7;
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) % 9973;
  return h;
};

const DesignBg: React.FC<{ color: "navy" | "cream"; seed: string; punchIn: boolean }> = ({ color, seed, punchIn }) => {
  const frame = useCurrentFrame();
  const light = color === "cream";
  const s = hashSeed(seed);
  const a = (s % 360) * (Math.PI / 180);
  const t = frame / 90; // one slow cycle every ~19 s
  const g1 = { x: 30 + 22 * Math.cos(a + t * 0.9), y: 28 + 14 * Math.sin(a + t * 0.7) };
  const g2 = { x: 72 + 20 * Math.cos(a * 1.7 - t * 0.8), y: 74 + 12 * Math.sin(a * 1.3 - t * 0.6) };
  const shift = (frame * 0.6 + (s % 40)) % 48;
  const punch = punchIn ? interpolate(frame, [0, ORANGE_TRANSITION], [1.08, 1], { extrapolateRight: "clamp" }) : 1;
  return (
    <AbsoluteFill style={{ backgroundColor: light ? ORANGE.cream : ORANGE.navy, overflow: "hidden" }}>
      <AbsoluteFill
        style={{
          scale: `${punch}`,
          background: [
            `radial-gradient(circle at ${g1.x}% ${g1.y}%, ${light ? "rgba(232,102,58,0.20)" : "rgba(232,102,58,0.34)"} 0%, rgba(232,102,58,0) 42%)`,
            `radial-gradient(circle at ${g2.x}% ${g2.y}%, ${light ? "rgba(244,169,127,0.34)" : "rgba(244,169,127,0.20)"} 0%, rgba(244,169,127,0) 38%)`,
          ].join(", "),
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `repeating-linear-gradient(135deg, ${light ? "rgba(27,38,48,0.05)" : "rgba(255,255,255,0.045)"} 0 2px, transparent 2px 48px)`,
          backgroundPosition: `${shift}px 0px`,
        }}
      />
      <AbsoluteFill
        style={{
          background: light
            ? "linear-gradient(180deg, rgba(239,230,218,0) 55%, rgba(239,230,218,0.6) 100%)"
            : "linear-gradient(180deg, rgba(10,18,24,0.10) 0%, rgba(10,18,24,0) 40%, rgba(10,18,24,0.55) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};

const Background: React.FC<{ bg: Bg; slug: string; punchIn: boolean; seed: string }> = ({ bg, slug, punchIn, seed }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  if ("color" in bg) return <DesignBg color={bg.color === "cream" ? "cream" : "navy"} seed={seed} punchIn={punchIn} />;
  if ("page" in bg) return <PageScroll bg={bg} slug={slug} />;
  const t = frame / durationInFrames;
  // Hook only: quick punch-in as the photo arrives (1.08 -> 1), on top of the slow Ken Burns zoom.
  const punch = punchIn ? interpolate(frame, [0, ORANGE_TRANSITION], [1.08, 1], { extrapolateRight: "clamp" }) : 1;
  return (
    <AbsoluteFill style={{ backgroundColor: ORANGE.navy, overflow: "hidden" }}>
      <Img
        src={staticFile(`images/${slug}/${bg.photo}`)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          scale: `${interpolate(t, [0, 1], bg.zoom ?? [1.04, 1.12]) * punch}`,
          translate: `${interpolate(t, [0, 1], bg.panX ?? [-10, 10])}px 0px`,
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(10,18,24,0.35) 0%, rgba(10,18,24,0.30) 18%, rgba(10,18,24,0.56) 30%, rgba(10,18,24,0.56) 60%, rgba(10,18,24,0.82) 76%, rgba(10,18,24,0.92) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};

const Pill: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ position: "absolute", top: 96, left: 72 }}>
    <Reveal delay={0} y={-12} blur={false}>
      <span
        style={{
          display: "inline-block",
          backgroundColor: ORANGE.accent,
          color: ORANGE.white,
          fontFamily: SANS,
          fontWeight: 800,
          fontSize: 28,
          letterSpacing: "0.08em",
          padding: "12px 26px",
          borderRadius: 999,
          textTransform: "uppercase",
          boxShadow: "0 8px 24px rgba(232,102,58,0.35)",
        }}
      >
        {children}
      </span>
    </Reveal>
  </div>
);

const Headline: React.FC<{ text: string; color: string; size: number; delay: number; shadow: boolean }> = ({
  text,
  color,
  size,
  delay,
  shadow,
}) => (
  <Reveal delay={delay}>
    <div
      style={{
        fontFamily: DISPLAY,
        fontSize: size,
        lineHeight: 0.98,
        color,
        textTransform: "uppercase",
        letterSpacing: "-0.01em",
        textShadow: shadow ? "0 6px 30px rgba(0,0,0,0.35)" : "none",
      }}
    >
      {text}
    </div>
  </Reveal>
);

const Small: React.FC<{ children: React.ReactNode; delay: number; color: string; size?: number; weight?: number }> = ({
  children,
  delay,
  color,
  size = 34,
  weight = 700,
}) => (
  <Reveal delay={delay} y={16}>
    <div style={{ fontFamily: SANS, fontSize: size, fontWeight: weight, color, lineHeight: 1.3 }}>{children}</div>
  </Reveal>
);

const Chip: React.FC<{ label: string; delay: number; hot?: boolean }> = ({ label, delay, hot }) => {
  const p = useEntrance(delay);
  return (
    <span
      style={{
        display: "inline-block",
        opacity: p,
        scale: `${interpolate(p, [0, 1], [0.8, 1])}`,
        backgroundColor: hot ? ORANGE.accent : ORANGE.white,
        color: hot ? ORANGE.white : ORANGE.ink,
        fontFamily: SANS,
        fontWeight: 800,
        fontSize: 32,
        letterSpacing: "0.05em",
        padding: "14px 28px",
        borderRadius: 999,
        textTransform: "uppercase",
      }}
    >
      {label}
    </span>
  );
};

const Step: React.FC<{ n: string; text: string; delay: number; hot?: boolean }> = ({ n, text, delay, hot }) => (
  <Reveal delay={delay} y={20}>
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 26,
        backgroundColor: hot ? "rgba(232,102,58,0.16)" : "rgba(255,255,255,0.06)",
        borderLeft: `6px solid ${hot ? ORANGE.accent : "rgba(255,255,255,0.35)"}`,
        borderRadius: 12,
        padding: "24px 28px",
      }}
    >
      <span style={{ fontFamily: DISPLAY, fontSize: 44, color: hot ? ORANGE.peach : ORANGE.white, minWidth: 120 }}>
        {n}
      </span>
      <span style={{ fontFamily: SANS, fontWeight: 700, fontSize: 36, color: ORANGE.white }}>{text}</span>
    </div>
  </Reveal>
);

const CheckRow: React.FC<{ n: string; text: string; delay: number }> = ({ n, text, delay }) => (
  <Reveal delay={delay} y={18} blur={false}>
    <div
      style={{
        display: "flex",
        gap: 24,
        alignItems: "center",
        backgroundColor: ORANGE.white,
        borderLeft: `6px solid ${ORANGE.accent}`,
        borderRadius: 8,
        padding: "22px 28px",
        boxShadow: "0 8px 24px rgba(27,38,48,0.08)",
      }}
    >
      <span style={{ fontFamily: DISPLAY, fontSize: 38, color: ORANGE.accent }}>{n}</span>
      <span
        style={{ fontFamily: SANS, fontSize: 38, fontWeight: 800, color: ORANGE.ink, letterSpacing: "0.02em", textTransform: "uppercase" }}
      >
        {text}
      </span>
    </div>
  </Reveal>
);

/* Key words, best first: the brief's "highlight" list; else the accent headline line, the other headline
   lines, then chips / steps / checklist items. Each caption line marks the token from the best tier it contains. */
const STOP = new Set(
  "the and for you your with that this what when where which from have will they them their there about into before after just only than then also more most some much very what's here here's it's don't".split(" "),
);

type KeyTiers = string[][];

const words = (texts: string[]) =>
  texts
    .join(" ")
    .split(/\s+/)
    .map(norm)
    .filter((w) => w.length >= 4 && !STOP.has(w));

const sceneKeys = (scene: ResolvedScene): KeyTiers => {
  if (scene.highlight?.length) return [scene.highlight.map(norm).filter(Boolean)];
  return [
    words(scene.headline.filter((l) => l.accent).map((l) => l.text)),
    words(scene.headline.filter((l) => !l.accent).map((l) => l.text)),
    words([
      ...("chips" in scene ? scene.chips.map((c) => c.label) : []),
      ...("steps" in scene ? scene.steps.map((s) => s.text) : []),
      ...("items" in scene ? scene.items.map((it) => it.text) : []),
    ]),
  ];
};

const matches = (word: string, keys: string[]) => {
  const w = norm(word);
  if (w.length < 2) return false;
  return keys.some((k) => w === k || (k.length >= 5 && w.length >= 4 && (w.startsWith(k) || k.startsWith(w))));
};

/** Index of the token to highlight in one caption line, or -1. Numbers win, then the best key tier. */
const pickKey = (tokens: { text: string }[], tiers: KeyTiers) => {
  const num = tokens.findIndex((t) => /\d/.test(t.text));
  if (num >= 0) return num;
  for (const keys of tiers) {
    const i = tokens.findIndex((t) => matches(t.text, keys));
    if (i >= 0) return i;
  }
  return -1;
};

const HIGHLIGHT_SWEEP_MS = 180;
const UNDERLINE_GROW_MS = 260;

/** box = orange box (hook only, loud); underline = thin orange line under the word (all other scenes, calm). */
type MarkStyle = "box" | "underline";

const Captions: React.FC<{ captions: Caption[]; keys: KeyTiers; mark: MarkStyle }> = ({ captions, keys, mark }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const nowMs = (frame / fps) * 1000;
  // Pages break after sentence-ending punctuation, after a comma once a page
  // has 3+ words, or at ~5 words, never leaving a single orphan word.
  const pages = useMemo(() => {
    const out: {
      startMs: number;
      endMs: number;
      key: number; // index of the one highlighted token, -1 = none
      tokens: { text: string; fromMs: number; toMs: number }[];
    }[] = [];
    let cur: Caption[] = [];
    const flush = () => {
      if (!cur.length) return;
      const tokens = cur.map((c, i) => ({ text: i === 0 ? c.text.trimStart() : c.text, fromMs: c.startMs, toMs: c.endMs }));
      // At most one highlight per line.
      out.push({ startMs: cur[0].startMs, endMs: cur[cur.length - 1].endMs, key: pickKey(tokens, keys), tokens });
      cur = [];
    };
    captions.forEach((c, i) => {
      cur.push(c);
      const t = c.text.trim();
      const remaining = captions.length - 1 - i;
      const nextEndsSentence = /[.?!]$/.test(captions[i + 1]?.text.trim() ?? "");
      const sentenceEnd = /[.?!]$/.test(t);
      const commaBreak = /,$/.test(t) && cur.length >= 3;
      const sizeBreak = cur.length >= 5 && remaining !== 1 && !(nextEndsSentence && cur.length < 6);
      if (sentenceEnd || commaBreak || sizeBreak) flush();
    });
    flush();
    return out;
  }, [captions, keys]);
  const page = pages.find((p, i) => {
    const next = pages[i + 1];
    const end = next ? next.startMs : p.endMs + 600;
    return nowMs >= p.startMs && nowMs < end;
  });
  if (!page) return null;
  return (
    <div style={{ position: "absolute", left: CAPTION_SIDE, right: CAPTION_SIDE, bottom: CAPTION_BOTTOM, display: "flex", justifyContent: "center" }}>
      <div
        style={{
          backgroundColor: "rgba(22,30,38,0.92)",
          borderRadius: 18,
          padding: "22px 34px",
          textAlign: "center",
          boxShadow: "0 16px 40px rgba(0,0,0,0.35)",
          maxWidth: "100%",
        }}
      >
        <p style={{ margin: 0, fontFamily: SANS, fontSize: 42, fontWeight: 800, lineHeight: 1.3, whiteSpace: "pre-wrap" }}>
          {page.tokens.map((tk, i) => {
            const active = nowMs >= tk.fromMs && nowMs < tk.toMs;
            if (i === page.key && mark === "underline") {
              // Thin orange line that grows under the word as it is spoken, then stays.
              const p = interpolate(nowMs, [tk.fromMs, tk.fromMs + UNDERLINE_GROW_MS], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
              const lead = tk.text.match(/^\s*/)?.[0] ?? "";
              return (
                <React.Fragment key={`${tk.fromMs}-${i}`}>
                  {lead}
                  <span
                    style={{
                      color: active ? ORANGE.peach : ORANGE.white,
                      backgroundImage: `linear-gradient(${ORANGE.accent}, ${ORANGE.accent})`,
                      backgroundRepeat: "no-repeat",
                      backgroundPosition: "left bottom",
                      backgroundSize: `${p * 100}% 5px`,
                      paddingBottom: 4,
                      boxDecorationBreak: "clone",
                      WebkitBoxDecorationBreak: "clone",
                    }}
                  >
                    {tk.text.trimStart()}
                  </span>
                </React.Fragment>
              );
            }
            if (i === page.key) {
              // Orange box that sweeps in from the left as the word is spoken, then stays.
              const p = interpolate(nowMs, [tk.fromMs, tk.fromMs + HIGHLIGHT_SWEEP_MS], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });
              const lead = tk.text.match(/^\s*/)?.[0] ?? "";
              return (
                <React.Fragment key={`${tk.fromMs}-${i}`}>
                  {lead}
                  <span
                    style={{
                      color: ORANGE.white,
                      backgroundImage: `linear-gradient(${ORANGE.accent}, ${ORANGE.accent})`,
                      backgroundRepeat: "no-repeat",
                      backgroundPosition: "left center",
                      backgroundSize: `${p * 100}% 100%`,
                      borderRadius: 10,
                      padding: "2px 10px",
                      margin: "0 -4px",
                      boxDecorationBreak: "clone",
                      WebkitBoxDecorationBreak: "clone",
                    }}
                  >
                    {tk.text.trimStart()}
                  </span>
                </React.Fragment>
              );
            }
            return (
              <span key={`${tk.fromMs}-${i}`} style={{ color: active ? ORANGE.peach : ORANGE.white }}>
                {tk.text}
              </span>
            );
          })}
        </p>
      </div>
    </div>
  );
};

const Column: React.FC<{ top: number; children: React.ReactNode; gap?: number }> = ({ top, children, gap = 10 }) => (
  <div style={{ position: "absolute", left: 72, right: 72, top, display: "flex", flexDirection: "column", gap }}>
    {children}
  </div>
);

/* ================================================================== */
/* One scene, any type                                                 */
/* ================================================================== */

const Scene: React.FC<{ scene: ResolvedScene; slug: string; sourceLine: string; hook: boolean }> = ({
  scene,
  slug,
  sourceLine,
  hook,
}) => {
  const light = "color" in scene.bg && scene.bg.color === "cream";
  const text = light ? ORANGE.ink : ORANGE.white;
  const accent = light ? ORANGE.accent : ORANGE.peach;
  const muted = light ? ORANGE.inkMuted : ORANGE.muted;
  const caps = scene.captions;
  // The orange box is a hook effect (it felt too busy on every line); later scenes get a thin underline.
  const keys = useMemo(() => sceneKeys(scene), [scene]);

  // Automatic stagger for elements without a cue.
  let auto = 2;
  const next = (cue?: Cue) => {
    const f = cueFrame(cue, caps, auto);
    auto = Math.max(auto, f) + 6;
    return f;
  };

  const headlines = (lines: HeadlineLine[], defaultSize: number) =>
    lines.map((l, i) => (
      <Headline
        key={i}
        text={l.text}
        color={l.accent ? accent : text}
        size={l.size ?? (l.accent ? Math.round(defaultSize * 1.12) : defaultSize)}
        delay={next(l.cue)}
        shadow={!light}
      />
    ));

  let body: React.ReactNode = null;
  if (scene.type === "title") {
    body = (
      <Column top={scene.kicker ? 560 : 600}>
        {scene.kicker ? (
          <>
            <Small delay={next(scene.kicker.cue)} color={accent} size={36} weight={800}>
              {scene.kicker.text.toUpperCase()}
            </Small>
            <div style={{ height: 14 }} />
          </>
        ) : null}
        {headlines(scene.headline, 118)}
        {scene.sub ? (
          <>
            <div style={{ height: 20 }} />
            <Small delay={next(scene.sub.cue)} color={text}>
              {scene.sub.text}
            </Small>
          </>
        ) : null}
        {scene.note ? (
          <Small delay={next(scene.note.cue)} size={26} weight={500} color={muted}>
            {scene.note.text}
          </Small>
        ) : null}
      </Column>
    );
  } else if (scene.type === "steps") {
    body = (
      <Column top={430} gap={22}>
        {headlines(scene.headline, 150)}
        {scene.sub ? (
          <Small delay={next(scene.sub.cue)} size={30} weight={600} color={muted}>
            {scene.sub.text}
          </Small>
        ) : null}
        <div style={{ height: 20 }} />
        {scene.steps.map((s, i) => (
          <Step key={i} n={s.n} text={s.text} hot={s.hot} delay={next(s.cue)} />
        ))}
      </Column>
    );
  } else if (scene.type === "chips") {
    body = (
      <Column top={560} gap={18}>
        {headlines(scene.headline, 150)}
        {scene.sub ? (
          <Small delay={next(scene.sub.cue)} color={text}>
            {scene.sub.text}
          </Small>
        ) : null}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 16, marginTop: 14 }}>
          {scene.chips.map((c, i) => (
            <Chip key={i} label={c.label} hot={c.hot} delay={next(c.cue)} />
          ))}
        </div>
      </Column>
    );
  } else if (scene.type === "checklist") {
    body = (
      <Column top={480} gap={20}>
        {headlines(scene.headline, 124)}
        <div style={{ height: 16 }} />
        {scene.items.map((it, i) => (
          <CheckRow key={i} n={String(i + 1).padStart(2, "0")} text={it.text} delay={next(it.cue)} />
        ))}
      </Column>
    );
  }

  return (
    <AbsoluteFill>
      <Background bg={scene.bg} slug={slug} punchIn={hook} seed={`${slug}:${scene.pill}`} />
      <Pill>{scene.pill}</Pill>
      {body}
      <Audio src={staticFile(scene.audioFile)} />
      <Captions captions={caps} keys={keys} mark={hook ? "box" : "underline"} />
      <div
        style={{
          position: "absolute",
          left: 72,
          right: CAPTION_SIDE,
          bottom: SOURCE_BOTTOM,
          fontFamily: SANS,
          fontSize: 22,
          fontWeight: 500,
          color: muted,
        }}
      >
        {sourceLine}
      </div>
    </AbsoluteFill>
  );
};

/* ================================================================== */
/* Composition                                                         */
/* ================================================================== */

const timing = springTiming({ config: { damping: 200 }, durationInFrames: ORANGE_TRANSITION });

const pickTransition = (from: Bg, to: Bg) => {
  if ("color" in to) return DepthPushUpPresentation; // into a flat card
  if ("color" in from) return CurtainUnveilPresentation; // back to a photo
  return ZoomBlurPresentation; // photo to photo
};

/** Frames where scene i+1 starts sliding in (TransitionSeries overlaps scenes by ORANGE_TRANSITION). */
const sceneChanges = (scenes: ResolvedScene[]): number[] => {
  const out: number[] = [];
  let start = 0;
  scenes.forEach((s, i) => {
    if (i > 0) out.push(start);
    start += s.durationInFrames - ORANGE_TRANSITION;
  });
  return out;
};

const FLASH_FRAMES = 5; // ~0.16 s
const HOOK_CHANGES = 1; // scene changes that get the flash + whoosh
// The whoosh is loudest ~7 frames into the sound; starting it 5 frames early puts its peak on frame f+2,
// the same frame as the flash peak, right as the next scene starts to move in.
const WHOOSH_LEAD = 5;
const FLASH_START = 1; // frames after the change starts (it used to sit mid-transition and felt late)

/** Thin orange bar along the top edge that fills from left to right over the whole Short. */
const ProgressBar: React.FC = () => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const p = Math.min(1, frame / Math.max(1, durationInFrames - 1));
  return (
    <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 8, backgroundColor: "rgba(22,36,47,0.18)" }}>
      <div style={{ width: `${p * 100}%`, height: "100%", backgroundColor: ORANGE.accent }} />
    </div>
  );
};

/** Background music: repeats under the whole Short, fades in over 1 s and out over the last 1.5 s.
 *  Each repeat is its own Sequence (not <Audio loop>), so the fade is timed on the whole video, not per repeat. */
const Music: React.FC<{ src: string; volume: number; loopSeconds: number }> = ({ src, volume, loopSeconds }) => {
  const { durationInFrames, fps } = useVideoConfig();
  const len = Math.max(fps, Math.round(loopSeconds * fps));
  const fadeOut = Math.max(fps + 1, durationInFrames - Math.round(fps * 1.5));
  const level = (f: number) =>
    interpolate(f, [0, fps, fadeOut, durationInFrames], [0, volume, volume, 0], {
      extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <>
      {Array.from({ length: Math.ceil(durationInFrames / len) }, (_, k) => (
        <Sequence key={`m${k}`} from={k * len} durationInFrames={len} layout="none">
          <Audio src={staticFile(src)} volume={(f) => level(f + k * len)} />
        </Sequence>
      ))}
    </>
  );
};

/** Short white flash right at the start of a transition, in sync with the whoosh. */
const Flashes: React.FC<{ at: number[] }> = ({ at }) => {
  const frame = useCurrentFrame();
  let o = 0;
  for (const f of at) {
    const d = frame - (f + FLASH_START);
    if (d >= 0 && d < FLASH_FRAMES) o = Math.max(o, interpolate(d, [0, 1, FLASH_FRAMES], [0.28, 0.32, 0]));
  }
  return o > 0 ? <AbsoluteFill style={{ backgroundColor: ORANGE.white, opacity: o, pointerEvents: "none" }} /> : null;
};

export const OrangeShort: React.FC<ResolvedBrief> = ({ slug, sourceLine, scenes, whoosh, music, musicVolume, musicSeconds }) => {
  // Flash + whoosh only on the change out of the hook scene; later changes keep the plain transitions.
  const changes = useMemo(() => sceneChanges(scenes).slice(0, HOOK_CHANGES), [scenes]);
  return (
  <AbsoluteFill style={{ backgroundColor: ORANGE.navy }}>
    {music ? <Music src={music} volume={musicVolume ?? 0.1} loopSeconds={musicSeconds ?? 24} /> : null}
    {whoosh
      ? changes.map((f) => (
          <Sequence key={`w${f}`} from={Math.max(0, f - WHOOSH_LEAD)} durationInFrames={ORANGE_FPS} layout="none">
            <Audio src={staticFile(whoosh)} volume={0.35} />
          </Sequence>
        ))
      : null}
    <TransitionSeries>
      {scenes.map((scene, i) => (
        <React.Fragment key={i}>
          <TransitionSeries.Sequence durationInFrames={scene.durationInFrames}>
            <Scene scene={scene} slug={slug} sourceLine={sourceLine} hook={i === 0} />
          </TransitionSeries.Sequence>
          {i < scenes.length - 1 ? (
            <TransitionSeries.Transition
              timing={timing}
              presentation={{ component: pickTransition(scene.bg, scenes[i + 1].bg), props: {} }}
            />
          ) : null}
        </React.Fragment>
      ))}
    </TransitionSeries>
    <Flashes at={changes} />
    <ProgressBar />
  </AbsoluteFill>
  );
};

export const calculateOrangeMetadata: CalculateMetadataFunction<ResolvedBrief> = ({ props }) => {
  const total =
    props.scenes.reduce((s, sc) => s + sc.durationInFrames, 0) - Math.max(0, props.scenes.length - 1) * ORANGE_TRANSITION;
  return { durationInFrames: Math.max(30, total) };
};

export const EMPTY_BRIEF: ResolvedBrief = { slug: "", sourceLine: "", scenes: [] };
