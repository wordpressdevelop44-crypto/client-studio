import { Composition } from "remotion";
import { EMPTY_BRIEF, ORANGE_FPS, OrangeShort, calculateOrangeMetadata } from "./orange/OrangeShort";
import {
  CAROUSEL_H,
  CAROUSEL_W,
  EMPTY_CAROUSEL,
  OrangeCarousel,
  calculateCarouselMetadata,
} from "./orange/OrangeCarousel";

// Client Studio engine: only the client's "Editorial Orange" Short.
// Render: npx remotion render OrangeShort out/<slug>.mp4 --props=briefs/.resolved/<slug>.json
// (scripts/make_video.py does this for you)
export const RemotionRoot: React.FC = () => {
  return (
    <>
    <Composition
      id="OrangeCarousel"
      component={OrangeCarousel}
      defaultProps={EMPTY_CAROUSEL}
      calculateMetadata={calculateCarouselMetadata}
      durationInFrames={7}
      fps={ORANGE_FPS}
      width={CAROUSEL_W}
      height={CAROUSEL_H}
    />
    <Composition
      id="OrangeShort"
      component={OrangeShort}
      defaultProps={EMPTY_BRIEF}
      calculateMetadata={calculateOrangeMetadata}
      durationInFrames={30}
      fps={ORANGE_FPS}
      width={1080}
      height={1920}
    />
    </>
  );
};
