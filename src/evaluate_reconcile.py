"""Đo bộ đối soát trên đơn hàng mô phỏng, và so với 2 cách shop hay làm.

Chạy: python -m src.evaluate_reconcile  -> ghi reports/reconcile_eval.md

Ba cách được so:
1. "Tin ảnh bill": xem số tiền trên bill khách gửi, đủ tiền là giao hàng.
2. "Thấy đúng số tiền là giao": mở app ngân hàng, thấy có tiền về đúng số tiền của đơn là giao
   (ghép giao dịch với đơn CŨ NHẤT chưa trả có cùng số tiền, không nhìn nội dung).
3. FakeBill v2: chỉ giao khi tiền về có đúng mã đơn và đủ tiền; còn lại vào hàng chờ kiểm tra tay.

Lỗi nặng nhất là GIAO NHẦM: giao hàng cho đơn mà khách chưa trả đủ.
"""

import random
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from src.ledger import Ledger
from src.reconcile import MANUAL
from src.simulate_orders import BEHAVIORS, Case, pick_price, simulate_case

N_ORDERS = 1000
SEEDS = [0, 1, 2]
START = datetime(2026, 12, 19, 8, 0)


def build_cases(ledger: Ledger, seed: int, n_orders: int = N_ORDERS) -> list[Case]:
    rng = random.Random(seed)
    cases = []
    for index in range(n_orders):
        created = START + timedelta(minutes=index)
        amount = pick_price(rng)
        code = ledger.create_order(amount, rng=rng, now=created)
        cases.append(simulate_case(code, amount, rng, created, index))
    return cases


def all_notifications(cases: list[Case]) -> list:
    """Mọi thông báo của mọi đơn, theo thứ tự thời gian (như ngân hàng gửi tới thật)."""
    return sorted((tx for case in cases for tx in case.notifications), key=lambda tx: tx.time)


def run_fakebill(ledger: Ledger, cases: list[Case]) -> dict:
    """Chạy FakeBill v2. Trả về số liệu theo từng đơn."""
    manual_hits = manual_first = manual_total = 0
    first_by_behavior: dict[str, list[int]] = {}       # kiểu khách -> [số lần gợi ý đầu đúng, tổng]
    case_of_tx = {tx.id: case for case in cases for tx in case.notifications}
    for tx in all_notifications(cases):
        result = ledger.record(tx)
        if result.kind == MANUAL:
            case = case_of_tx[tx.id]
            first_ok = bool(result.suggestions) and result.suggestions[0] == case.order_code
            manual_total += 1
            manual_hits += case.order_code in result.suggestions
            manual_first += first_ok
            counts = first_by_behavior.setdefault(case.behavior, [0, 0])
            counts[0] += first_ok
            counts[1] += 1
    shipped = {o.code: o.can_ship for o in ledger.orders()}
    paid = {o.code: o.paid for o in ledger.orders()}
    return {
        "shipped": shipped,
        "over_counted": sum(paid[c.order_code] > c.really_paid for c in cases),
        "manual_total": manual_total,
        "manual_hits": manual_hits,
        "manual_first": manual_first,
        "first_by_behavior": first_by_behavior,
    }


def run_amount_only(cases: list[Case]) -> dict[str, bool]:
    """Cách "thấy đúng số tiền là giao": mỗi tiền về ghép với đơn cũ nhất chưa giao có cùng số tiền."""
    waiting = {case.order_code: case.amount for case in cases}   # đơn chưa giao, theo thứ tự tạo
    shipped = dict.fromkeys(waiting, False)
    for tx in all_notifications(cases):
        if tx.amount <= 0:
            continue
        code = next((c for c, amount in waiting.items() if amount == tx.amount), None)
        if code is not None:
            shipped[code] = True
            del waiting[code]
    return shipped


def receipt_amount(case: Case) -> int:
    """Số tiền ghi trên (các) bill khách gửi."""
    return case.amount if case.behavior == "bill giả, không chuyển" else case.really_paid


def summarize(cases: list[Case], shipped: dict[str, bool]) -> dict:
    wrong = [c for c in cases if shipped[c.order_code] and not c.should_ship]
    paid_cases = [c for c in cases if c.should_ship]
    auto_ok = [c for c in paid_cases if shipped[c.order_code]]
    return {"wrong_ship": len(wrong), "auto_ok": len(auto_ok), "paid_cases": len(paid_cases),
            "wrong_behaviors": Counter(c.behavior for c in wrong)}


def evaluate(seed: int, n_orders: int = N_ORDERS) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger(Path(folder) / "sim.db")
        cases = build_cases(ledger, seed, n_orders)
        fakebill = run_fakebill(ledger, cases)
    # Shop có nhìn số tiền trên bill: bill thật cho thấy số tiền khách thật sự chuyển, bill giả thì ghi đủ
    trust_receipt = {c.order_code: c.sent_receipt and receipt_amount(c) >= c.amount for c in cases}
    not_auto = Counter(c.behavior for c in cases if c.should_ship and not fakebill["shipped"][c.order_code])
    return {
        "cases": cases,
        "receipt": summarize(cases, trust_receipt),
        "amount": summarize(cases, run_amount_only(cases)),
        "fakebill": summarize(cases, fakebill["shipped"]),
        "fakebill_raw": fakebill,
        "not_auto": not_auto,
    }


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def write_report(results: dict[int, dict]) -> Path:
    lines = ["# Đối soát trên đơn hàng mô phỏng", "",
             f"{N_ORDERS} đơn mỗi lần chạy, {len(SEEDS)} lần chạy (seed {', '.join(map(str, SEEDS))}).",
             "Seed 0 là bộ **dev** (đã nhìn kết quả khi sửa cách xếp gợi ý); seed 1, 2 là bộ **test**.",
             "Tỉ lệ các kiểu khách là **giả định**, xem `src/simulate_orders.py`.",
             "Mô phỏng kiểm tra code làm đúng quy tắc trong mọi ca khó và so các cách làm;",
             "nó không cho biết tỉ lệ ngoài đời.", "",
             "Ba cách: **Tin ảnh bill** (xem số tiền trên bill, đủ là giao);",
             "**Thấy đúng số tiền là giao** (tiền về đúng số tiền thì ghép với đơn cũ nhất chưa giao,",
             "không đọc nội dung); **FakeBill v2**.", "",
             "## Giao nhầm (giao hàng khi khách chưa trả đủ)", "",
             "| Cách làm | " + " | ".join(f"seed {s}" for s in SEEDS) + " |",
             "| --- | " + " | ".join("---:" for _ in SEEDS) + " |"]
    for key, name in [("receipt", "Tin ảnh bill"), ("amount", "Thấy đúng số tiền là giao"),
                      ("fakebill", "FakeBill v2")]:
        lines.append(f"| {name} | " + " | ".join(str(results[s][key]["wrong_ship"]) for s in SEEDS) + " |")

    first = results[SEEDS[0]]
    lines += ["", f"### Giao nhầm theo kiểu khách (seed {SEEDS[0]})", "",
              "| Kiểu khách | Tin ảnh bill | Thấy đúng số tiền | FakeBill v2 |",
              "| --- | ---: | ---: | ---: |"]
    for behavior, _ in BEHAVIORS:
        counts = [first[k]["wrong_behaviors"].get(behavior, 0) for k in ("receipt", "amount", "fakebill")]
        if any(counts):
            lines.append(f"| {behavior} | " + " | ".join(map(str, counts)) + " |")

    lines += ["", "## Đơn khách đã trả đủ: bao nhiêu được tự xác nhận", "",
              "| Seed | Đơn đã trả đủ | FakeBill tự xác nhận | Phải kiểm tra tay | Gợi ý có đơn đúng | "
              "Đơn đúng là gợi ý đầu | Tiền bị cộng trùng |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for s in SEEDS:
        fb, raw = results[s]["fakebill"], results[s]["fakebill_raw"]
        hits = percent(raw["manual_hits"], raw["manual_total"])
        first_ok = percent(raw["manual_first"], raw["manual_total"])
        lines.append(f"| {s} | {fb['paid_cases']} | {percent(fb['auto_ok'], fb['paid_cases'])} | "
                     f"{raw['manual_total']} giao dịch | {hits} | {first_ok} | {raw['over_counted']} |")

    lines += ["", f"### Vì sao không tự xác nhận được (seed {SEEDS[0]})", "",
              "| Kiểu khách | Số đơn |", "| --- | ---: |"]
    lines += [f"| {b} | {n} |" for b, n in first["not_auto"].most_common()]
    lines += ["", "Các đơn này KHÔNG bị giao nhầm: tiền nằm trong hàng chờ,",
              "chủ shop xem gợi ý rồi gán bằng tay.",
              "", f"### Gợi ý đầu tiên có đúng đơn không, theo kiểu khách (seed {SEEDS[0]})", "",
              "| Kiểu khách | Gợi ý đầu đúng | Số giao dịch |", "| --- | ---: | ---: |"]
    for behavior, (ok, total) in sorted(first["fakebill_raw"]["first_by_behavior"].items()):
        lines.append(f"| {behavior} | {percent(ok, total)} | {total} |")
    lines.append("")

    path = Path("reports/reconcile_eval.md")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main() -> None:
    results = {seed: evaluate(seed) for seed in SEEDS}
    for seed, r in results.items():
        print(f"seed {seed}: giao nhầm bill={r['receipt']['wrong_ship']} so_tien={r['amount']['wrong_ship']} "
              f"fakebill={r['fakebill']['wrong_ship']}; tự xác nhận "
              f"{percent(r['fakebill']['auto_ok'], r['fakebill']['paid_cases'])}")
    print(f"Đã ghi {write_report(results)}")


if __name__ == "__main__":
    main()
