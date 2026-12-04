import { useReducedMotion } from "framer-motion";

interface StreamConfig {
  id: string;
  d: string;
  stroke: string;
  strokeWidth: number;
  opacity: number;
  duration: string;
  begin: string;
  particleRadius: number;
}

const DATA_STREAMS: StreamConfig[] = [
  {
    id: "stream-1",
    d: "M 0 64 C 150 58, 220 124, 360 132 C 500 140, 580 110, 740 132 C 890 152, 980 140, 1200 140",
    stroke: "#FF8A35",
    strokeWidth: 1.4,
    opacity: 0.72,
    duration: "6.4s",
    begin: "-1.2s",
    particleRadius: 3.1,
  },
  {
    id: "stream-2",
    d: "M 0 122 C 140 150, 230 96, 360 132 C 480 164, 580 212, 740 210 C 900 208, 1020 210, 1200 210",
    stroke: "#F46B25",
    strokeWidth: 1.6,
    opacity: 0.82,
    duration: "5.2s",
    begin: "-2.8s",
    particleRadius: 3.4,
  },
  {
    id: "stream-3",
    d: "M 0 184 C 130 160, 240 228, 380 210 C 510 194, 600 132, 740 132 C 910 132, 1030 140, 1200 140",
    stroke: "#FF8A35",
    strokeWidth: 1.15,
    opacity: 0.48,
    duration: "7.8s",
    begin: "-4.1s",
    particleRadius: 2.5,
  },
  {
    id: "stream-4",
    d: "M 0 242 C 160 270, 240 198, 380 210 C 520 222, 600 210, 740 210 C 900 210, 1040 210, 1200 210",
    stroke: "#F46B25",
    strokeWidth: 1.45,
    opacity: 0.76,
    duration: "5.8s",
    begin: "-0.7s",
    particleRadius: 3.0,
  },
  {
    id: "stream-5",
    d: "M 0 302 C 145 278, 250 326, 395 284 C 530 244, 610 280, 760 280 C 920 280, 1040 280, 1200 280",
    stroke: "#FF8A35",
    strokeWidth: 1.5,
    opacity: 0.78,
    duration: "6.9s",
    begin: "-3.6s",
    particleRadius: 3.2,
  },
  {
    id: "stream-6",
    d: "M 0 356 C 175 358, 260 296, 395 284 C 520 272, 615 212, 740 210 C 905 208, 1035 280, 1200 280",
    stroke: "#F46B25",
    strokeWidth: 1.15,
    opacity: 0.44,
    duration: "8.4s",
    begin: "-5.2s",
    particleRadius: 2.4,
  },
  {
    id: "stream-7",
    d: "M 0 92 C 170 96, 255 218, 380 210 C 520 200, 620 280, 760 280 C 910 280, 1050 210, 1200 210",
    stroke: "#FF8A35",
    strokeWidth: 1.1,
    opacity: 0.36,
    duration: "9.2s",
    begin: "-2.1s",
    particleRadius: 2.3,
  },
];

const INTERSECTION_NODES = [
  { x: 162, y: 122, r: 3.5, accent: false },
  { x: 215, y: 245, r: 3.5, accent: false },
  { x: 360, y: 132, r: 5.5, accent: true },
  { x: 380, y: 210, r: 5.5, accent: true },
  { x: 395, y: 284, r: 5.0, accent: false },
  { x: 560, y: 175, r: 4.0, accent: false },
  { x: 585, y: 244, r: 4.0, accent: false },
  { x: 740, y: 132, r: 5.5, accent: true },
  { x: 740, y: 210, r: 6.0, accent: true },
  { x: 760, y: 280, r: 5.5, accent: true },
  { x: 960, y: 140, r: 4.0, accent: false },
  { x: 985, y: 210, r: 4.5, accent: true },
  { x: 970, y: 280, r: 4.0, accent: false },
];

/**
 * Signature organic data-flow visualization:
 * Scattered raw streams on the left converge through connected nodes into structured parallel flows.
 */
export function DataFlowVisual() {
  const prefersReducedMotion = useReducedMotion();

  return (
    <div className="relative mx-auto mt-14 max-w-6xl overflow-hidden rounded-xl border border-border bg-card/85">
      {/* Subtle warm cream & orange ambient backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-24 top-1/2 h-72 w-72 -translate-y-1/2 rounded-full bg-[#FFF0DF] blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute right-8 top-6 h-56 w-80 rounded-full bg-[#FF8A35]/10 blur-3xl"
      />

      {/* Minimal architectural header strip */}
      <div className="relative flex flex-wrap items-center justify-between gap-2 border-b border-border/80 bg-surface/70 px-5 py-3 text-[11px] font-mono text-muted-foreground">
        <span>01 · RAW DATA STREAMS</span>
        <span className="text-primary-deep">02 · LAKEHOUSE CONVERGENCE</span>
        <span>03 · STRUCTURED ANALYTICS FLOWS</span>
      </div>

      <div className="relative px-2 py-4 sm:px-4 sm:py-6">
        <svg
          viewBox="0 0 1200 410"
          role="img"
          aria-label="Animated data flow showing scattered raw data streams converging through connected nodes into structured lakehouse flows"
          className="h-auto w-full select-none"
        >
          <defs>
            <radialGradient id="creamHalo" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#FFF0DF" stopOpacity="0.95" />
              <stop offset="70%" stopColor="#FF8A35" stopOpacity="0.12" />
              <stop offset="100%" stopColor="#FFFDF8" stopOpacity="0" />
            </radialGradient>

            <radialGradient id="particleGlow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#F46B25" stopOpacity="1" />
              <stop offset="55%" stopColor="#FF8A35" stopOpacity="0.7" />
              <stop offset="100%" stopColor="#FF8A35" stopOpacity="0" />
            </radialGradient>

            <linearGradient id="structuredZoneFade" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#FFF0DF" stopOpacity="0" />
              <stop offset="55%" stopColor="#FFF0DF" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#FFF0DF" stopOpacity="0.7" />
            </linearGradient>
          </defs>

          {/* Subtle cream zone indicating transition from raw to structured flow */}
          <rect
            x="720"
            y="64"
            width="480"
            height="282"
            rx="16"
            fill="url(#structuredZoneFade)"
          />
          <circle cx="375" cy="210" r="145" fill="url(#creamHalo)" />
          <circle cx="745" cy="210" r="130" fill="url(#creamHalo)" />

          {/* Subtle vertical phase guide hairlines */}
          <line
            x1="370"
            y1="38"
            x2="370"
            y2="372"
            stroke="#E9E3DA"
            strokeDasharray="3 5"
            strokeWidth="1"
          />
          <line
            x1="745"
            y1="38"
            x2="745"
            y2="372"
            stroke="#E9E3DA"
            strokeDasharray="3 5"
            strokeWidth="1"
          />

          {/* Base curved flow lines */}
          {DATA_STREAMS.map((stream) => (
            <g key={stream.id}>
              <path
                id={stream.id}
                d={stream.d}
                fill="none"
                stroke={stream.stroke}
                strokeWidth={stream.strokeWidth}
                strokeOpacity={stream.opacity}
                strokeLinecap="round"
              />
              {!prefersReducedMotion && (
                <path
                  d={stream.d}
                  fill="none"
                  stroke="#F46B25"
                  strokeWidth={stream.strokeWidth + 0.3}
                  strokeOpacity="0.28"
                  strokeDasharray="10 38"
                  strokeLinecap="round"
                  className="animate-flow-dash"
                />
              )}
            </g>
          ))}

          {/* Connected intersection nodes */}
          {INTERSECTION_NODES.map((node, index) => (
            <g key={`${node.x}-${node.y}-${index}`}>
              {node.accent && (
                <circle
                  cx={node.x}
                  cy={node.y}
                  r={node.r + 5}
                  fill="#FFF0DF"
                  fillOpacity="0.85"
                  stroke="#FF8A35"
                  strokeOpacity="0.32"
                  strokeWidth="1"
                />
              )}
              <circle
                cx={node.x}
                cy={node.y}
                r={node.r}
                fill={node.accent ? "#F46B25" : "#FFFDF8"}
                stroke="#F46B25"
                strokeWidth="1.6"
              />
            </g>
          ))}

          {/* Flowing orange particles traveling at varied speeds */}
          {!prefersReducedMotion &&
            DATA_STREAMS.map((stream, index) => (
              <g key={`particles-${stream.id}`}>
                <circle r={stream.particleRadius * 2.5} fill="url(#particleGlow)">
                  <animateMotion
                    dur={stream.duration}
                    begin={stream.begin}
                    repeatCount="indefinite"
                  >
                    <mpath href={`#${stream.id}`} />
                  </animateMotion>
                </circle>
                <circle r={stream.particleRadius} fill="#F46B25">
                  <animateMotion
                    dur={stream.duration}
                    begin={stream.begin}
                    repeatCount="indefinite"
                  >
                    <mpath href={`#${stream.id}`} />
                  </animateMotion>
                </circle>
                {index % 2 === 0 && (
                  <circle r={stream.particleRadius * 0.78} fill="#FF8A35">
                    <animateMotion
                      dur={stream.duration}
                      begin={`-${(parseFloat(stream.duration) / 2).toFixed(1)}s`}
                      repeatCount="indefinite"
                    >
                      <mpath href={`#${stream.id}`} />
                    </animateMotion>
                  </circle>
                )}
              </g>
            ))}

          {/* Quiet architectural annotations */}
          <text
            x="28"
            y="394"
            fill="#746C62"
            fontSize="11"
            fontFamily="JetBrains Mono, monospace"
          >
            scattered raw events
          </text>
          <text
            x="384"
            y="394"
            fill="#746C62"
            fontSize="11"
            fontFamily="JetBrains Mono, monospace"
          >
            schema &amp; quality nodes
          </text>
          <text
            x="760"
            y="394"
            fill="#9A4316"
            fontSize="11"
            fontFamily="JetBrains Mono, monospace"
          >
            curated medallion streams
          </text>
        </svg>
      </div>
    </div>
  );
}
