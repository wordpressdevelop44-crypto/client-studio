import type { Caption } from "@remotion/captions";

/**
 * When an element appears:
 * - a word from the scene's voiceover, e.g. "covered" (first match), optionally
 *   with a frame offset: "week+10" or "deal-4"
 * - a frame number inside the scene, e.g. 6
 * - omitted: staggered automatically near the start of the scene
 */
export type Cue = string | number;

export type Bg =
  // light: how bright the photo is behind the headline (0-255), measured by make_video.py
  | { photo: string; zoom?: [number, number]; panX?: [number, number]; light?: number; photoB?: string; lightB?: number }
  // photoB (versus scenes): the picture of the right half; a half without a picture is plain
  | { color: "navy" | "cream"; photoB?: string; lightB?: number }
  // phone-width capture of one section of a dreamsalesjobs.com page; it scrolls slowly behind the scene
  | { page: string; url: string; section?: string; pageWidth?: number; pageHeight?: number };

export type HeadlineLine = { text: string; accent?: boolean; size?: number; cue?: Cue };
export type TextItem = { text: string; cue?: Cue };

type BaseScene = {
  pill: string;
  voiceover: string;
  bg: Bg;
  /** Words to mark with the orange box in the captions (max 1 per caption line). Default: numbers and headline words. */
  highlight?: string[];
};

export type TitleScene = BaseScene & {
  type: "title";
  kicker?: TextItem;
  headline: HeadlineLine[];
  sub?: TextItem;
  note?: TextItem;
  /** low = the text sits just above the captions, so the photo's subject stays free. Default: high. */
  place?: "high" | "low";
};

export type StepsScene = BaseScene & {
  type: "steps";
  headline: HeadlineLine[];
  sub?: TextItem;
  steps: { n: string; text: string; hot?: boolean; cue?: Cue }[];
};

export type ChipsScene = BaseScene & {
  type: "chips";
  headline: HeadlineLine[];
  sub?: TextItem;
  chips: { label: string; hot?: boolean; cue?: Cue }[];
};

export type ChecklistScene = BaseScene & {
  type: "checklist";
  headline: HeadlineLine[];
  items: TextItem[];
};

/** One listed number, very large, low on a full photo. The headline says what it is. */
export type NumberScene = BaseScene & {
  type: "number";
  headline: HeadlineLine[];
  value: string; // "35,000"
  unit?: string; // "VND"
  valueCue?: Cue;
  sub?: TextItem;
};

/** One stop of a journey: a line of numbered dots (n of `of`) that moves on from scene to scene. */
export type StepScene = BaseScene & {
  type: "step";
  n: number;
  of: number;
  headline: HeadlineLine[];
  sub?: TextItem;
};

/** The question stays pinned at the top while one more part of the answer appears. */
export type AnswerScene = BaseScene & {
  type: "answer";
  question: string;
  headline: HeadlineLine[];
  sub?: TextItem;
  parts?: TextItem[];
};

/** A common wrong idea that gets crossed out, then the fact (the headline). */
export type MythScene = BaseScene & {
  type: "myth";
  claim: string;
  verdict?: string; // default "Not quite"
  verdictCue?: Cue;
  headline: HeadlineLine[];
  sub?: TextItem;
};

export type Side = { label: string; points?: TextItem[] };

/** Split screen: left = a (bg.photo), right = b (bg.photoB). focus widens one side and shows only its points. */
export type VersusScene = BaseScene & {
  type: "versus";
  a: Side;
  b: Side;
  focus?: "a" | "b";
  headline: HeadlineLine[];
};

export type BriefScene =
  | TitleScene
  | StepsScene
  | ChipsScene
  | ChecklistScene
  | NumberScene
  | StepScene
  | AnswerScene
  | MythScene
  | VersusScene;

/** Added by scripts/make_video.py after generating the voiceover. */
export type VoiceData = {
  audioFile: string;
  durationInFrames: number;
  captions: Caption[];
};

export type ResolvedScene = BriefScene & VoiceData;

export type ResolvedBrief = {
  slug: string;
  sourceLine: string;
  scenes: ResolvedScene[];
  /** Soft whoosh played at every scene change (file in the public folder); omitted = no sound effect. */
  whoosh?: string;
  music?: string; // looped background music under the voice (public/ path)
  musicVolume?: number;
  musicSeconds?: number; // length of one repeat of the music file
};
