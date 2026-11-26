import { PageHeader } from "../../components/ui/PageHeader";
import { DECIDED_BY_KO } from "../../lib/bids/rules";
import styles from "../../components/BidArea.module.css";
import { BidLive } from "./client/BidLive";

function ruleLines(rule, ruleClasses) {
  if (rule === "combat_power") {
    return "입찰한 사람 중 전투력이 가장 높은 사람이 시작가에 가져가요.";
  }
  if (rule === "class") {
    const names = (ruleClasses || []).join("·") || "클래스";
    return `${names} 입찰이 있으면 그 사람들끼리만 겨뤄요.`;
  }
  return "최대값이 가장 높은 사람이 사요. 값은 2등보다 한 단위 위까지만 내요.";
}

function closeText(closesAt) {
  if (!closesAt) return "마감 시간이 아직 없어요.";
  const text = String(closesAt).replace("T", " ");
  const cut = text.search(/[.]/);
  return `마감 ${cut > 0 ? text.slice(0, cut) : text.slice(0, 19)}`;
}

export function BidView({ guild, role, state, auctions, loot, characterId }) {
  const operator = role === "operator";
  return (
    <section className={styles.wrap} id="bid-area">
      <PageHeader title="입찰" description="마감 전에는 남의 입찰이 안 보여요. 같으면 공개 추첨해요. 기록은 모두 볼 수 있어요." />
      {operator ? (
        <form className={styles.card} id="auction-open" method="post" action={`/g/${guild}/auctions`}>
          <input type="hidden" name="role" value={role} />
          <input type="hidden" name="action" value="open" />
          <input type="hidden" name="period" value={state.period || "7d"} />
          <h2>입찰을 열어요</h2>
          <div className={styles.fold375}>
            <label>
              아이템
              <input type="text" name="item" defaultValue={loot[0]?.itemName || ""} />
            </label>
            <label>
              종류
              <input type="text" name="category" defaultValue={loot[0]?.category || ""} />
            </label>
            <label>
              개수
              <input type="number" name="qty" defaultValue="1" min="1" />
            </label>
            <label>
              시작가
              <input type="number" name="start_minor" defaultValue="2000" min="0" />
            </label>
          </div>
          <input type="hidden" name="event_id" value={loot[0]?.eventId || "e-open"} />
          <input type="hidden" name="loot_id" value={loot[0]?.id || ""} />
          {loot.length ? (
            <ul className={styles.list}>
              {loot.map((row) => (
                <li key={row.id}>{`${row.itemName} · ${row.grade || "등급 없음"}`}</li>
              ))}
            </ul>
          ) : null}
          <button className="btn" type="submit">
            입찰을 열어요
          </button>
        </form>
      ) : null}
      <div className={styles.list}>
        {auctions.length ? (
          auctions.map((auction) => {
            const closed = Boolean(auction.closedAt) || auction.status === "closed";
            const start = Number(auction.startMinor) || 0;
            const mine = auction.myBid;
            return (
              <article
                className={styles.card}
                key={auction.id}
                id={`auction-${auction.id}`}
                data-bid-state={closed ? "closed" : "open"}
              >
                <h2>
                  {auction.item} {auction.grade ? <span className={styles.badge}>{auction.grade}</span> : null}
                </h2>
                <dl className={styles.meta}>
                  <div>
                    <dt>등급</dt>
                    <dd>{auction.grade || "등급 없음"}</dd>
                  </div>
                  <div>
                    <dt>시작가</dt>
                    <dd>{auction.startMinor}</dd>
                  </div>
                  <div>
                    <dt>마감</dt>
                    <dd>{closeText(auction.closesAt)}</dd>
                  </div>
                  <div>
                    <dt>자격</dt>
                    <dd>이 보탐에 참석한 사람만 입찰할 수 있어요.</dd>
                  </div>
                  <div>
                    <dt>우선 규칙</dt>
                    <dd>{ruleLines(auction.rule, auction.ruleClasses)}</dd>
                  </div>
                </dl>
                <p className="sub">{`시작가 ${auction.startMinor} · 입찰 ${auction.bidCount}건`}</p>
                <BidLive
                  guild={guild}
                  auctionId={auction.id}
                  initial={{
                    status: auction.status,
                    closed,
                    closes_at: auction.closesAt,
                    bid_count: auction.bidCount,
                    my_bid: auction.myBid,
                  }}
                />
                <p className={styles.rule}>{ruleLines(auction.rule, auction.ruleClasses)}</p>
                <p className={styles.rule}>같으면 공개 추첨해요. 기록은 모두 볼 수 있어요.</p>
                <p className={styles.rule}>마감 전에는 남의 입찰이 안 보여요.</p>
                {!closed ? (
                  <>
                    <form
                      id={auction.id === "a-open" || !auctions.some((row) => row.id === "a-open") ? "bid-form" : undefined}
                      method="post"
                      action={`/g/${guild}/bids`}
                    >
                      <input type="hidden" name="role" value={role} />
                      <input type="hidden" name="action" value="place" />
                      <input type="hidden" name="auction_id" value={auction.id} />
                      <input type="hidden" name="character_id" value={characterId} />
                      <input type="hidden" name="period" value={state.period || "7d"} />
                      <div className={styles.fold375}>
                        <label>
                          이 값 아래로는 안 사요
                          <input
                            type="number"
                            name="min_minor"
                            defaultValue={mine?.min || auction.startMinor}
                            min="0"
                          />
                        </label>
                        <label>
                          여기까지 쓸게요
                          <input
                            type="number"
                            name="max_minor"
                            defaultValue={mine?.max || auction.startMinor}
                            min={start}
                          />
                        </label>
                      </div>
                      <p className={styles.hint}>
                        {`최댓값은 시작가 ${auction.startMinor} 이상이어야 해요. 최솟값이 더 크면 넣을 수 없어요. 시작가보다 낮은 최솟값은 시작가로 올려요.`}
                      </p>
                      {mine ? <p className={styles.hint}>이미 넣은 값은 이 칸에서 고쳐요.</p> : null}
                      <button className="btn" type="submit">
                        입찰해요
                      </button>
                    </form>
                    {mine ? (
                      <form method="post" action={`/g/${guild}/bids`}>
                        <input type="hidden" name="role" value={role} />
                        <input type="hidden" name="action" value="withdraw" />
                        <input type="hidden" name="auction_id" value={auction.id} />
                        <input type="hidden" name="character_id" value={characterId} />
                        <input type="hidden" name="period" value={state.period || "7d"} />
                        <button className="btn ghost" type="submit">
                          입찰을 철회해요
                        </button>
                      </form>
                    ) : null}
                  </>
                ) : (
                  <div>
                    <h2>입찰 공개</h2>
                    {auction.bids.length ? (
                      auction.bids.map((bid) => (
                        <p key={bid.characterId} className="sub">{`${bid.characterId} · ${bid.min}–${bid.max}`}</p>
                      ))
                    ) : (
                      <p className="sub">공개된 입찰이 없어요.</p>
                    )}
                    <h2>낙찰</h2>
                    {auction.results.map((row) => (
                      <p key={`${row.id}-${row.rank}`} className="sub">
                        {`${row.characterId || "미거래"} · ${row.price ?? "—"} · ${DECIDED_BY_KO[row.decidedBy] || row.decidedBy}`}
                        {row.cancelled ? " · 취소됨" : ""}
                      </p>
                    ))}
                    {auction.draw ? (
                      <div className={styles.draw} id="draw-block">
                        <p>공개 추첨 기록</p>
                        <p>{`시드 해시 ${auction.draw.seedCommit || auction.seedHash}`}</p>
                        <p>{`시드 ${auction.draw.seedReveal || auction.seed}`}</p>
                      </div>
                    ) : auction.seedHash ? (
                      <div className={styles.draw}>
                        <p>{`시드 해시 ${auction.seedHash}`}</p>
                        {auction.seed ? <p>{`시드 ${auction.seed}`}</p> : null}
                      </div>
                    ) : null}
                  </div>
                )}
                {operator && !closed ? (
                  <div className={styles.fold375}>
                    <form
                      id={auction.id === auctions.find((row) => row.status === "open")?.id ? "auction-close" : undefined}
                      method="post"
                      action={`/g/${guild}/auctions`}
                    >
                      <input type="hidden" name="role" value={role} />
                      <input type="hidden" name="action" value="close" />
                      <input type="hidden" name="auction_id" value={auction.id} />
                      <input type="hidden" name="period" value={state.period || "7d"} />
                      <button className="btn" type="submit">
                        마감해요
                      </button>
                    </form>
                    <form method="post" action={`/g/${guild}/auctions`}>
                      <input type="hidden" name="role" value={role} />
                      <input type="hidden" name="action" value="extend" />
                      <input type="hidden" name="auction_id" value={auction.id} />
                      <input type="hidden" name="hours" value="24" />
                      <input type="hidden" name="period" value={state.period || "7d"} />
                      <button className="btn" type="submit">
                        연장해요
                      </button>
                    </form>
                  </div>
                ) : null}
                {operator && closed
                  ? auction.results
                      .filter((row) => !row.cancelled)
                      .map((row) => (
                        <form key={`cancel-${row.id}`} method="post" action={`/g/${guild}/auctions`}>
                          <input type="hidden" name="role" value={role} />
                          <input type="hidden" name="action" value="cancel" />
                          <input type="hidden" name="result_id" value={row.id} />
                          <input type="hidden" name="reason" value="synthetic-cancel" />
                          <input type="hidden" name="period" value={state.period || "7d"} />
                          <button className="btn" type="submit">
                            낙찰을 정정해요
                          </button>
                        </form>
                      ))
                  : null}
              </article>
            );
          })
        ) : (
          <p className="sub">열린 입찰이 아직 없어요.</p>
        )}
      </div>
    </section>
  );
}
