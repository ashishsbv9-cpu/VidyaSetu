import { useState } from "react";
import type { Language, LocalizedText, VisualSpec } from "../types";

interface InteractiveVisualProps {
  spec: VisualSpec;
  language: Language;
}

const UI_TEXT: Record<
  Language,
  {
    visualAid: string;
    play: string;
    reset: string;
    splitParts: string;
    slices: string;
    whole: string;
    part: string;
    larger: string;
    smaller: string;
    equal: string;
    step: string;
    result: string;
  }
> = {
  en: {
    visualAid: "INTERACTIVE VISUAL AID",
    play: "Play",
    reset: "Reset",
    splitParts: "Split into Equal Parts",
    slices: "Right Slices",
    whole: "Wholes",
    part: "Slices",
    larger: "Left piece is larger",
    smaller: "Left piece is smaller",
    equal: "Both pieces are equal",
    step: "Step",
    result: "Combined",
  },
  hi: {
    visualAid: "इंटरैक्टिव दृश्य सहायता",
    play: "चलाएँ",
    reset: "रीसेट",
    splitParts: "बराबर हिस्सों में बाँटें",
    slices: "दाएँ टुकड़े",
    whole: "पूरे",
    part: "हिस्से",
    larger: "बायाँ टुकड़ा बड़ा है",
    smaller: "बायाँ टुकड़ा छोटा है",
    equal: "दोनों बराबर हैं",
    step: "चरण",
    result: "कुल योग",
  },
  kn: {
    visualAid: "ಸಂವಾದಾತ್ಮಕ ದೃಶ್ಯ ಸಹಾಯ",
    play: "ಪ್ಲೇ ಮಾಡಿ",
    reset: "ರೀಸೆಟ್",
    splitParts: "ಸಮಾನ ಭಾಗಗಳಾಗಿ ವಿಭಜಿಸಿ",
    slices: "ಬಲ ಭಾಗಗಳು",
    whole: "ಪೂರ್ಣ",
    part: "ಭಾಗಗಳು",
    larger: "ಎಡ ತುಂಡು ದೊಡ್ಡದಾಗಿದೆ",
    smaller: "ಎಡ ತುಂಡು ಚಿಕ್ಕದಾಗಿದೆ",
    equal: "ಎರಡೂ ಸಮಾನವಾಗಿವೆ",
    step: "ಹಂತ",
    result: "ಒಟ್ಟು",
  },
};

function pickText(lt: LocalizedText | null | undefined, lang: Language): string {
  if (!lt) return "";
  return lt[lang] || lt.en || lt.hi || lt.kn || "";
}

function slicePath(
  cx: number,
  cy: number,
  r: number,
  startAngleDeg: number,
  endAngleDeg: number
): string {
  const startRad = ((startAngleDeg - 90) * Math.PI) / 180;
  const endRad = ((endAngleDeg - 90) * Math.PI) / 180;
  const x1 = cx + r * Math.cos(startRad);
  const y1 = cy + r * Math.sin(startRad);
  const x2 = cx + r * Math.cos(endRad);
  const y2 = cy + r * Math.sin(endRad);
  const largeArc = endAngleDeg - startAngleDeg > 180 ? 1 : 0;
  return `M ${cx} ${cy} L ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)} Z`;
}

function PieCircle({
  cx,
  cy,
  r,
  numerator,
  denominator,
  fillColor,
}: {
  cx: number;
  cy: number;
  r: number;
  numerator: number;
  denominator: number;
  fillColor: string;
}) {
  const safeDen = Math.max(1, denominator);
  const safeNum = Math.max(0, Math.min(safeDen, numerator));

  if (safeDen === 1) {
    return (
      <circle
        cx={cx}
        cy={cy}
        r={r}
        fill={safeNum >= 1 ? fillColor : "#f1f5f9"}
        stroke="#334155"
        strokeWidth={1.6}
      />
    );
  }

  return (
    <g>
      {Array.from({ length: safeDen }).map((_, idx) => {
        const a1 = (idx * 360) / safeDen;
        const a2 = ((idx + 1) * 360) / safeDen;
        const active = idx < safeNum;
        return (
          <path
            key={idx}
            d={slicePath(cx, cy, r, a1, a2)}
            fill={active ? fillColor : "#f8fafc"}
            stroke="#334155"
            strokeWidth={1.4}
            style={{ transition: "fill 0.25s ease" }}
          />
        );
      })}
    </g>
  );
}

function FractionCompareVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const ln = Math.max(1, spec.left_numerator ?? 1);
  const ld = Math.max(1, spec.left_denominator ?? 4);
  const rn = Math.max(1, spec.right_numerator ?? 1);
  const initialRd = Math.max(1, spec.right_denominator ?? 8);
  const [rightDen, setRightDen] = useState(initialRd);

  const ui = UI_TEXT[lang];
  const leftVal = ln / ld;
  const rightVal = rn / rightDen;
  const cmp =
    Math.abs(leftVal - rightVal) < 1e-6
      ? "="
      : leftVal > rightVal
      ? ">"
      : "<";
  const cmpText =
    cmp === "=" ? ui.equal : cmp === ">" ? ui.larger : ui.smaller;

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox="0 0 360 138"
        width="100%"
        style={{ maxWidth: "420px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        <PieCircle cx={90} cy={60} r={44} numerator={ln} denominator={ld} fillColor="#4f46e5" />
        <text x={90} y={124} textAnchor="middle" fontSize="13" fontWeight="700" fill="#1e293b">
          {ln}/{ld}
        </text>

        <circle cx={180} cy={60} r={18} fill="#eef2ff" stroke="#c7d2fe" />
        <text x={180} y={66} textAnchor="middle" fontSize="18" fontWeight="700" fill="#4f46e5">
          {cmp}
        </text>

        <PieCircle
          cx={270}
          cy={60}
          r={44}
          numerator={Math.min(rn, rightDen)}
          denominator={rightDen}
          fillColor="#059669"
        />
        <text x={270} y={124} textAnchor="middle" fontSize="13" fontWeight="700" fill="#1e293b">
          {Math.min(rn, rightDen)}/{rightDen}
        </text>
      </svg>

      <div className="row-between" style={{ gap: "8px", fontSize: "0.78rem" }}>
        <label className="row" style={{ gap: "8px" }}>
          <span>
            {ui.slices}: <strong>{rightDen}</strong>
          </span>
          <input
            type="range"
            min={2}
            max={12}
            value={rightDen}
            onChange={(e) => setRightDen(Number(e.target.value))}
          />
        </label>
        <span className="pill" style={{ background: "#fff" }}>
          {cmpText}
        </span>
        {rightDen !== initialRd && (
          <button
            type="button"
            onClick={() => setRightDen(initialRd)}
            className="btn btn-sm"
          >
            {ui.reset}
          </button>
        )}
      </div>
    </div>
  );
}

function FractionAddVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const [split, setSplit] = useState(false);
  const an = Math.max(1, spec.add_a_num ?? 1);
  const ad = Math.max(1, spec.add_a_den ?? 2);
  const bn = Math.max(1, spec.add_b_num ?? 1);
  const bd = Math.max(1, spec.add_b_den ?? 3);
  const commonDen = Math.max(1, spec.common_denominator ?? ad * bd);
  const aScaled = Math.round((an * commonDen) / ad);
  const bScaled = Math.round((bn * commonDen) / bd);
  const resNum = spec.result_num ?? aScaled + bScaled;
  const ui = UI_TEXT[lang];

  const barW = 240;
  const aCells = split ? commonDen : ad;
  const aFilled = split ? aScaled : an;
  const bCells = split ? commonDen : bd;
  const bFilled = split ? bScaled : bn;

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox="0 0 360 142"
        width="100%"
        style={{ maxWidth: "430px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        {/* First fraction bar */}
        <text x={10} y={24} fontSize="12" fontWeight="700" fill="#1e293b">
          {split ? `${aScaled}/${commonDen}` : `${an}/${ad}`}
        </text>
        {Array.from({ length: aCells }).map((_, i) => {
          const w = barW / aCells;
          return (
            <rect
              key={`a-${i}`}
              x={72 + i * w}
              y={8}
              width={w}
              height={24}
              fill={i < aFilled ? "#4f46e5" : "#f8fafc"}
              stroke="#334155"
              strokeWidth={1.2}
              style={{ transition: "all 0.35s ease" }}
            />
          );
        })}

        {/* Second fraction bar */}
        <text x={10} y={62} fontSize="12" fontWeight="700" fill="#1e293b">
          {split ? `${bScaled}/${commonDen}` : `${bn}/${bd}`}
        </text>
        {Array.from({ length: bCells }).map((_, i) => {
          const w = barW / bCells;
          return (
            <rect
              key={`b-${i}`}
              x={72 + i * w}
              y={46}
              width={w}
              height={24}
              fill={i < bFilled ? "#059669" : "#f8fafc"}
              stroke="#334155"
              strokeWidth={1.2}
              style={{ transition: "all 0.35s ease" }}
            />
          );
        })}

        {/* Combined bar */}
        <text x={10} y={114} fontSize="11" fontWeight="700" fill="#4f46e5">
          {split ? `${resNum}/${commonDen}` : ui.result}
        </text>
        {Array.from({ length: commonDen }).map((_, i) => {
          const w = barW / commonDen;
          let fill = "#f8fafc";
          if (split) {
            if (i < aScaled) fill = "#4f46e5";
            else if (i < aScaled + bScaled) fill = "#059669";
          }
          return (
            <rect
              key={`r-${i}`}
              x={72 + i * w}
              y={96}
              width={w}
              height={26}
              fill={fill}
              stroke="#334155"
              strokeWidth={1.2}
              style={{ transition: "fill 0.4s ease" }}
            />
          );
        })}
      </svg>

      <div className="row" style={{ gap: "8px" }}>
        <button
          type="button"
          onClick={() => setSplit((prev) => !prev)}
          className="btn btn-primary btn-sm"
        >
          {split ? ui.reset : ui.splitParts}
        </button>
        <span className="muted" style={{ fontSize: "0.78rem" }}>
          {an}/{ad} + {bn}/{bd} = {aScaled}/{commonDen} + {bScaled}/{commonDen} ={" "}
          <strong>
            {resNum}/{commonDen}
          </strong>
        </span>
      </div>
    </div>
  );
}

function MixedNumberVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const initialWhole = Math.max(0, Math.min(5, spec.whole_units ?? 2));
  const partDen = Math.max(1, Math.min(12, spec.part_denominator ?? 2));
  const initialPartNum = Math.max(0, Math.min(partDen, spec.part_numerator ?? 1));

  const [wholes, setWholes] = useState(initialWhole);
  const [partNum, setPartNum] = useState(initialPartNum);
  const ui = UI_TEXT[lang];
  const unitLabel = pickText(spec.unit_name, lang);
  const totalCircles = wholes + 1;

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox={`0 0 ${Math.max(220, totalCircles * 74 + 24)} 96`}
        width="100%"
        style={{ maxWidth: "430px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        {Array.from({ length: wholes }).map((_, idx) => (
          <g key={`w-${idx}`}>
            <circle
              cx={42 + idx * 72}
              cy={42}
              r={28}
              fill="#d97706"
              stroke="#78350f"
              strokeWidth={1.6}
            />
            <text
              x={42 + idx * 72}
              y={84}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill="#334155"
            >
              1 {unitLabel}
            </text>
          </g>
        ))}

        <PieCircle
          cx={42 + wholes * 72}
          cy={42}
          r={28}
          numerator={partNum}
          denominator={partDen}
          fillColor="#4f46e5"
        />
        <text
          x={42 + wholes * 72}
          y={84}
          textAnchor="middle"
          fontSize="11"
          fontWeight="700"
          fill="#4f46e5"
        >
          {partNum}/{partDen}
        </text>
      </svg>

      <div className="row-between" style={{ gap: "8px", fontSize: "0.78rem" }}>
        <div className="row" style={{ gap: "6px" }}>
          <span>{ui.whole}:</span>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setWholes((w) => Math.max(0, w - 1))}
          >
            -
          </button>
          <strong>{wholes}</strong>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setWholes((w) => Math.min(4, w + 1))}
          >
            +
          </button>
        </div>
        <div className="row" style={{ gap: "6px" }}>
          <span>{ui.part}:</span>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setPartNum((p) => Math.max(0, p - 1))}
          >
            -
          </button>
          <strong>
            {partNum}/{partDen}
          </strong>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setPartNum((p) => Math.min(partDen, p + 1))}
          >
            +
          </button>
        </div>
        {(wholes !== initialWhole || partNum !== initialPartNum) && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setWholes(initialWhole);
              setPartNum(initialPartNum);
            }}
          >
            {ui.reset}
          </button>
        )}
      </div>
    </div>
  );
}

function BarBreakdownVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const bars = spec.bars ?? [];
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const maxVal = Math.max(100, ...bars.map((b) => Math.abs(b.value)));
  const rowH = 34;
  const svgH = Math.max(60, bars.length * rowH + 12);

  return (
    <div className="stack" style={{ gap: "8px" }}>
      <svg
        viewBox={`0 0 400 ${svgH}`}
        width="100%"
        style={{ maxWidth: "460px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        {bars.map((bar, idx) => {
          const y = 8 + idx * rowH;
          const pct = Math.max(4, (Math.abs(bar.value) / maxVal) * 210);
          const color = bar.color || "#4f46e5";
          const isActive = activeIdx === idx;
          const label = pickText(bar.label, lang);

          return (
            <g
              key={idx}
              style={{ cursor: "pointer" }}
              onClick={() => setActiveIdx(isActive ? null : idx)}
            >
              <text
                x={4}
                y={y + 17}
                fontSize="11"
                fontWeight={isActive ? "700" : "600"}
                fill="#1e293b"
              >
                {label.length > 18 ? `${label.slice(0, 17)}…` : label}
              </text>
              <rect
                x={132}
                y={y + 4}
                width={210}
                height={18}
                rx={9}
                fill="#f1f5f9"
              />
              <rect
                x={132}
                y={y + 4}
                width={pct}
                height={18}
                rx={9}
                fill={color}
                opacity={activeIdx === null || isActive ? 1 : 0.45}
                style={{ transition: "width 0.45s ease, opacity 0.25s ease" }}
              />
              <text
                x={350}
                y={y + 17}
                fontSize="11"
                fontWeight="700"
                fill="#0f172a"
              >
                {bar.value}
                {bar.unit}
              </text>
            </g>
          );
        })}
      </svg>

      {activeIdx !== null && bars[activeIdx] && (
        <div className="pill" style={{ background: "#fff", alignSelf: "flex-start" }}>
          {pickText(bars[activeIdx].label, lang)}: {bars[activeIdx].value}
          {bars[activeIdx].unit}
        </div>
      )}
    </div>
  );
}

function ProcessTransferVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const [playing, setPlaying] = useState(true);
  const [activeStep, setActiveStep] = useState(0);
  const ui = UI_TEXT[lang];
  const fromText = pickText(spec.from_node, lang) || "Input";
  const toText = pickText(spec.to_node, lang) || "Outcome";
  const transferText = pickText(spec.transfer_label, lang) || "→";
  const steps = spec.steps ?? [];

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox="0 0 400 104"
        width="100%"
        style={{ maxWidth: "460px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        <defs>
          <marker
            id="vs-arrow"
            markerWidth="8"
            markerHeight="8"
            refX="6"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L0,6 L7,3 z" fill="#4f46e5" />
          </marker>
        </defs>

        <rect
          x={8}
          y={20}
          width={136}
          height={64}
          rx={12}
          fill="#eef2ff"
          stroke="#4f46e5"
          strokeWidth={1.6}
        />
        <foreignObject x={14} y={24} width={124} height={56}>
          <div
            style={{
              fontSize: "11px",
              fontWeight: 600,
              color: "#1e1b4b",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              textAlign: "center",
              height: "100%",
              lineHeight: 1.25,
            }}
          >
            {fromText}
          </div>
        </foreignObject>

        <line
          x1={148}
          y1={52}
          x2={248}
          y2={52}
          stroke="#4f46e5"
          strokeWidth={2.2}
          strokeDasharray="6 4"
          markerEnd="url(#vs-arrow)"
        />

        {playing && (
          <circle r={5} fill="#059669" cy={52} cx={154}>
            <animate
              attributeName="cx"
              from="154"
              to="244"
              dur="1.6s"
              repeatCount="indefinite"
            />
          </circle>
        )}

        <text
          x={200}
          y={36}
          textAnchor="middle"
          fontSize="10"
          fontWeight="700"
          fill="#4f46e5"
        >
          {transferText.length > 22 ? `${transferText.slice(0, 20)}…` : transferText}
        </text>

        <rect
          x={256}
          y={20}
          width={136}
          height={64}
          rx={12}
          fill="#ecfdf5"
          stroke="#059669"
          strokeWidth={1.6}
        />
        <foreignObject x={262} y={24} width={124} height={56}>
          <div
            style={{
              fontSize: "11px",
              fontWeight: 600,
              color: "#064e3b",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              textAlign: "center",
              height: "100%",
              lineHeight: 1.25,
            }}
          >
            {toText}
          </div>
        </foreignObject>
      </svg>

      <div className="row-between" style={{ gap: "8px" }}>
        <button
          type="button"
          onClick={() => setPlaying((p) => !p)}
          className="btn btn-sm"
        >
          {playing ? ui.reset : ui.play}
        </button>

        {steps.length > 0 && (
          <div className="row" style={{ gap: "6px" }}>
            {steps.map((_, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setActiveStep(idx)}
                className={`btn btn-sm ${activeStep === idx ? "btn-primary" : ""}`}
              >
                {ui.step} {idx + 1}
              </button>
            ))}
          </div>
        )}
      </div>

      {steps[activeStep] && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: "8px",
            background: "#fff",
            border: "1px solid var(--border)",
            fontSize: "0.8rem",
          }}
        >
          {pickText(steps[activeStep], lang)}
        </div>
      )}
    </div>
  );
}

export function InteractiveVisual({ spec, language }: InteractiveVisualProps) {
  const ui = UI_TEXT[language] || UI_TEXT.en;
  const title = pickText(spec.title, language);
  const caption = pickText(spec.caption, language);

  return (
    <div
      style={{
        background: "#ffffff",
        border: "1px solid #fde68a",
        borderRadius: "10px",
        padding: "12px",
        display: "flex",
        flexDirection: "column",
        gap: "8px",
      }}
    >
      <div className="row-between">
        <strong style={{ fontSize: "0.72rem", color: "var(--primary)" }}>
          {ui.visualAid}
        </strong>
        <span className="pill" style={{ fontSize: "0.7rem" }}>
          {spec.template}
        </span>
      </div>

      {title && (
        <strong style={{ fontSize: "0.88rem", color: "var(--text)" }}>
          {title}
        </strong>
      )}

      {spec.template === "fraction_compare" && (
        <FractionCompareVisual spec={spec} lang={language} />
      )}
      {spec.template === "fraction_add" && (
        <FractionAddVisual spec={spec} lang={language} />
      )}
      {spec.template === "mixed_number" && (
        <MixedNumberVisual spec={spec} lang={language} />
      )}
      {spec.template === "bar_breakdown" && (
        <BarBreakdownVisual spec={spec} lang={language} />
      )}
      {spec.template === "process_transfer" && (
        <ProcessTransferVisual spec={spec} lang={language} />
      )}

      {caption && (
        <p className="muted" style={{ margin: 0, fontSize: "0.78rem" }}>
          {caption}
        </p>
      )}
    </div>
  );
}
