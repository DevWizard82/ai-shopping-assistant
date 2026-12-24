interface DecimalParts {
  sign: 1 | -1;
  digits: bigint;
  scale: number;
}

const DECIMAL_PATTERN = /^(-?)(\d+)(?:\.(\d+))?$/;

function parseDecimal(value: string): DecimalParts | null {
  const match = DECIMAL_PATTERN.exec(value.trim());
  if (!match) return null;
  const fraction = match[3] ?? '';
  return {
    sign: match[1] === '-' ? -1 : 1,
    digits: BigInt(`${match[2]}${fraction}`),
    scale: fraction.length,
  };
}

function scaled(parts: DecimalParts, scale: number): bigint {
  return (
    BigInt(parts.sign) *
    parts.digits *
    10n ** BigInt(scale - parts.scale)
  );
}

export function compareDecimals(left: string, right: string): number | null {
  const a = parseDecimal(left);
  const b = parseDecimal(right);
  if (!a || !b) return null;
  const scale = Math.max(a.scale, b.scale);
  const av = scaled(a, scale);
  const bv = scaled(b, scale);
  return av === bv ? 0 : av > bv ? 1 : -1;
}

export function decimalMinMax(
  values: string[],
): { min: string; max: string } | null {
  const valid = values.filter((value) => parseDecimal(value) !== null);
  if (valid.length === 0) return null;
  let min = valid[0];
  let max = valid[0];
  for (const value of valid.slice(1)) {
    if (compareDecimals(value, min)! < 0) min = value;
    if (compareDecimals(value, max)! > 0) max = value;
  }
  return { min, max };
}

export function decimalChangePercent(
  from: string,
  to: string,
): { label: string; direction: 'up' | 'down' | 'flat' } | null {
  const a = parseDecimal(from);
  const b = parseDecimal(to);
  if (!a || !b || a.digits === 0n) return null;

  const scale = Math.max(a.scale, b.scale);
  const start = scaled(a, scale);
  const end = scaled(b, scale);
  const difference = end - start;
  if (difference === 0n) return { label: '0%', direction: 'flat' };

  const absolute = difference < 0n ? -difference : difference;
  const startAbsolute = start < 0n ? -start : start;
  // One decimal of a percent, rounded half-up, using integers only.
  const tenths =
    (absolute * 1000n + startAbsolute / 2n) / startAbsolute;
  return {
    label: `${tenths / 10n}.${tenths % 10n}%`,
    direction: difference > 0n ? 'up' : 'down',
  };
}

export function decimalBarPercent(
  value: string,
  min: string,
  max: string,
): string {
  const v = parseDecimal(value);
  const lo = parseDecimal(min);
  const hi = parseDecimal(max);
  if (!v || !lo || !hi) return '0%';
  const scale = Math.max(v.scale, lo.scale, hi.scale);
  const valueInt = scaled(v, scale);
  const minInt = scaled(lo, scale);
  const maxInt = scaled(hi, scale);
  if (maxInt === minInt) return '65%';
  const percent = 25n + (75n * (valueInt - minInt)) / (maxInt - minInt);
  const bounded = percent < 8n ? 8n : percent > 100n ? 100n : percent;
  return `${bounded}%`;
}

export function groupByCurrency<T extends { currency: string }>(
  points: T[],
): { currency: string; points: T[] }[] {
  const groups = new Map<string, T[]>();
  for (const point of points) {
    const group = groups.get(point.currency) ?? [];
    group.push(point);
    groups.set(point.currency, group);
  }
  return Array.from(groups, ([currency, grouped]) => ({
    currency,
    points: grouped,
  }));
}
