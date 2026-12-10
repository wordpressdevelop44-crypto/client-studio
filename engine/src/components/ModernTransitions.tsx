import React from "react";
import type { TransitionPresentationComponentProps } from "@remotion/transitions";
import { Easing, interpolate } from "remotion";

/**
 * Modern cinematic zoom-blur dissolve:
 * Exiting scene subtly zooms in & softens; entering scene sharpens into focus.
 */
export const ZoomBlurPresentation: React.FC<
  TransitionPresentationComponentProps<Record<string, never>>
> = ({ children, presentationDirection, presentationProgress }) => {
  const eased = Easing.bezier(0.22, 1, 0.36, 1)(presentationProgress);

  if (presentationDirection === "exiting") {
    const scale = interpolate(eased, [0, 1], [1, 1.08]);
    const blur = interpolate(eased, [0, 1], [0, 14]);
    const opacity = interpolate(eased, [0, 0.85, 1], [1, 0.4, 0]);

    return (
      <div
        style={{
          position: "absolute",
          inset: 0,
          overflow: "hidden",
          opacity,
          scale: `${scale}`,
          filter: `blur(${blur}px)`,
        }}
      >
        {children}
      </div>
    );
  }

  const scale = interpolate(eased, [0, 1], [1.06, 1]);
  const blur = interpolate(eased, [0, 1], [14, 0]);
  const opacity = interpolate(eased, [0, 0.15, 1], [0, 0.45, 1]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        overflow: "hidden",
        opacity,
        scale: `${scale}`,
        filter: `blur(${blur}px)`,
      }}
    >
      {children}
    </div>
  );
};

/**
 * Modern vertical depth-push sheet:
 * Exiting scene recedes in depth & dims; entering scene glides up as a rounded sheet.
 */
export const DepthPushUpPresentation: React.FC<
  TransitionPresentationComponentProps<Record<string, never>>
> = ({ children, presentationDirection, presentationProgress }) => {
  const eased = Easing.bezier(0.16, 1, 0.3, 1)(presentationProgress);

  if (presentationDirection === "exiting") {
    const scale = interpolate(eased, [0, 1], [1, 0.91]);
    const brightness = interpolate(eased, [0, 1], [1, 0.55]);
    const blur = interpolate(eased, [0, 1], [0, 6]);

    return (
      <div
        style={{
          position: "absolute",
          inset: 0,
          overflow: "hidden",
          scale: `${scale}`,
          filter: `brightness(${brightness}) blur(${blur}px)`,
        }}
      >
        {children}
      </div>
    );
  }

  const translateY = interpolate(eased, [0, 1], [100, 0]);
  const radius = interpolate(eased, [0, 0.7, 1], [56, 36, 0]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        overflow: "hidden",
        translate: `0px ${translateY}%`,
        borderTopLeftRadius: radius,
        borderTopRightRadius: radius,
        boxShadow: "0 -24px 60px rgba(0, 0, 0, 0.45)",
      }}
    >
      {children}
    </div>
  );
};

/**
 * Modern editorial curtain unveil:
 * Exiting scene gently scales back; entering scene unveils smoothly from the right with inner parallax.
 */
export const CurtainUnveilPresentation: React.FC<
  TransitionPresentationComponentProps<Record<string, never>>
> = ({ children, presentationDirection, presentationProgress }) => {
  const eased = Easing.bezier(0.22, 1, 0.36, 1)(presentationProgress);

  if (presentationDirection === "exiting") {
    const scale = interpolate(eased, [0, 1], [1, 0.94]);
    const brightness = interpolate(eased, [0, 1], [1, 0.62]);

    return (
      <div
        style={{
          position: "absolute",
          inset: 0,
          overflow: "hidden",
          scale: `${scale}`,
          filter: `brightness(${brightness})`,
        }}
      >
        {children}
      </div>
    );
  }

  const leftInset = interpolate(eased, [0, 1], [100, 0]);
  const innerScale = interpolate(eased, [0, 1], [1.06, 1]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        clipPath: `inset(0% 0% 0% ${leftInset}%)`,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          scale: `${innerScale}`,
        }}
      >
        {children}
      </div>
    </div>
  );
};
