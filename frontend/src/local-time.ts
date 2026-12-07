const minute = 60_000;
const day = 24 * 60 * minute;

export function localInput(value: string): string {
  const date = new Date(value);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * minute);
  return local.toISOString().slice(0, 23).replace(/(\.\d*?[1-9])0+$|\.0+$/, '$1').replace(/:00$/, '');
}

export function resolveLocalTime(value: string, original?: string):
  { iso: string } | { error: 'invalid' | 'nonexistent' | 'ambiguous' } {
  if (original && value === localInput(original)) {
    return { iso: original };
  }

  const wall = new Date(value + 'Z');
  const wallTime = wall.getTime();
  const candidate = new Date(value);
  const instant = candidate.getTime();
  if (!Number.isFinite(wallTime) || !Number.isFinite(instant) || !wall.toISOString().startsWith(value)) {
    return { error: 'invalid' };
  }
  if (instant - candidate.getTimezoneOffset() * minute !== wallTime) {
    return { error: 'nonexistent' };
  }

  for (const nearby of [instant - day, instant + day]) {
    const offset = new Date(nearby).getTimezoneOffset();
    const alternative = new Date(wallTime + offset * minute);
    if (alternative.getTime() !== instant && alternative.getTimezoneOffset() === offset) {
      return { error: 'ambiguous' };
    }
  }
  return { iso: candidate.toISOString() };
}
