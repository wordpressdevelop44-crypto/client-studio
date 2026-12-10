import React, { useMemo } from "react";
import { Audio } from "@remotion/media";
import type { Caption } from "@remotion/captions";
import { loadFont as loadArchivoBlack } from "@remotion/google-fonts/ArchivoBlack";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { TransitionSeries, springTiming } from "@remotion/transitions";
import {
  AbsoluteFill,
  CalculateMetadataFunction,
  Img,
  interpolate,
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

const Background: React.FC<{ bg: Bg; slug: string }> = ({ bg, slug }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  if ("color" in bg) {
    return <AbsoluteFill style={{ backgroundColor: bg.color === "cream" ? ORANGE.cream : ORANGE.navy }} />;
  }
  const t = frame / durationInFrames;
  return (
    <AbsoluteFill style={{ backgroundColor: ORANGE.navy, overflow: "hidden" }}>
      <Img
        src={staticFile(`images/${slug}/${bg.photo}`)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          scale: `${interpolate(t, [0, 1], bg.zoom ?? [1.04, 1.12])}`,
          translate: `${interpolate(t, [0, 1], bg.panX ?? [-10, 10])}px 0px`,
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(10,18,24,0.35) 0%, rgba(10,18,24,0.15) 30%, rgba(10,18,24,0.45) 62%, rgba(10,18,24,0.92) 100%)",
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

const Captions: React.FC<{ captions: Caption[] }> = ({ captions }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const nowMs = (frame / fps) * 1000;
  // Pages break after sentence-ending punctuation, after a comma once a page
  // has 3+ words, or at ~5 words, never leaving a single orphan word.
  const pages = useMemo(() => {
    const out: { startMs: number; endMs: number; tokens: { text: string; fromMs: number; toMs: number }[] }[] = [];
    let cur: Caption[] = [];
    const flush = () => {
      if (!cur.length) return;
      out.push({
        startMs: cur[0].startMs,
        endMs: cur[cur.length - 1].endMs,
        tokens: cur.map((c, i) => ({ text: i === 0 ? c.text.trimStart() : c.text, fromMs: c.startMs, toMs: c.endMs })),
      });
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
  }, [captions]);
  const page = pages.find((p, i) => {
    const next = pages[i + 1];
    const end = next ? next.startMs : p.endMs + 600;
    return nowMs >= p.startMs && nowMs < end;
  });
  if (!page) return null;
  return (
    <div style={{ position: "absolute", left: 72, right: 72, bottom: 150, display: "flex", justifyContent: "center" }}>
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

const Scene: React.FC<{ scene: ResolvedScene; slug: string; sourceLine: string }> = ({ scene, slug, sourceLine }) => {
  const light = "color" in scene.bg && scene.bg.color === "cream";
  const text = light ? ORANGE.ink : ORANGE.white;
  const accent = light ? ORANGE.accent : ORANGE.peach;
  const muted = light ? ORANGE.inkMuted : ORANGE.muted;
  const caps = scene.captions;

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
      <Background bg={scene.bg} slug={slug} />
      <Pill>{scene.pill}</Pill>
      {body}
      <Audio src={staticFile(scene.audioFile)} />
      <Captions captions={caps} />
      <div
        style={{
          position: "absolute",
          left: 72,
          right: 72,
          bottom: 70,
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

export const OrangeShort: React.FC<ResolvedBrief> = ({ slug, sourceLine, scenes }) => (
  <AbsoluteFill style={{ backgroundColor: ORANGE.navy }}>
    <TransitionSeries>
      {scenes.map((scene, i) => (
        <React.Fragment key={i}>
          <TransitionSeries.Sequence durationInFrames={scene.durationInFrames}>
            <Scene scene={scene} slug={slug} sourceLine={sourceLine} />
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
  </AbsoluteFill>
);

export const calculateOrangeMetadata: CalculateMetadataFunction<ResolvedBrief> = ({ props }) => {
  const total =
    props.scenes.reduce((s, sc) => s + sc.durationInFrames, 0) - Math.max(0, props.scenes.length - 1) * ORANGE_TRANSITION;
  return { durationInFrames: Math.max(30, total) };
};

export const EMPTY_BRIEF: ResolvedBrief = { slug: "", sourceLine: "", scenes: [] };
