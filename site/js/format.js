// Number and unit formatting, Slovak style: decimal comma (41,8 d), true minus sign, no thousands grouping
// (BJD 2454978,128 reads better ungrouped). Fractions are stored as fractions in the data and shown as %.

const MINUS = '−';
/** "-0.25" -> "−0,25" (also inside exponents: 1.0e-5 -> 1,0e−5). */
export const sk = s => String(s).replace(/-/g, MINUS).replace(/(\d)\.(\d)/g, '$1,$2');

/** Round to `sig` significant digits, as a plain string (no exponent for normal ranges). */
export function sigfig(v, sig = 4) {
  if (!Number.isFinite(v)) return '—';
  if (v === 0) return '0';
  const mag = Math.floor(Math.log10(Math.abs(v)));
  const dec = Math.max(0, sig - 1 - mag);
  if (Math.abs(v) < 1e-4 || Math.abs(v) >= 1e7) return sk(v.toExponential(sig - 1));
  return sk(v.toFixed(Math.min(dec, 10)));
}

export function fixed(v, d) { return Number.isFinite(v) ? sk(v.toFixed(d)) : '—'; }

/** Drop trailing zeros after the decimal comma: "41,80500" -> "41,805", "20,00" -> "20". */
export const trimZeros = s => (/,\d*$/.test(s) ? s.replace(/,?0+$/, '') : s);

/** Decimals that show an uncertainty with 2 significant digits. */
export function decimalsFor(err) {
  if (!(err > 0)) return null;
  return Math.max(0, 1 - Math.floor(Math.log10(err)));
}

/** { value, unit } -> { value: number, unit: display string }, converting fractions to %. */
export function display(v, unit) {
  const u = (unit || '').trim();
  if (u === 'fraction') return { value: v * 100, unit: '%' };
  if (u === 'deg') return { value: v, unit: '°' };
  if (u === 'modes' || u === 'count') return { value: v, unit: '' };   // a count: the text names what is counted
  if (u === 'R_sun' || u === 'Rsun') return { value: v, unit: 'R☉' };
  return { value: v, unit: u };
}

/** Format a number for a value cell: digits from config, or from an uncertainty, or 4 significant. */
export function fmt(v, digits) {
  if (!Number.isFinite(v)) return '—';
  if (Number.isInteger(v) && Math.abs(v) < 1e6 && digits == null) return sk(String(v));
  return digits != null ? fixed(v, digits) : sigfig(v, 4);
}

/** Units that read as a word after the number vs. long notes that belong on their own line. */
export const isShortUnit = u => u.length <= 8;
