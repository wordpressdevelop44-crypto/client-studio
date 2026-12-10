import { Composition } from "remotion";
import { EMPTY_BRIEF, ORANGE_FPS, OrangeShort, calculateOrangeMetadata } from "./orange/OrangeShort";

// Client Studio engine: only the client's "Editorial Orange" Short.
// Render: npx remotion render OrangeShort out/<slug>.mp4 --props=briefs/.resolved/<slug>.json
// (scripts/make_video.py does this for you)
export const RemotionRoot: React.FC = () => {
  return (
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
  );
};
