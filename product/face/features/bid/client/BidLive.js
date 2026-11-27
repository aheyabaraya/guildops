"use client";

import { useEffect, useState } from "react";

export function remainingLabel(closesAt) {
  if (!closesAt) return "—";
  const ms = new Date(closesAt).getTime() - Date.now();
  if (Number.isNaN(ms) || ms <= 0) return "마감했어요.";
  const hours = Math.floor(ms / 3600000);
  const minutes = Math.floor((ms % 3600000) / 60000);
  return `${hours}시간 ${minutes}분 남았어요.`;
}

export function BidLive({ guild, auctionId, initial, compact, className }) {
  const [live, setLive] = useState(initial || {});
  const [error, setError] = useState(false);
  useEffect(() => {
    if (live.status === "closed" || live.closed) return undefined;
    async function tick() {
      if (typeof document !== "undefined" && document.visibilityState !== "visible") return;
      const query = typeof window !== "undefined" ? window.location.search : "";
      try {
        const res = await fetch(`/g/${guild}/auctions/${auctionId}/live${query}`, { cache: "no-store" });
        if (res.ok) {
          const body = await res.json();
          setLive(body);
          setError(false);
        } else {
          setError(true);
        }
      } catch {
        setError(true);
      }
    }
    const timer = setInterval(tick, 10000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [guild, auctionId, live.status, live.closed]);
  const closed = live.status === "closed" || live.closed;
  const mine = live.my_bid || live.myBid;
  const text = closed ? "마감했어요." : remainingLabel(live.closes_at || live.closesAt);
  if (compact) {
    return <p className={className || "sub"}>{text}</p>;
  }
  return (
    <div className="bid-live">
      <p className="sub">{text}</p>
      {mine ? <p className="sub">{`내 입찰 ${mine.min}–${mine.max}`}</p> : null}
      {error ? <p className="sub">지금 마감 시각을 다시 못 읽었어요.</p> : null}
    </div>
  );
}
