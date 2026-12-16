import { useEffect, useRef, useState } from "react";

// Vaqt bo'yicha grafik (chiziq yoki ustun): g'ildirak — kattalashtirish, sudrash — surish.
const H = 240;
const PAD = { l: 46, r: 12, t: 12, b: 26 };

function niceMax(value) {
  if (value <= 4) return 4;
  const step = 10 ** Math.floor(Math.log10(value));
  return [1, 2, 4, 5, 8, 10].map((m) => m * step).find((m) => m >= value);
}

export default function TimeChart({ data, series, type, label, onZoom, onPan }) {
  const box = useRef(null);
  const [width, setWidth] = useState(640);
  const [hover, setHover] = useState(null);
  const drag = useRef(null);
  const handlers = useRef({});
  useEffect(() => {
    handlers.current = { onZoom, onPan };
  });

  useEffect(() => {
    const el = box.current;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(el);
    const wheel = (e) => {
      e.preventDefault();
      handlers.current.onZoom(e.deltaY > 0 ? 1 : -1);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => {
      observer.disconnect();
      el.removeEventListener("wheel", wheel);
    };
  }, []);

  const plot = width - PAD.l - PAD.r;
  const max = niceMax(Math.max(0, ...data.flatMap((d) => series.map((s) => d[s.key]))));
  const slot = plot / Math.max(1, data.length);
  const x = (i) => PAD.l + slot * (i + 0.5);
  const y = (v) => PAD.t + (H - PAD.t - PAD.b) * (1 - v / max);
  const every = Math.max(1, Math.ceil(data.length / Math.floor(plot / 70)));
  const bar = Math.min(18, Math.max(1, (slot - 4) / series.length - 2));
  const at = (e) => {
    const px = e.clientX - box.current.getBoundingClientRect().left;
    return Math.min(data.length - 1, Math.max(0, Math.floor((px - PAD.l) / slot)));
  };

  return (
    <div
      ref={box}
      style={{ position: "relative", touchAction: "pan-y", cursor: "grab" }}
      onPointerDown={(e) => {
        drag.current = e.clientX;
        e.currentTarget.setPointerCapture(e.pointerId);
      }}
      onPointerUp={() => (drag.current = null)}
      onPointerMove={(e) => {
        if (drag.current !== null) {
          const steps = Math.trunc((drag.current - e.clientX) / Math.max(8, slot));
          if (steps) {
            onPan(steps);
            drag.current = e.clientX;
          }
        }
        setHover(at(e));
      }}
      onPointerLeave={() => setHover(null)}
    >
      <svg width={width} height={H} role="img" aria-label={series.map((s) => s.name).join(", ")}>
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <g key={f}>
            <line x1={PAD.l} x2={width - PAD.r} y1={y(max * f)} y2={y(max * f)} stroke="var(--border)" />
            <text x={PAD.l - 8} y={y(max * f) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">
              {Math.round(max * f).toLocaleString("uz-UZ")}
            </text>
          </g>
        ))}
        {data.map((d, i) =>
          i % every === 0 ? (
            <text key={d.period} x={x(i)} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--muted)">
              {label(d.period)}
            </text>
          ) : null,
        )}
        {hover !== null && data[hover] && (
          <line x1={x(hover)} x2={x(hover)} y1={PAD.t} y2={H - PAD.b} stroke="var(--muted)" strokeDasharray="3 3" />
        )}
        {type === "line"
          ? series.map((s) => (
              <g key={s.key}>
                <polyline
                  fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round"
                  points={data.map((d, i) => `${x(i)},${y(d[s.key])}`).join(" ")}
                />
                {data.map((d, i) =>
                  data.length <= 31 || i === hover || i === data.length - 1 ? (
                    <circle key={d.period} cx={x(i)} cy={y(d[s.key])} r={i === hover ? 5 : 3} fill={s.color} stroke="var(--card)" strokeWidth="1.5" />
                  ) : null,
                )}
              </g>
            ))
          : data.map((d, i) =>
              series.map((s, n) => (
                <rect
                  key={`${d.period}-${s.key}`}
                  x={x(i) - (series.length * (bar + 2)) / 2 + n * (bar + 2)}
                  y={y(d[s.key])} width={bar} height={Math.max(0, H - PAD.b - y(d[s.key]))}
                  rx={Math.min(3, bar / 2)} fill={s.color} opacity={hover === null || hover === i ? 1 : 0.55}
                />
              )),
            )}
      </svg>
      {hover !== null && data[hover] && (
        <div
          style={{
            position: "absolute", top: 8, pointerEvents: "none", fontSize: 12, padding: "6px 10px", borderRadius: 10,
            background: "var(--card)", border: "1px solid var(--border)", color: "var(--text)", whiteSpace: "nowrap",
            left: x(hover) > width / 2 ? undefined : x(hover) + 10,
            right: x(hover) > width / 2 ? width - x(hover) + 10 : undefined,
          }}
        >
          <div style={{ fontWeight: 700 }}>{label(data[hover].period, true)}</div>
          {series.map((s) => (
            <div key={s.key} style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <span style={{ width: 8, height: 8, borderRadius: 2, background: s.color }} />
              {s.name}: <b>{data[hover][s.key].toLocaleString("uz-UZ")}</b>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
