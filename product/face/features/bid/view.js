import { PageHeader } from "../../components/ui/PageHeader";
import { DECIDED_BY_KO } from "../../lib/bids/rules";
import { listedLoot, ruleBadgeLabel } from "../../lib/bids/auto-open";
import styles from "../../components/BidArea.module.css";
import { BidLive } from "./client/BidLive";

const HOWTO_LINES = [
  "최대값이 가장 높은 사람이 사요. 값은 2등보다 한 단위 위까지만 내요.",
  "같으면 공개 추첨해요. 기록은 모두 볼 수 있어요.",
  "마감 전에는 남의 입찰이 안 보여요.",
];

function startOf(row) {
  const raw = row?.saleMinor ?? row?.sale_minor ?? "";
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? String(n) : "0";
}

export function BidView({ guild, role, state, auctions, loot, characterId, raidImages = [] }) {
  const operator = role === "operator";
  const pending = listedLoot(loot, auctions);
  return (
    <section className={styles.wrap} id="bid-area">
      <PageHeader title="입찰">
        <details className={styles.fold} id="bid-howto">
          <summary>입찰 방법</summary>
          {HOWTO_LINES.map((line) => (
            <p key={line} className={styles.howtoLine}>
              {line}
            </p>
          ))}
        </details>
      </PageHeader>
      {operator && pending.length ? (
        <section className={styles.card} id="listed-items">
          <h2>올라온 아이템</h2>
          <ul className={styles.list}>
            {pending.map((row) => (
              <li className={styles.listedRow} id={`listed-${row.id}`} key={row.id}>
                <span>{`${row.itemName} · ${row.grade || "등급 없음"}`}</span>
                <form data-refusal-form method="post" action={`/g/${guild}/auctions`}>
                  <input type="hidden" name="role" value={role} />
                  <input type="hidden" name="action" value="open" />
                  <input type="hidden" name="period" value={state.period || "7d"} />
                  <input type="hidden" name="event_id" value={row.eventId || "e-open"} />
                  <input type="hidden" name="loot_id" value={row.id} />
                  <input type="hidden" name="item" value={row.itemName || ""} />
                  <input type="hidden" name="category" value={row.category || ""} />
                  <input type="hidden" name="qty" value={row.quantity == null ? "1" : String(row.quantity)} />
                  <input type="hidden" name="start_minor" value={startOf(row)} />
                  <button className="btn" type="submit">
                    경매 열기
                  </button>
                </form>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {operator ? (
        <details className={styles.fold} id="auction-open-manual">
          <summary>직접 아이템 적기</summary>
          <form data-refusal-form className={styles.card} id="auction-open" method="post" action={`/g/${guild}/auctions`}>
            <input type="hidden" name="role" value={role} />
            <input type="hidden" name="action" value="open" />
            <input type="hidden" name="period" value={state.period || "7d"} />
            <h2>입찰을 열어요</h2>
            <div className={styles.fold375}>
              <label>
                아이템
                <input type="text" name="item" defaultValue={pending[0]?.itemName || ""} />
              </label>
              <label>
                종류
                <input type="text" name="category" defaultValue={pending[0]?.category || ""} />
              </label>
              <label>
                개수
                <input type="number" name="qty" defaultValue="1" min="1" />
              </label>
              <label>
                시작가
                <input type="number" name="start_minor" defaultValue={pending[0] ? startOf(pending[0]) : "2000"} min="0" />
              </label>
            </div>
            <input type="hidden" name="event_id" value={pending[0]?.eventId || "e-open"} />
            <input type="hidden" name="loot_id" value={pending[0]?.id || ""} />
            <button className="btn" type="submit">
              입찰을 열어요
            </button>
          </form>
        </details>
      ) : null}
      <div className={styles.list}>
        {auctions.length ? (
          auctions.map((auction) => {
            const closed = Boolean(auction.closedAt) || auction.status === "closed";
            const start = Number(auction.startMinor) || 0;
            const mine = auction.myBid;
            const badge = ruleBadgeLabel(auction.rule);
            const firstOpen = auctions.find((row) => row.status === "open" && !(row.closedAt || row.status === "closed"));
            return (
              <article
                className={styles.card}
                key={auction.id}
                id={`auction-${auction.id}`}
                data-bid-state={closed ? "closed" : "open"}
              >
                <div className={styles.head}>
                  <div className={styles.headLeft}>
                    <div className={styles.titleRow}>
                      {auction.grade ? <span className={styles.badge}>{auction.grade}</span> : null}
                      <h2>{auction.item}</h2>
                    </div>
                    <p className={styles.kind}>{auction.category || "—"}</p>
                  </div>
                  {auction.photoId ? (
                    <img className="item-photo" src={`/g/${guild}/images/${auction.photoId}`} alt="아이템 사진" width={56} height={56} loading="lazy" />
                  ) : null}
                  <div className={styles.headRight}>
                    {badge ? (
                      <span className={styles.badge} data-rule-badge={auction.rule}>
                        {badge}
                      </span>
                    ) : null}
                    {!closed ? (
                      <BidLive
                        compact
                        className={styles.remain}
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
                    ) : null}
                    <p className={styles.price}>{`시작가 ${auction.startMinor}`}</p>
                  </div>
                </div>
                {!closed ? (
                  <>
                    {mine ? <p className="sub">{`내 입찰 ${mine.min}–${mine.max}`}</p> : null}
                    <form
                      data-refusal-form
                      id={auction.id === "a-open" || !auctions.some((row) => row.id === "a-open") ? "bid-form" : undefined}
                      method="post"
                      action={`/g/${guild}/bids`}
                    >
                      <input type="hidden" name="role" value={role} />
                      <input type="hidden" name="action" value="place" />
                      <input type="hidden" name="auction_id" value={auction.id} />
                      <input type="hidden" name="character_id" value={characterId} />
                      <input type="hidden" name="period" value={state.period || "7d"} />
                      <div className={`${styles.fold375} ${styles.bidRow}`}>
                        <label>
                          최솟값
                          <input
                            type="number"
                            name="min_minor"
                            defaultValue={mine?.min || auction.startMinor}
                            min="0"
                          />
                        </label>
                        <label>
                          최댓값
                          <input
                            type="number"
                            name="max_minor"
                            defaultValue={mine?.max || auction.startMinor}
                            min={start}
                          />
                        </label>
                        <button className="btn" type="submit">
                          입찰해요
                        </button>
                      </div>
                    </form>
                    {mine ? (
                      <form data-refusal-form method="post" action={`/g/${guild}/bids`}>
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
                {operator && !auction.photoId && raidImages.length ? (
                  <form data-refusal-form method="post" action={`/g/${guild}/auctions`} className="attach-photo">
                    <input type="hidden" name="role" value={role} />
                    <input type="hidden" name="action" value="attach_photo" />
                    <input type="hidden" name="auction_id" value={auction.id} />
                    <label>
                      사진 고르기
                      <select name="image_id" defaultValue={raidImages[0].id}>
                        {raidImages.map((image) => (
                          <option key={image.id} value={image.id}>
                            {image.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button className="btn" type="submit">
                      사진을 붙여요
                    </button>
                  </form>
                ) : null}
                {operator && !closed ? (
                  <details className={styles.fold}>
                    <summary>마감·연장</summary>
                    <div className={styles.fold375}>
                      <form data-refusal-form
                        id={auction.id === firstOpen?.id ? "auction-close" : undefined}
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
                      <form data-refusal-form method="post" action={`/g/${guild}/auctions`}>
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
                  </details>
                ) : null}
                {operator && closed
                  ? auction.results
                      .filter((row) => !row.cancelled)
                      .map((row) => (
                        <form data-refusal-form key={`cancel-${row.id}`} method="post" action={`/g/${guild}/auctions`}>
                          <input type="hidden" name="role" value={role} />
                          <input type="hidden" name="action" value="cancel" />
                          <input type="hidden" name="result_id" value={row.id} />
                          <label>
                            사유 (선택)
                            <input type="text" name="reason" maxLength={200} placeholder="비워 둬도 돼요" />
                          </label>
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
