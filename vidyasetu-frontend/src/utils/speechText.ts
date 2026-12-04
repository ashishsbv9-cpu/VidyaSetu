import type { Language } from "../types";

const SMALL_EN_NUMBERS: Record<number, string> = {
  0: "zero",
  1: "one",
  2: "two",
  3: "three",
  4: "four",
  5: "five",
  6: "six",
  7: "seven",
  8: "eight",
  9: "nine",
  10: "ten",
  11: "eleven",
  12: "twelve",
};

const COMMON_FRACTIONS: Record<Language, Record<string, string>> = {
  en: {
    "1/2": "one half",
    "1/3": "one third",
    "2/3": "two thirds",
    "1/4": "one quarter",
    "3/4": "three quarters",
    "1/5": "one fifth",
    "2/5": "two fifths",
    "3/5": "three fifths",
    "4/5": "four fifths",
    "1/6": "one sixth",
    "5/6": "five sixths",
    "1/8": "one eighth",
    "3/8": "three eighths",
    "5/8": "five eighths",
    "7/8": "seven eighths",
  },
  hi: {
    "1/2": "आधा",
    "1/3": "एक तिहाई",
    "2/3": "दो तिहाई",
    "1/4": "एक चौथाई",
    "3/4": "तीन चौथाई",
  },
  kn: {
    "1/2": "ಅರ್ಧ",
    "1/3": "ಮೂರನೇ ಒಂದು",
    "2/3": "ಮೂರನೇ ಎರಡು",
    "1/4": "ಕಾಲು",
    "3/4": "ಮುಕ್ಕಾಲು",
  },
};

function numWordEn(n: number): string {
  return SMALL_EN_NUMBERS[n] ?? String(n);
}

function formatFraction(num: number, den: number, lang: Language): string {
  const key = `${num}/${den}`;
  const exact = COMMON_FRACTIONS[lang]?.[key];
  if (exact) return exact;
  if (lang === "hi") return `${num} बटा ${den}`;
  if (lang === "kn") return `${num} ಭಾಗಿಸು ${den}`;
  return `${numWordEn(num)} over ${numWordEn(den)}`;
}

function formatMixedNumber(
  whole: number,
  num: number,
  den: number,
  lang: Language
): string {
  if (lang === "hi") {
    if (whole === 1 && num === 1 && den === 2) return "डेढ़";
    if (whole === 2 && num === 1 && den === 2) return "ढाई";
    return `${whole} और ${formatFraction(num, den, lang)}`;
  }
  if (lang === "kn") {
    if (whole === 1 && num === 1 && den === 2) return "ಒಂದೂವರೆ";
    if (whole === 2 && num === 1 && den === 2) return "ಎರಡೂವರೆ";
    return `${whole} ಮತ್ತು ${formatFraction(num, den, lang)}`;
  }
  return `${numWordEn(whole)} and ${formatFraction(num, den, lang)}`;
}

export function cleanTextForSpeech(text: string, language: Language = "en"): string {
  if (!text || !text.trim()) return "";

  let s = text.replace(/\r\n/g, "\n");

  // 1. Strip markdown formatting while keeping content intact
  s = s.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
  s = s.replace(/\*\*/g, "").replace(/__/g, "").replace(/~~/g, "").replace(/`/g, "");
  s = s.replace(/^\s*[>#]+\s*/gm, "");
  s = s.replace(/^\s*[-*•]+\s+/gm, "");

  // 2. Replace arrows
  const arrowWord =
    language === "hi" ? " बनता है " : language === "kn" ? " ಆಗುತ್ತದೆ " : " becomes ";
  s = s.replace(/\s*(?:->|=>|→)\s*/g, arrowWord);

  // 3. Mixed numbers before simple fractions
  s = s.replace(/\b(\d+)\s+(\d+)\s*\/\s*(\d+)\b/g, (_m, w, n, d) =>
    formatMixedNumber(Number(w), Number(n), Number(d), language)
  );

  // 4. Simple fractions
  s = s.replace(/\b(\d+)\s*\/\s*(\d+)\b/g, (_m, n, d) =>
    formatFraction(Number(n), Number(d), language)
  );

  // 5. Math operators
  const eqWord =
    language === "hi" ? " बराबर " : language === "kn" ? " ಸಮ " : " equals ";
  const plusWord =
    language === "hi" ? " जमा " : language === "kn" ? " ಕೂಡಿಸು " : " plus ";
  const minusWord =
    language === "hi" ? " घटा " : language === "kn" ? " ಕಳೆಯಿರಿ " : " minus ";
  const timesWord =
    language === "hi" ? " गुणा " : language === "kn" ? " ಗುಣಿಸು " : " times ";
  const divWord =
    language === "hi" ? " भाग " : language === "kn" ? " ಭಾಗಿಸು " : " divided by ";

  s = s.replace(/(\d)\s*\*\s*(\d)/g, `$1${timesWord}$2`);
  s = s.replace(/\s*×\s*/g, timesWord);
  s = s.replace(/\s*÷\s*/g, divWord);
  s = s.replace(/\s*=\s*/g, eqWord);
  s = s.replace(/\s*\+\s*/g, plusWord);
  s = s.replace(/(\d)\s*-\s*(\d)/g, `$1${minusWord}$2`);

  // 6. Remove remaining noisy markdown/bracket symbols
  s = s.replace(/[*_#>~[\]]+/g, " ");

  // 7. Convert line breaks into natural pauses and normalize whitespace
  s = s
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => (/[.!?।]$/.test(line) ? line : `${line}.`))
    .join(" ");

  s = s.replace(/\.{2,}/g, ".").replace(/\s+/g, " ").trim();
  return s;
}
