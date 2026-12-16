import React from "react";
import { loadFont as loadArchivoBlack } from "@remotion/google-fonts/ArchivoBlack";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { AbsoluteFill, CalculateMetadataFunction, useCurrentFrame } from "remotion";
import { ORANGE } from "./OrangeShort";

/* Instagram carousel in the same "Editorial Orange" look as the Shorts.
   One frame = one slide: render with `--sequence --image-format=png` (scripts/make_carousel.py does this). */

const { fontFamily: DISPLAY } = loadArchivoBlack("normal", { weights: ["400"], subsets: ["latin"] });
const { fontFamily: SANS } = loadInter("normal", { weights: ["500", "600", "700", "800"], subsets: ["latin"] });

export type CarouselSlide = {
  headline: string; // 5 words or less
  key: string; // one word of the headline, shown in orange
  line: string; // one short line under the headline
};
export type CarouselProps = {
  slides: CarouselSlide[];
  brand: string;
  site: string;
};

export const CAROUSEL_W = 1080;
export const CAROUSEL_H = 1350; // 4:5, the tallest feed size Instagram shows in full
export const EMPTY_CAROUSEL: CarouselProps = {
  slides: [{ headline: "Your headline here", key: "headline", line: "One short line." }],
  brand: "Dream Sales Jobs",
  site: "dreamsalesjobs.com",
};

export const calculateCarouselMetadata: CalculateMetadataFunction<CarouselProps> = ({ props }) => ({
  durationInFrames: Math.max(1, props.slides.length),
});

const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}']/gu, "");

const SIDE = 96; // left and right margin
const MUTED = "rgba(239,230,218,0.78)";

const Headline: React.FC<{ text: string; keyWord: string; size: number }> = ({ text, keyWord, size }) => {
  const key = norm(keyWord);
  return (
    <div
      style={{
        fontFamily: DISPLAY,
        fontSize: size,
        lineHeight: 1.04,
        color: ORANGE.white,
        textTransform: "uppercase",
        letterSpacing: -1,
        wordBreak: "break-word",
      }}
    >
      {text.split(/\s+/).map((w, i) => (
        <span key={i} style={norm(w) === key ? { color: ORANGE.accent } : undefined}>
          {w}{" "}
        </span>
      ))}
    </div>
  );
};

const Pill: React.FC<{ children: React.ReactNode; solid?: boolean }> = ({ children, solid }) => (
  <div
    style={{
      display: "inline-flex",
      alignSelf: "flex-start",
      alignItems: "center",
      padding: "14px 30px",
      borderRadius: 999,
      fontFamily: SANS,
      fontWeight: 800,
      fontSize: 30,
      letterSpacing: 3,
      textTransform: "uppercase",
      color: ORANGE.white,
      backgroundColor: solid ? ORANGE.accentStrong : "transparent",
      border: solid ? "none" : `3px solid ${ORANGE.accent}`,
    }}
  >
    {children}
  </div>
);

export const OrangeCarousel: React.FC<CarouselProps> = ({ slides, brand, site }) => {
  const frame = useCurrentFrame();
  const total = slides.length;
  const i = Math.min(frame, total - 1);
  const s = slides[i];
  const cover = i === 0;
  const last = i === total - 1 && total > 1;

  return (
    <AbsoluteFill style={{ backgroundColor: ORANGE.navy, fontFamily: SANS, overflow: "hidden" }}>
      {/* soft orange glow, a different corner on each slide so a swipe feels like movement */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(900px 900px at ${i % 2 === 0 ? "92% 8%" : "6% 94%"}, rgba(232,102,58,0.30), rgba(232,102,58,0) 70%)`,
        }}
      />
      {!cover && !last ? (
        <div
          style={{
            position: "absolute",
            right: SIDE - 20,
            bottom: 40,
            fontFamily: DISPLAY,
            fontSize: 460,
            lineHeight: 1,
            color: "rgba(255,255,255,0.05)",
          }}
        >
          {i}
        </div>
      ) : null}

      {/* top row: brand on the left, counter on the right */}
      <div
        style={{
          position: "absolute",
          left: SIDE,
          right: SIDE,
          top: 70,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontWeight: 700,
          fontSize: 28,
          letterSpacing: 4,
          textTransform: "uppercase",
          color: ORANGE.muted,
        }}
      >
        <span>{brand}</span>
        <span style={{ letterSpacing: 2 }}>
          {i + 1}/{total}
        </span>
      </div>
      {/* progress: one bar per slide */}
      <div style={{ position: "absolute", left: SIDE, right: SIDE, top: 132, display: "flex", gap: 8 }}>
        {slides.map((_, n) => (
          <div
            key={n}
            style={{ flex: 1, height: 6, borderRadius: 3, backgroundColor: n <= i ? ORANGE.accent : "rgba(255,255,255,0.18)" }}
          />
        ))}
      </div>

      <div
        style={{
          position: "absolute",
          left: SIDE,
          right: SIDE,
          top: 210,
          bottom: 210,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 40,
        }}
      >
        {!cover && !last ? <Pill solid>Step {i}</Pill> : null}
        <Headline text={s.headline} keyWord={s.key} size={cover ? 138 : 112} />
        <div style={{ fontWeight: 600, fontSize: cover ? 46 : 42, lineHeight: 1.35, color: MUTED }}>{s.line}</div>
      </div>

      {/* bottom row */}
      <div
        style={{
          position: "absolute",
          left: SIDE,
          right: SIDE,
          bottom: 72,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontWeight: 600,
          fontSize: 28,
          color: ORANGE.muted,
        }}
      >
        <span>{site}</span>
        {cover ? <Pill>Swipe →</Pill> : null}
      </div>
    </AbsoluteFill>
  );
};
