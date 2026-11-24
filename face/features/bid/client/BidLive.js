"use client";

import { useEffect, useState } from "react";

function countdown(closesAt) {
  if (!closesAt) return "마감 시간이 아직 없어요.";
  const ms = new Date(closesAt).getTime() - Date.now();
  if (Number.isNaN(ms) || ms <= 0) return "마감했어요.";
  const hours = Math.floor(ms / 3600000);
  const minutes = Math.floor((ms % 3600000) / 60000);
  return `${hours}시간 ${minutes}분 남았어요.`;
}

export function BidLive({ guild, auctionId, initial }) {
  const [live, setLive] = useState(initial || {});
  useEffect(() => {
    if (live.status === "closed" || live.closed) return undefined;
    async function tick() {
      if (typeof document !== "undefined" && document.visibilityState !== "visible") return;
      const query = typeof window !== "undefined" ? window.location.search : "";
      const res = await fetch(`/g/${guild}/auctions/${auctionId}/live${query}`, { cache: "no-store" });
      if (res.ok) {
        const body = await res.json();
        setLive(body);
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
  return <p className="sub">{closed ? "마감했어요." : countdown(live.closes_at || live.closesAt)}</p>;
}
