import axios from 'axios';
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Stock } from './types';
import { useMarketPolling } from './Usemarketpolling';

/* ═══════════════════════════════════════════════════════════════════════════
   7. HOOKS
   ═══════════════════════════════════════════════════════════════════════════ */

export function useCooldownTimer(stock: Stock) {
  const [secondsLeft, setSecondsLeft] = useState(stock.secondsRemaining);

  useEffect(() => { setSecondsLeft(stock.secondsRemaining); }, [stock.id, stock.secondsRemaining]);

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const id = setInterval(() => setSecondsLeft(s => Math.max(0, s - 1)), 1000);
    return () => clearInterval(id);
  }, [secondsLeft]);

  const canFire = secondsLeft <= 0;
  const label   = canFire
    ? null
    : `${String(Math.floor(secondsLeft / 60)).padStart(2, '0')}:${String(secondsLeft % 60).padStart(2, '0')}`;

  return { canFire, label };
}

/** Manages portfolio fetch + market status fetch, returning to parent. */
export function usePortfolio(authed: boolean, userEmail: string, selectedStockId: number | null) {
  const [portfolio,     setPortfolio]     = useState<Stock[]>([]);
  const [marketIndices, setMarketIndices] = useState<any[]>([]);

  const fetchMarket = useCallback(async () => {
    try { setMarketIndices((await axios.get('/api/market-status')).data); } catch { /* noop */ }
  }, []);

  const fetchPortfolio = useCallback(async (email: string) => {
    try { setPortfolio((await axios.get(`/api/portfolio/${email}`)).data); }
    catch { /* noop */ }
  }, []);

  const { isMarketOpen, nextEventLabel } = useMarketPolling({
    intervalMs:   90_000,
    fetchOnMount: true,
    onTick: async () => {
      if (!authed || !userEmail) return;
      await Promise.all([fetchMarket(), fetchPortfolio(userEmail)]);
    },
  });

  useEffect(() => {
    if (authed && userEmail) {
      fetchMarket();
      fetchPortfolio(userEmail);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed, userEmail]);

  // Keep selectedStock in sync after portfolio refresh
  const selectedStock = useMemo(
    () => (selectedStockId ? portfolio.find(s => s.id === selectedStockId) ?? null : null),
    [portfolio, selectedStockId],
  );

  return { portfolio, setPortfolio, marketIndices, isMarketOpen, nextEventLabel, fetchPortfolio, selectedStock };
}
