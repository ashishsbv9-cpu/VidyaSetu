import { useEffect, useState } from "react";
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
    pause: string;
    reset: string;
    prev: string;
    next: string;
    splitParts: string;
    slices: string;
    whole: string;
    part: string;
    larger: string;
    smaller: string;
    equal: string;
    step: string;
    result: string;
    highlightDiff: string;
    showAll: string;
    verdictLabel: string;
    ruleLabel: string;
    verified: string;
    conflict: string;
    focusKeyProof: string;
    jumpAnswer: string;
    keyEvidence: string;
  }
> = {
  en: {
    visualAid: "INTERACTIVE VISUAL AID",
    play: "Play",
    pause: "Pause",
    reset: "Reset",
    prev: "Prev",
    next: "Next",
    splitParts: "Split into Equal Parts",
    slices: "Right Slices",
    whole: "Wholes",
    part: "Slices",
    larger: "Left piece is larger",
    smaller: "Left piece is smaller",
    equal: "Both pieces are equal",
    step: "Step",
    result: "Combined",
    highlightDiff: "Highlight Answer Proof",
    showAll: "Show All Rows",
    verdictLabel: "Justification",
    ruleLabel: "Syllabus Rule",
    verified: "VERIFIED ✓",
    conflict: "MISMATCH ✗",
    focusKeyProof: "Focus Key Proof",
    jumpAnswer: "Jump to Answer",
    keyEvidence: "Key Proof",
  },
  hi: {
    visualAid: "इंटरैक्टिव दृश्य सहायता",
    play: "चलाएँ",
    pause: "रोकें",
    reset: "रीसेट",
    prev: "पिछला",
    next: "अगला",
    splitParts: "बराबर हिस्सों में बाँटें",
    slices: "दाएँ टुकड़े",
    whole: "पूरे",
    part: "हिस्से",
    larger: "बायाँ टुकड़ा बड़ा है",
    smaller: "बायाँ टुकड़ा छोटा है",
    equal: "दोनों बराबर हैं",
    step: "चरण",
    result: "कुल योग",
    highlightDiff: "मुख्य प्रमाण दिखाएँ",
    showAll: "सभी दिखाएँ",
    verdictLabel: "तर्क व कारण",
    ruleLabel: "पाठ नियम",
    verified: "सही प्रमाण ✓",
    conflict: "मेल नहीं ✗",
    focusKeyProof: "मुख्य प्रमाण चुनें",
    jumpAnswer: "उत्तर पर जाएँ",
    keyEvidence: "मुख्य प्रमाण",
  },
  kn: {
    visualAid: "ಸಂವಾದಾತ್ಮಕ ದೃಶ್ಯ ಸಹಾಯ",
    play: "ಪ್ಲೇ ಮಾಡಿ",
    pause: "ನಿಲ್ಲಿಸಿ",
    reset: "ರೀಸೆಟ್",
    prev: "ಹಿಂದಿನ",
    next: "ಮುಂದಿನ",
    splitParts: "ಸಮಾನ ಭಾಗಗಳಾಗಿ ವಿಭಜಿಸಿ",
    slices: "ಬಲ ಭಾಗಗಳು",
    whole: "ಪೂರ್ಣ",
    part: "ಭಾಗಗಳು",
    larger: "ಎಡ ತುಂಡು ದೊಡ್ಡದಾಗಿದೆ",
    smaller: "ಎಡ ತುಂಡು ಚಿಕ್ಕದಾಗಿದೆ",
    equal: "ಎರಡೂ ಸಮಾನವಾಗಿವೆ",
    step: "ಹಂತ",
    result: "ಒಟ್ಟು",
    highlightDiff: "ಉತ್ತರದ ಪುರಾವೆ ತೋರಿಸಿ",
    showAll: "ಎಲ್ಲಾ ಸಾಲುಗಳು",
    verdictLabel: "ಸಮರ್ಥನೆ",
    ruleLabel: "ಪಠ್ಯ ನಿಯಮ",
    verified: "ಸರಿಯಾದ ಪುರಾವೆ ✓",
    conflict: "ಹೊಂದಿಕೆಯಾಗಲ್ಲ ✗",
    focusKeyProof: "ಮುಖ್ಯ ಪುರಾವೆ ನೋಡಿ",
    jumpAnswer: "ಉತ್ತರಕ್ಕೆ ಹೋಗಿ",
    keyEvidence: "ಮುಖ್ಯ ಪುರಾವೆ",
  },
};

function pickText(lt: LocalizedText | null | undefined, lang: Language): string {
  if (!lt) return "";
  return lt[lang] || lt.en || lt.hi || lt.kn || "";
}

function truncateText(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  return `${text.slice(0, maxLen - 1)}…`;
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
        fill={safeNum >= 1 ? fillColor : "#f8fafc"}
        stroke="#0B1120"
        strokeWidth={2}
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
            fill={active ? fillColor : "#FFFDF5"}
            stroke="#0B1120"
            strokeWidth={1.8}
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
        style={{ maxWidth: "430px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        <PieCircle cx={90} cy={60} r={44} numerator={ln} denominator={ld} fillColor="#1D4ED8" />
        <text x={90} y={124} textAnchor="middle" fontSize="13" fontWeight="800" fill="#0B1120">
          {ln}/{ld}
        </text>

        <circle cx={180} cy={60} r={20} fill="#FACC15" stroke="#0B1120" strokeWidth={2.2} />
        <text x={180} y={66} textAnchor="middle" fontSize="18" fontWeight="900" fill="#0B1120">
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
        <text x={270} y={124} textAnchor="middle" fontSize="13" fontWeight="800" fill="#0B1120">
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
        <span className="pill" style={{ background: "#FEF9C3" }}>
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
        <text x={10} y={24} fontSize="12" fontWeight="800" fill="#0B1120">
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
              fill={i < aFilled ? "#1D4ED8" : "#FFFDF5"}
              stroke="#0B1120"
              strokeWidth={1.6}
              style={{ transition: "all 0.35s ease" }}
            />
          );
        })}

        <text x={10} y={62} fontSize="12" fontWeight="800" fill="#0B1120">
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
              fill={i < bFilled ? "#059669" : "#FFFDF5"}
              stroke="#0B1120"
              strokeWidth={1.6}
              style={{ transition: "all 0.35s ease" }}
            />
          );
        })}

        <text x={10} y={114} fontSize="11" fontWeight="800" fill="#1D4ED8">
          {split ? `${resNum}/${commonDen}` : ui.result}
        </text>
        {Array.from({ length: commonDen }).map((_, i) => {
          const w = barW / commonDen;
          let fill = "#FFFDF5";
          if (split) {
            if (i < aScaled) fill = "#1D4ED8";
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
              stroke="#0B1120"
              strokeWidth={1.6}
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
              fill="#FACC15"
              stroke="#0B1120"
              strokeWidth={2.2}
            />
            <text
              x={42 + idx * 72}
              y={84}
              textAnchor="middle"
              fontSize="11"
              fontWeight="700"
              fill="#0B1120"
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
          fillColor="#1D4ED8"
        />
        <text
          x={42 + wholes * 72}
          y={84}
          textAnchor="middle"
          fontSize="11"
          fontWeight="800"
          fill="#1D4ED8"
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
  const maxVal = Math.max(1, ...bars.map((b) => Math.abs(b.value)));
  const scaleMax = maxVal <= 100 && bars.every((b) => b.unit === "%") ? 100 : maxVal * 1.1;
  const rowH = 36;
  const svgH = Math.max(64, bars.length * rowH + 12);

  return (
    <div className="stack" style={{ gap: "8px" }}>
      <svg
        viewBox={`0 0 420 ${svgH}`}
        width="100%"
        style={{ maxWidth: "480px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        {bars.map((bar, idx) => {
          const y = 8 + idx * rowH;
          const pct = Math.max(8, (Math.abs(bar.value) / scaleMax) * 210);
          const color = bar.color || "#1D4ED8";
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
                y={y + 18}
                fontSize="11"
                fontWeight={isActive ? "800" : "700"}
                fill="#0B1120"
              >
                {truncateText(label, 18)}
              </text>
              <rect
                x={136}
                y={y + 4}
                width={210}
                height={20}
                rx={4}
                fill="#FFFDF5"
                stroke="#0B1120"
                strokeWidth={1.6}
              />
              <rect
                x={136}
                y={y + 4}
                width={pct}
                height={20}
                rx={4}
                fill={color}
                stroke="#0B1120"
                strokeWidth={1.6}
                opacity={activeIdx === null || isActive ? 1 : 0.45}
                style={{ transition: "width 0.45s ease, opacity 0.25s ease" }}
              />
              <text
                x={354}
                y={y + 18}
                fontSize="11"
                fontWeight="800"
                fill="#0B1120"
              >
                {bar.value}
                {bar.unit}
              </text>
            </g>
          );
        })}
      </svg>

      {activeIdx !== null && bars[activeIdx] && (
        <div className="pill" style={{ background: "#FEF9C3", alignSelf: "flex-start" }}>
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
            <path d="M0,0 L0,6 L7,3 z" fill="#0B1120" />
          </marker>
        </defs>

        <rect
          x={8}
          y={20}
          width={136}
          height={64}
          rx={6}
          fill="#DBEAFE"
          stroke="#0B1120"
          strokeWidth={2.2}
        />
        <foreignObject x={14} y={24} width={124} height={56}>
          <div
            style={{
              fontSize: "11px",
              fontWeight: 700,
              color: "#0B1120",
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
          stroke="#0B1120"
          strokeWidth={2.4}
          strokeDasharray="6 4"
          markerEnd="url(#vs-arrow)"
        />

        {playing && (
          <circle r={5.5} fill="#FACC15" stroke="#0B1120" strokeWidth={1.6} cy={52} cx={154}>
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
          fontWeight="800"
          fill="#1D4ED8"
        >
          {truncateText(transferText, 22)}
        </text>

        <rect
          x={256}
          y={20}
          width={136}
          height={64}
          rx={6}
          fill="#DCFCE7"
          stroke="#0B1120"
          strokeWidth={2.2}
        />
        <foreignObject x={262} y={24} width={124} height={56}>
          <div
            style={{
              fontSize: "11px",
              fontWeight: 700,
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
          {playing ? ui.pause : ui.play}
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
            borderRadius: "6px",
            background: "#FFFDF5",
            border: "2px solid #0B1120",
            fontSize: "0.8rem",
            fontWeight: 600,
          }}
        >
          {pickText(steps[activeStep], lang)}
        </div>
      )}
    </div>
  );
}

function ConceptCompareVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const ui = UI_TEXT[lang];
  const rows = spec.compare_rows ?? [];
  const [selectedRow, setSelectedRow] = useState(0);
  const [focusWinner, setFocusWinner] = useState(true);

  const leftTitle = pickText(spec.left_title, lang) || "Option A";
  const rightTitle = pickText(spec.right_title, lang) || "Answer";
  const activeRow = rows[selectedRow] ?? rows[0];
  const verdict = pickText(spec.verdict, lang);

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox="0 0 420 112"
        width="100%"
        style={{ maxWidth: "480px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        <rect
          x={8}
          y={10}
          width={176}
          height={90}
          rx={6}
          fill={
            focusWinner && activeRow?.winner === "left"
              ? "#DCFCE7"
              : focusWinner && activeRow?.winner === "right"
              ? "#FEE2E2"
              : "#DBEAFE"
          }
          stroke="#0B1120"
          strokeWidth={2.4}
        />
        <text x={96} y={29} textAnchor="middle" fontSize="11" fontWeight="900" fill="#0B1120">
          {truncateText(leftTitle, 24)}
        </text>
        <line x1={18} y1={36} x2={174} y2={36} stroke="#0B1120" strokeWidth={1.4} />
        <foreignObject x={14} y={40} width={164} height={54}>
          <div
            style={{
              fontSize: "10.5px",
              fontWeight: 700,
              color: "#0B1120",
              textAlign: "center",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              height: "100%",
              lineHeight: 1.25,
            }}
          >
            {activeRow ? pickText(activeRow.left_val, lang) : leftTitle}
          </div>
        </foreignObject>

        <circle cx={210} cy={55} r={17} fill="#FACC15" stroke="#0B1120" strokeWidth={2.2} />
        <text x={210} y={59} textAnchor="middle" fontSize="11" fontWeight="900" fill="#0B1120">
          VS
        </text>

        <rect
          x={236}
          y={10}
          width={176}
          height={90}
          rx={6}
          fill={
            focusWinner && (activeRow?.winner === "right" || activeRow?.winner === "both")
              ? "#DCFCE7"
              : "#DBEAFE"
          }
          stroke="#0B1120"
          strokeWidth={2.4}
        />
        <text x={324} y={29} textAnchor="middle" fontSize="11" fontWeight="900" fill="#0B1120">
          {truncateText(rightTitle, 24)}
        </text>
        <line x1={246} y1={36} x2={402} y2={36} stroke="#0B1120" strokeWidth={1.4} />
        <foreignObject x={242} y={40} width={164} height={54}>
          <div
            style={{
              fontSize: "10.5px",
              fontWeight: 700,
              color: "#064e3b",
              textAlign: "center",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              height: "100%",
              lineHeight: 1.25,
            }}
          >
            {activeRow ? pickText(activeRow.right_val, lang) : rightTitle}
          </div>
        </foreignObject>
      </svg>

      {rows.length > 0 && (
        <div className="row-between" style={{ gap: "8px", flexWrap: "wrap" }}>
          <div className="row" style={{ gap: "6px", flexWrap: "wrap" }}>
            {rows.map((r, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setSelectedRow(idx)}
                className={`btn btn-sm ${selectedRow === idx ? "btn-primary" : ""}`}
              >
                {pickText(r.aspect, lang)}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setFocusWinner((prev) => !prev)}
            className="btn btn-sm"
            style={{ background: focusWinner ? "#FEF9C3" : "#fff" }}
          >
            {focusWinner ? ui.showAll : ui.highlightDiff}
          </button>
        </div>
      )}

      {verdict && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: "6px",
            background: "#DCFCE7",
            border: "2px solid #0B1120",
            fontSize: "0.8rem",
            fontWeight: 700,
          }}
        >
          <strong>{ui.verdictLabel}: </strong>
          {verdict}
        </div>
      )}
    </div>
  );
}

function SequenceFlowVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const ui = UI_TEXT[lang];
  const nodes = spec.nodes ?? [];
  const defaultIdx = Math.max(
    0,
    nodes.findIndex((n) => n.is_answer_step)
  );
  const [activeIdx, setActiveIdx] = useState(defaultIdx);
  const [playing, setPlaying] = useState(true);

  useEffect(() => {
    if (!playing || nodes.length <= 1) return;
    const timer = window.setInterval(() => {
      setActiveIdx((prev) => (prev + 1) % nodes.length);
    }, 1900);
    return () => window.clearInterval(timer);
  }, [playing, nodes.length]);

  if (nodes.length === 0) return null;

  const isCycle = Boolean(spec.is_cycle);
  const verdict = pickText(spec.verdict, lang);

  return (
    <div className="stack" style={{ gap: "10px" }}>
      {isCycle ? (
        <svg
          viewBox="0 0 420 200"
          width="100%"
          style={{ maxWidth: "460px", display: "block" }}
          role="img"
          aria-label={pickText(spec.title, lang)}
        >
          <circle
            cx={210}
            cy={100}
            r={62}
            fill="none"
            stroke="#0B1120"
            strokeWidth={2.5}
            strokeDasharray="7 5"
          />
          {nodes.map((node, idx) => {
            const angle = ((idx * 360) / nodes.length - 90) * (Math.PI / 180);
            const nx = 210 + 62 * Math.cos(angle);
            const ny = 100 + 62 * Math.sin(angle);
            const isCurrent = idx === activeIdx;
            const fill = isCurrent
              ? "#FACC15"
              : node.is_answer_step
              ? "#DCFCE7"
              : "#DBEAFE";
            return (
              <g
                key={idx}
                style={{ cursor: "pointer" }}
                onClick={() => {
                  setPlaying(false);
                  setActiveIdx(idx);
                }}
              >
                <rect
                  x={nx - 56}
                  y={ny - 20}
                  width={112}
                  height={40}
                  rx={6}
                  fill={fill}
                  stroke="#0B1120"
                  strokeWidth={isCurrent ? 3 : 2}
                />
                <text
                  x={nx}
                  y={ny - 3}
                  textAnchor="middle"
                  fontSize="9.5"
                  fontWeight="900"
                  fill="#1D4ED8"
                >
                  {node.badge || `${ui.step} ${idx + 1}`}
                  {node.is_answer_step ? " ★" : ""}
                </text>
                <text
                  x={nx}
                  y={ny + 12}
                  textAnchor="middle"
                  fontSize="10"
                  fontWeight="800"
                  fill="#0B1120"
                >
                  {truncateText(pickText(node.label, lang), 17)}
                </text>
              </g>
            );
          })}
        </svg>
      ) : (
        <svg
          viewBox="0 0 430 108"
          width="100%"
          style={{ maxWidth: "480px", display: "block" }}
          role="img"
          aria-label={pickText(spec.title, lang)}
        >
          <defs>
            <marker
              id="vs-seq-arrow"
              markerWidth="7"
              markerHeight="7"
              refX="5"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L6,3 z" fill="#0B1120" />
            </marker>
          </defs>
          {nodes.map((node, idx) => {
            const count = nodes.length;
            const gap = 16;
            const cardW = Math.floor((414 - gap * (count - 1)) / count);
            const x = 8 + idx * (cardW + gap);
            const isCurrent = idx === activeIdx;
            const fill = isCurrent
              ? "#FACC15"
              : node.is_answer_step
              ? "#DCFCE7"
              : "#FFFDF5";
            return (
              <g key={idx}>
                {idx < count - 1 && (
                  <line
                    x1={x + cardW + 2}
                    y1={54}
                    x2={x + cardW + gap - 3}
                    y2={54}
                    stroke="#0B1120"
                    strokeWidth={2.2}
                    markerEnd="url(#vs-seq-arrow)"
                  />
                )}
                <g
                  style={{ cursor: "pointer" }}
                  onClick={() => {
                    setPlaying(false);
                    setActiveIdx(idx);
                  }}
                >
                  <rect
                    x={x}
                    y={16}
                    width={cardW}
                    height={76}
                    rx={6}
                    fill={fill}
                    stroke="#0B1120"
                    strokeWidth={isCurrent ? 3 : 2}
                  />
                  <text
                    x={x + cardW / 2}
                    y={32}
                    textAnchor="middle"
                    fontSize="9.5"
                    fontWeight="900"
                    fill="#1D4ED8"
                  >
                    {node.badge || `S${idx + 1}`}
                    {node.is_answer_step ? " ★" : ""}
                  </text>
                  <foreignObject x={x + 4} y={36} width={Math.max(20, cardW - 8)} height={50}>
                    <div
                      style={{
                        fontSize: "10px",
                        fontWeight: 700,
                        color: "#0B1120",
                        textAlign: "center",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        height: "100%",
                        lineHeight: 1.2,
                      }}
                    >
                      {truncateText(pickText(node.label, lang), 28)}
                    </div>
                  </foreignObject>
                </g>
              </g>
            );
          })}
        </svg>
      )}

      <div className="row-between" style={{ gap: "8px", flexWrap: "wrap" }}>
        <div className="row" style={{ gap: "6px" }}>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setPlaying(false);
              setActiveIdx((prev) => (prev - 1 + nodes.length) % nodes.length);
            }}
          >
            {ui.prev}
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => setPlaying((p) => !p)}
          >
            {playing ? ui.pause : ui.play}
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setPlaying(false);
              setActiveIdx((prev) => (prev + 1) % nodes.length);
            }}
          >
            {ui.next}
          </button>
        </div>

        <span className="pill" style={{ background: "#FEF9C3" }}>
          {ui.step} {activeIdx + 1}/{nodes.length}
        </span>
      </div>

      {nodes[activeIdx] && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: "6px",
            background: nodes[activeIdx].is_answer_step ? "#DCFCE7" : "#FFFDF5",
            border: "2px solid #0B1120",
            fontSize: "0.8rem",
            fontWeight: 600,
          }}
        >
          <strong>{pickText(nodes[activeIdx].label, lang)}: </strong>
          {pickText(nodes[activeIdx].detail, lang)}
        </div>
      )}

      {verdict && (
        <div className="muted" style={{ fontSize: "0.78rem", fontWeight: 700 }}>
          ✓ {verdict}
        </div>
      )}
    </div>
  );
}

function ConceptMapVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const ui = UI_TEXT[lang];
  const mapNodes = spec.map_nodes ?? [];
  const keyIndex = Math.max(
    0,
    mapNodes.findIndex((n) => n.is_key)
  );
  const [activeIdx, setActiveIdx] = useState(keyIndex);

  const centerText = pickText(spec.center_label, lang) || "Core Concept";
  const count = mapNodes.length;

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox="0 0 420 210"
        width="100%"
        style={{ maxWidth: "460px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        {mapNodes.map((_node, idx) => {
          const angle = ((idx * 360) / Math.max(1, count) - 90) * (Math.PI / 180);
          const nx = 210 + 132 * Math.cos(angle);
          const ny = 105 + 70 * Math.sin(angle);
          const isCurrent = idx === activeIdx;
          return (
            <line
              key={`edge-${idx}`}
              x1={210}
              y1={105}
              x2={nx}
              y2={ny}
              stroke={isCurrent ? "#1D4ED8" : "#0B1120"}
              strokeWidth={isCurrent ? 3.2 : 1.8}
              strokeDasharray={isCurrent ? undefined : "5 4"}
            />
          );
        })}

        <rect
          x={146}
          y={82}
          width={128}
          height={46}
          rx={8}
          fill="#1D4ED8"
          stroke="#0B1120"
          strokeWidth={2.6}
        />
        <foreignObject x={152} y={86} width={116} height={38}>
          <div
            style={{
              fontSize: "10.5px",
              fontWeight: 800,
              color: "#FFFDF5",
              textAlign: "center",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              height: "100%",
              lineHeight: 1.2,
            }}
          >
            {truncateText(centerText, 30)}
          </div>
        </foreignObject>

        {mapNodes.map((node, idx) => {
          const angle = ((idx * 360) / Math.max(1, count) - 90) * (Math.PI / 180);
          const nx = 210 + 132 * Math.cos(angle);
          const ny = 105 + 70 * Math.sin(angle);
          const isCurrent = idx === activeIdx;
          const fill = isCurrent
            ? "#FACC15"
            : node.is_key
            ? "#DCFCE7"
            : "#FFFDF5";
          return (
            <g
              key={`node-${idx}`}
              style={{ cursor: "pointer" }}
              onClick={() => setActiveIdx(idx)}
            >
              <rect
                x={nx - 58}
                y={ny - 18}
                width={116}
                height={36}
                rx={6}
                fill={fill}
                stroke="#0B1120"
                strokeWidth={isCurrent ? 2.8 : 2}
              />
              <text
                x={nx}
                y={ny + 4}
                textAnchor="middle"
                fontSize="10"
                fontWeight="800"
                fill="#0B1120"
              >
                {node.is_key ? "★ " : ""}
                {truncateText(pickText(node.label, lang), 17)}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="row-between" style={{ gap: "8px", flexWrap: "wrap" }}>
        <div className="row" style={{ gap: "6px", flexWrap: "wrap" }}>
          {mapNodes.map((n, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setActiveIdx(idx)}
              className={`btn btn-sm ${activeIdx === idx ? "btn-primary" : ""}`}
            >
              {n.is_key ? "★ " : ""}
              {truncateText(pickText(n.label, lang), 18)}
            </button>
          ))}
        </div>
        {activeIdx !== keyIndex && (
          <button
            type="button"
            onClick={() => setActiveIdx(keyIndex)}
            className="btn btn-sm"
            style={{ background: "#FEF9C3" }}
          >
            {ui.focusKeyProof}
          </button>
        )}
      </div>

      {mapNodes[activeIdx] && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: "6px",
            background: mapNodes[activeIdx].is_key ? "#DCFCE7" : "#FFFDF5",
            border: "2px solid #0B1120",
            fontSize: "0.8rem",
            fontWeight: 600,
          }}
        >
          {mapNodes[activeIdx].is_key && (
            <strong style={{ color: "#059669" }}>[{ui.keyEvidence}] </strong>
          )}
          {pickText(mapNodes[activeIdx].detail, lang)}
        </div>
      )}
    </div>
  );
}

function AnswerProofVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const ui = UI_TEXT[lang];
  const checks = spec.checks ?? [];
  const validIdx = Math.max(
    0,
    checks.findIndex((c) => c.is_valid)
  );
  const [selectedIdx, setSelectedIdx] = useState(validIdx);
  const activeCheck = checks[selectedIdx];
  const ruleText = pickText(spec.rule_text, lang);

  return (
    <div className="stack" style={{ gap: "10px" }}>
      {ruleText && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: "6px",
            background: "#DBEAFE",
            border: "2px solid #0B1120",
            fontSize: "0.8rem",
            fontWeight: 700,
          }}
        >
          <strong>{ui.ruleLabel}: </strong>
          {ruleText}
        </div>
      )}

      <svg
        viewBox="0 0 420 72"
        width="100%"
        style={{ maxWidth: "460px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        <rect
          x={6}
          y={8}
          width={408}
          height={56}
          rx={6}
          fill={activeCheck?.is_valid ? "#DCFCE7" : "#FEE2E2"}
          stroke="#0B1120"
          strokeWidth={2.4}
        />
        <rect
          x={14}
          y={18}
          width={106}
          height={36}
          rx={4}
          fill={activeCheck?.is_valid ? "#059669" : "#DC2626"}
          stroke="#0B1120"
          strokeWidth={1.8}
        />
        <text x={67} y={40} textAnchor="middle" fontSize="11" fontWeight="900" fill="#FFFDF5">
          {activeCheck?.is_valid ? ui.verified : ui.conflict}
        </text>
        <foreignObject x={130} y={14} width={276} height={44}>
          <div
            style={{
              fontSize: "11px",
              fontWeight: 700,
              color: "#0B1120",
              display: "flex",
              alignItems: "center",
              height: "100%",
              lineHeight: 1.25,
            }}
          >
            {activeCheck ? pickText(activeCheck.reason, lang) : ""}
          </div>
        </foreignObject>
      </svg>

      <div className="row" style={{ gap: "6px", flexWrap: "wrap" }}>
        {checks.map((c, idx) => {
          const active = idx === selectedIdx;
          return (
            <button
              key={idx}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className="btn btn-sm"
              style={{
                background: active
                  ? c.is_valid
                    ? "#059669"
                    : "#DC2626"
                  : c.is_valid
                  ? "#DCFCE7"
                  : "#FFFDF5",
                color: active ? "#FFFDF5" : "#0B1120",
              }}
            >
              {c.is_valid ? "✓ " : "✗ "}
              {truncateText(pickText(c.label, lang), 26)}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function TimelineAxisVisual({
  spec,
  lang,
}: {
  spec: VisualSpec;
  lang: Language;
}) {
  const ui = UI_TEXT[lang];
  const markers = spec.markers ?? [];
  const answerIdx = Math.max(
    0,
    markers.findIndex((m) => m.is_answer)
  );
  const [selectedIdx, setSelectedIdx] = useState(answerIdx);
  const verdict = pickText(spec.verdict, lang);

  return (
    <div className="stack" style={{ gap: "10px" }}>
      <svg
        viewBox="0 0 420 112"
        width="100%"
        style={{ maxWidth: "480px", display: "block" }}
        role="img"
        aria-label={pickText(spec.title, lang)}
      >
        <line x1={28} y1={58} x2={392} y2={58} stroke="#0B1120" strokeWidth={3} />
        <text x={28} y={92} textAnchor="start" fontSize="10" fontWeight="800" fill="#475569">
          {pickText(spec.axis_min_label, lang)}
        </text>
        <text x={392} y={92} textAnchor="end" fontSize="10" fontWeight="800" fill="#475569">
          {pickText(spec.axis_max_label, lang)}
        </text>

        {markers.map((mk, idx) => {
          const x = 32 + (Math.max(0, Math.min(100, mk.position)) / 100) * 356;
          const isCurrent = idx === selectedIdx;
          const fill = isCurrent
            ? "#FACC15"
            : mk.is_answer
            ? "#059669"
            : "#1D4ED8";
          return (
            <g
              key={idx}
              style={{ cursor: "pointer" }}
              onClick={() => setSelectedIdx(idx)}
            >
              <line x1={x} y1={34} x2={x} y2={58} stroke="#0B1120" strokeWidth={2} />
              <circle
                cx={x}
                cy={58}
                r={isCurrent ? 10 : 7.5}
                fill={fill}
                stroke="#0B1120"
                strokeWidth={2.2}
              />
              <text
                x={x}
                y={24}
                textAnchor="middle"
                fontSize="10"
                fontWeight="800"
                fill="#0B1120"
              >
                {mk.value_text || truncateText(pickText(mk.label, lang), 10)}
                {mk.is_answer ? " ★" : ""}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="row-between" style={{ gap: "8px", flexWrap: "wrap" }}>
        <div className="row" style={{ gap: "6px", flexWrap: "wrap" }}>
          {markers.map((mk, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className={`btn btn-sm ${selectedIdx === idx ? "btn-primary" : ""}`}
            >
              {mk.is_answer ? "★ " : ""}
              {truncateText(pickText(mk.label, lang), 20)}
            </button>
          ))}
        </div>
        {selectedIdx !== answerIdx && (
          <button
            type="button"
            onClick={() => setSelectedIdx(answerIdx)}
            className="btn btn-sm"
            style={{ background: "#FEF9C3" }}
          >
            {ui.jumpAnswer}
          </button>
        )}
      </div>

      {markers[selectedIdx] && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: "6px",
            background: markers[selectedIdx].is_answer ? "#DCFCE7" : "#FFFDF5",
            border: "2px solid #0B1120",
            fontSize: "0.8rem",
            fontWeight: 600,
          }}
        >
          <strong>{pickText(markers[selectedIdx].label, lang)}: </strong>
          {pickText(markers[selectedIdx].detail, lang)}
        </div>
      )}

      {verdict && (
        <div className="muted" style={{ fontSize: "0.78rem", fontWeight: 700 }}>
          ✓ {verdict}
        </div>
      )}
    </div>
  );
}

export function InteractiveVisual({ spec, language }: InteractiveVisualProps) {
  const ui = UI_TEXT[language] || UI_TEXT.en;
  const title = pickText(spec.title, language);
  const caption = pickText(spec.caption, language);
  const specKey = `${spec.template}:${title}`;

  return (
    <div
      style={{
        background: "#FFFDF5",
        border: "2.5px solid #0B1120",
        boxShadow: "4px 4px 0 #0B1120",
        borderRadius: "8px",
        padding: "12px",
        display: "flex",
        flexDirection: "column",
        gap: "8px",
      }}
    >
      <div className="row-between">
        <strong style={{ fontSize: "0.72rem", color: "#1D4ED8", letterSpacing: "0.04em" }}>
          {ui.visualAid}
        </strong>
        <span className="pill" style={{ fontSize: "0.68rem", background: "#FACC15" }}>
          {spec.template}
        </span>
      </div>

      {title && (
        <strong style={{ fontSize: "0.9rem", color: "#0B1120" }}>
          {title}
        </strong>
      )}

      {spec.template === "fraction_compare" && (
        <FractionCompareVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "fraction_add" && (
        <FractionAddVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "mixed_number" && (
        <MixedNumberVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "bar_breakdown" && (
        <BarBreakdownVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "process_transfer" && (
        <ProcessTransferVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "concept_compare" && (
        <ConceptCompareVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "sequence_flow" && (
        <SequenceFlowVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "concept_map" && (
        <ConceptMapVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "answer_proof" && (
        <AnswerProofVisual key={specKey} spec={spec} lang={language} />
      )}
      {spec.template === "timeline_axis" && (
        <TimelineAxisVisual key={specKey} spec={spec} lang={language} />
      )}

      {caption && (
        <p className="muted" style={{ margin: 0, fontSize: "0.78rem" }}>
          {caption}
        </p>
      )}
    </div>
  );
}
