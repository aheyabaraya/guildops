import { PageHeader } from "../../components/ui/PageHeader";
import { closedSummary } from "../../lib/bids/closed-card";
import { drawVerification } from "../../lib/bids/draw-record";
import { listedLoot, ruleBadgeLabel } from "../../lib/bids/auto-open";
import { bidEligibilityOf, bidRuleText } from "../../lib/bids/eligibility";
import styles from "../../components/BidArea.module.css";
import { BidLive } from "./client/BidLive";

const HOWTO_LINES = [
  "최대값이 가장 높은 사람이 사요. 값은 2등보다 한 단위 위까지만 내요.",
  "같으면 공개 추첨해요. 기록은 모두 볼 수 있어요.",
  "마감 전에는 남의 입찰이 안 보여요.",
  "낙찰가는 낙찰자의 길드 은행 잔액에서 빠져요. 전투력 우선 아이템도 같아요. 잔액이 모자라면 다음 순위로 넘어가요.",
];

function startOf(row) {
  const raw = row?.saleMinor ?? row?.sale_minor ?? "";
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? String(n) : "0";
}

// Public draw record. Rendered only for closed auctions: drawVerification returns null while open,
// so neither the seed nor its hash is ever in the HTML before the close.
function DrawRecord({ auction }) {
  const record = drawVerification(auction);
  if (!record || (!record.seed && !record.seedHash)) return null;
  return (
    <div className={styles.draw} id="draw-block" data-drawn={record.drawn ? "yes" : "no"}>
      <p>{record.drawn ? "공개 추첨 기록" : "추첨 기록 · 이 경매는 추첨 없이 정해졌어요"}</p>
      <p>{`경매 번호 ${record.auctionId}`}</p>
      {record.seedHash ? <p>{`시드 해시 ${record.seedHash}`}</p> : null}
      {record.seed ? <p>{`시드 ${record.seed}`}</p> : null}
      {record.hashOk === true ? <p data-hash-check="ok">시드의 SHA-256이 마감 때 기록한 해시와 같아요.</p> : null}
      {record.hashOk === false ? <p data-hash-check="bad">시드의 SHA-256이 기록한 해시와 달라요. 총무에게 알려 주세요.</p> : null}
      {record.drawn ? (
        <details className={styles.fold} id="draw-recompute">
          <summary>직접 다시 계산해요</summary>
          {record.recipe.map((line) => (
            <p key={line} className={styles.howtoLine}>
              {line}
            </p>
          ))}
          {record.candidates ? (
            <p data-draw-index={record.index}>
              {`이 경매: 후보 ${record.candidates.length}명 · 순번 ${record.index} → ${record.picked.join(", ")}`}
            </p>
          ) : (
            <p className="sub">공개 입찰만으로는 후보를 다시 만들 수 없는 추첨이에요(전투력·클래스 우선 규칙 등). 위 세 줄 방법은 같아요.</p>
          )}
        </details>
      ) : null}
    </div>
  );
}

// The result of a closed auction. Every line comes from closedSummary (tested): names instead of ids, why a
// bidder was left out (no combat power at a 전투력 우선 item, B11 balance), and the reason nobody won.
function ClosedResult({ auction }) {
  const summary = closedSummary(auction);
  return (
    <div id={`auction-result-${auction.id}`} data-result={summary.outcome}>
      <h2>입찰 공개</h2>
      {summary.bids.length ? (
        summary.bids.map((bid) => (
          <div key={bid.key} data-bidder={bid.characterId}>
            <p className="sub">{bid.line}</p>
            {bid.reasons.map((reason) => (
              <p key={reason.code} className="sub" data-excluded={reason.code}>
                {reason.text}
              </p>
            ))}
          </div>
        ))
      ) : (
        <p className="sub">공개된 입찰이 없어요.</p>
      )}
      <h2>낙찰</h2>
      {summary.results.map((row) => (
        <p key={row.key} className="sub" data-decided-by={row.decidedBy}>
          {row.line}
        </p>
      ))}
      {summary.notes.map((note) => (
        <p key={note} className="sub" data-result-note>
          {note}
        </p>
      ))}
    </div>
  );
}

export function BidView({ guild, role, state, auctions, loot, characterId, bidEligibility = "participants", raidImages = [] }) {
  const operator = role === "operator";
  const eligibility = bidEligibilityOf(bidEligibility);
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
                  <input type="hidden" name="event_id" value={row.eventId || ""} />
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
        <details className={`${styles.fold} ${styles.manual}`} id="auction-open-manual" open>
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
            <input type="hidden" name="event_id" value={pending[0]?.eventId || ""} />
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
                  <div className={styles.openOnly}>
                    <p className="sub" data-bid-rule={eligibility}>
                      {bidRuleText(eligibility)}
                    </p>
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
                  </div>
                ) : (
                  <div>
                    <ClosedResult auction={auction} />
                    <DrawRecord auction={auction} />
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
                  <details className={`${styles.fold} ${styles.openOnly}`} data-open-controls>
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
