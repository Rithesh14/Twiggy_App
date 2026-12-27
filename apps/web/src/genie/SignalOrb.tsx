export type OrbState = "idle" | "listening" | "thinking" | "speaking";

export function SignalOrb({
  state,
  size = "lg",
  speechActive = false,
}: {
  state: OrbState;
  size?: "sm" | "lg";
  speechActive?: boolean;
}) {
  return (
    <span
      className="signal-orb"
      data-state={state}
      data-size={size}
      data-speech={speechActive ? "active" : "waiting"}
      aria-hidden="true"
    >
      <span className="orb-aura" />
      <span className="orb-ring orb-ring-a" />
      <span className="orb-ring orb-ring-b" />
      <span className="orb-core">
        <span className="orb-sheen" />
        <span className="orb-wave">
          <span className="orb-bar orb-bar-1" />
          <span className="orb-bar orb-bar-2" />
          <span className="orb-bar orb-bar-3" />
          <span className="orb-bar orb-bar-4" />
          <span className="orb-bar orb-bar-5" />
        </span>
      </span>
    </span>
  );
}
