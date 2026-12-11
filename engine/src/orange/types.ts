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
  | { photo: string; zoom?: [number, number]; panX?: [number, number] }
  | { color: "navy" | "cream" }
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

export type BriefScene = TitleScene | StepsScene | ChipsScene | ChecklistScene;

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
