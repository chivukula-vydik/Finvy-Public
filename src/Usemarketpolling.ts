/**
 * useMarketPolling.ts  ->  src/useMarketPolling.ts
 *
 * IST-aware smart polling hook.
 *
 * Behaviour:
 *  - Market OPEN  (Mon-Fri 09:15-15:30 IST): fires onTick every `intervalMs` (default 90 s)
 *  - Market CLOSED (evenings / weekends): fires onTick ONCE then stops
 *  - Self-rescheduling: setTimeout wakes at exactly 09:15 or 15:30 IST -- zero wasted calls
 *
 * Returns { isMarketOpen, nextEventLabel } for header pill display.
 */

import { useEffect, useRef, useState, useCallback } from 'react';

// -- IST helpers --------------------------------------------------------------

function nowInIST(): Date {
  const now   = new Date();
  const utcMs = now.getTime() + now.getTimezoneOffset() * 60_000;
  return new Date(utcMs + 5.5 * 3_600_000);
}

export function isNSEOpen(holidays: string[] = []): boolean {
  const ist     = nowInIST();
  const day     = ist.getDay();
  const hhmm    = ist.getHours() * 100 + ist.getMinutes();
  const dateStr = ist.toISOString().slice(0, 10);
  if (day === 0 || day === 6)     return false;
  if (holidays.includes(dateStr)) return false;
  return hhmm >= 915 && hhmm < 1530;
}

export function msUntilNextEvent(): number {
  const ist         = nowInIST();
  const day         = ist.getDay();
  const secsIntoDay = ist.getHours() * 3600 + ist.getMinutes() * 60 + ist.getSeconds();
  const ms          = ist.getMilliseconds();
  const openSec     = 9 * 3600 + 15 * 60;   // 09:15
  const closeSec    = 15 * 3600 + 30 * 60;  // 15:30

  if (day >= 1 && day <= 5) {
    const hhmm = ist.getHours() * 100 + ist.getMinutes();
    if (hhmm < 915)  return (openSec  - secsIntoDay) * 1000 - ms;
    if (hhmm < 1530) return (closeSec - secsIntoDay) * 1000 - ms;
  }
  // closed / weekend -> wait for next weekday open
  const daysAhead    = day === 6 ? 2 : 1;
  const midnight     = new Date(ist);
  midnight.setHours(0, 0, 0, 0);
  const msToMidnight = midnight.getTime() + 24 * 3_600_000 - ist.getTime();
  return Math.max(0, msToMidnight + (daysAhead - 1) * 24 * 3_600_000 + openSec * 1000);
}

function fmtDuration(ms: number): string {
  if (ms <= 0) return '< 1m';
  const h = Math.floor(ms / 3_600_000);
  const m = Math.floor((ms % 3_600_000) / 60_000);
  return h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${m}m`;
}

// -- Hook ---------------------------------------------------------------------

interface Options {
  intervalMs?:   number;
  holidays?:     string[];
  onTick:        () => void | Promise<void>;
  fetchOnMount?: boolean;
}

export interface MarketPollingResult {
  isMarketOpen:   boolean;
  nextEventMs:    number;
  nextEventLabel: string;
}

export function useMarketPolling({
  intervalMs   = 90_000,
  holidays     = [],
  onTick,
  fetchOnMount = true,
}: Options): MarketPollingResult {
  const [open,        setOpen]        = useState(() => isNSEOpen(holidays));
  const [nextEventMs, setNextEventMs] = useState(() => msUntilNextEvent());
  const tickRef   = useRef(onTick);
  const pollTimer = useRef<ReturnType<typeof setInterval> | null>(null);
  const wakeTimer = useRef<ReturnType<typeof setTimeout>  | null>(null);
  tickRef.current = onTick;

  const clearTimers = useCallback(() => {
    if (pollTimer.current) { clearInterval(pollTimer.current); pollTimer.current = null; }
    if (wakeTimer.current) { clearTimeout(wakeTimer.current);  wakeTimer.current = null; }
  }, []);

  const scheduleWake = useCallback(() => {
    const delay = msUntilNextEvent();
    setNextEventMs(delay);
    wakeTimer.current = setTimeout(() => {
      const nowOpen = isNSEOpen(holidays);
      setOpen(nowOpen);
      if (nowOpen) {
        void tickRef.current();
        pollTimer.current = setInterval(() => void tickRef.current(), intervalMs);
      } else {
        void tickRef.current();
        if (pollTimer.current) { clearInterval(pollTimer.current); pollTimer.current = null; }
      }
      scheduleWake();
    }, delay);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const marketOpen = isNSEOpen(holidays);
    setOpen(marketOpen);
    if (fetchOnMount) void tickRef.current();
    if (marketOpen) pollTimer.current = setInterval(() => void tickRef.current(), intervalMs);
    scheduleWake();
    const labelTimer = setInterval(() => setNextEventMs(msUntilNextEvent()), 60_000);
    return () => { clearTimers(); clearInterval(labelTimer); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
    isMarketOpen:   open,
    nextEventMs,
    nextEventLabel: open
      ? `Closes in ${fmtDuration(nextEventMs)}`
      : `Opens in  ${fmtDuration(nextEventMs)}`,
  };
}