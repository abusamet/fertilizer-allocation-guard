# SPDX-License-Identifier: MIT
"""Offline fertilizer allocation, stock and sale-price audit.

All policy numbers (price caps, per-bigha limits, per-farmer caps) come from
the operator's own CSV files and CLI flags. This tool ships no government
price list and makes no claim about what any official rate currently is.
"""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

CRITICAL = {
    "NEGATIVE_STOCK",
    "OVERPRICE",
    "DUPLICATE_SLIP",
    "OVER_LIFTED",
    "MISSING_PRICE_CAP",
}


def _num(value: str, default: float = 0.0) -> float:
    value = (value or "").strip().replace(",", "")
    if not value:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _parse_date(value: str) -> Optional[date]:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) <= 4:
        return "***" if digits else ""
    return digits[:3] + "***" + digits[-2:]


def normalize_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if digits.startswith("880") and len(digits) == 13:
        digits = "0" + digits[3:]
    return digits


@dataclass
class Allocation:
    dealer: str
    fertilizer: str
    allocated_kg: float
    lifted_kg: float
    opening_kg: float = 0.0
    damaged_kg: float = 0.0
    price_cap_per_kg: Optional[float] = None
    dealer_union: str = ""


@dataclass
class Sale:
    sale_id: str
    day: Optional[date]
    dealer: str
    fertilizer: str
    farmer: str
    phone: str
    union: str
    land_bigha: float
    kg: float
    price_per_kg: float
    slip_no: str


@dataclass
class Waiter:
    farmer: str
    phone: str
    union: str
    fertilizer: str
    kg_needed: float
    since: Optional[date]
    dealer: str = ""


@dataclass
class Flag:
    code: str
    subject: str
    detail: str
    amount: float = 0.0

    @property
    def critical(self) -> bool:
        return self.code in CRITICAL

    def as_dict(self) -> Dict[str, object]:
        return {
            "code": self.code,
            "subject": self.subject,
            "detail": self.detail,
            "amount": round(self.amount, 2),
            "critical": self.critical,
        }


@dataclass
class StockLine:
    dealer: str
    fertilizer: str
    allocated_kg: float
    lifted_kg: float
    unlifted_kg: float
    sold_kg: float
    stock_kg: float
    waitlist_kg: float

    def as_dict(self) -> Dict[str, object]:
        return {
            "dealer": self.dealer,
            "fertilizer": self.fertilizer,
            "allocated_kg": round(self.allocated_kg, 2),
            "lifted_kg": round(self.lifted_kg, 2),
            "unlifted_kg": round(self.unlifted_kg, 2),
            "sold_kg": round(self.sold_kg, 2),
            "stock_kg": round(self.stock_kg, 2),
            "waitlist_kg": round(self.waitlist_kg, 2),
        }


@dataclass
class Report:
    flags: List[Flag] = field(default_factory=list)
    stock: List[StockLine] = field(default_factory=list)
    allocation_plan: List[Dict[str, object]] = field(default_factory=list)
    total_overcharge_taka: float = 0.0
    total_unlifted_kg: float = 0.0
    total_sold_kg: float = 0.0
    sales_checked: int = 0

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.flags if f.critical)

    def as_dict(self) -> Dict[str, object]:
        return {
            "sales_checked": self.sales_checked,
            "total_sold_kg": round(self.total_sold_kg, 2),
            "total_unlifted_kg": round(self.total_unlifted_kg, 2),
            "total_overcharge_taka": round(self.total_overcharge_taka, 2),
            "critical_flags": self.critical_count,
            "flags": [f.as_dict() for f in self.flags],
            "stock": [s.as_dict() for s in self.stock],
            "allocation_plan": self.allocation_plan,
        }


def read_allocations(path: Path) -> List[Allocation]:
    rows: List[Allocation] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            cap_raw = (row.get("price_cap_per_kg") or "").strip()
            rows.append(
                Allocation(
                    dealer=(row.get("dealer") or "").strip(),
                    fertilizer=(row.get("fertilizer") or "").strip().upper(),
                    allocated_kg=_num(row.get("allocated_kg", "")),
                    lifted_kg=_num(row.get("lifted_kg", "")),
                    opening_kg=_num(row.get("opening_kg", "")),
                    damaged_kg=_num(row.get("damaged_kg", "")),
                    price_cap_per_kg=_num(cap_raw) if cap_raw else None,
                    dealer_union=(row.get("dealer_union") or "").strip(),
                )
            )
    return [r for r in rows if r.dealer and r.fertilizer]


def read_sales(path: Path) -> List[Sale]:
    rows: List[Sale] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            rows.append(
                Sale(
                    sale_id=(row.get("sale_id") or "").strip(),
                    day=_parse_date(row.get("date", "")),
                    dealer=(row.get("dealer") or "").strip(),
                    fertilizer=(row.get("fertilizer") or "").strip().upper(),
                    farmer=(row.get("farmer") or "").strip(),
                    phone=(row.get("phone") or "").strip(),
                    union=(row.get("union") or "").strip(),
                    land_bigha=_num(row.get("land_bigha", "")),
                    kg=_num(row.get("kg", "")),
                    price_per_kg=_num(row.get("price_per_kg", "")),
                    slip_no=(row.get("slip_no") or "").strip(),
                )
            )
    return [r for r in rows if r.dealer and r.fertilizer]


def read_waitlist(path: Path) -> List[Waiter]:
    rows: List[Waiter] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            rows.append(
                Waiter(
                    farmer=(row.get("farmer") or "").strip(),
                    phone=(row.get("phone") or "").strip(),
                    union=(row.get("union") or "").strip(),
                    fertilizer=(row.get("fertilizer") or "").strip().upper(),
                    kg_needed=_num(row.get("kg_needed", "")),
                    since=_parse_date(row.get("since", "")),
                    dealer=(row.get("dealer") or "").strip(),
                )
            )
    return [r for r in rows if r.fertilizer and r.kg_needed > 0]


def audit(
    allocations: Iterable[Allocation],
    sales: Iterable[Sale],
    waitlist: Iterable[Waiter] = (),
    *,
    max_kg_per_bigha: float = 0.0,
    max_kg_per_farmer: float = 0.0,
    held_stock_days: int = 3,
    today: Optional[date] = None,
) -> Report:
    """Run the audit. A limit of 0 disables that check."""
    today = today or date.today()
    allocs = list(allocations)
    sale_rows = list(sales)
    waiters = list(waitlist)
    report = Report(sales_checked=len(sale_rows))

    by_key: Dict[Tuple[str, str], Allocation] = {
        (a.dealer, a.fertilizer): a for a in allocs
    }
    sold: Dict[Tuple[str, str], float] = defaultdict(float)
    for s in sale_rows:
        sold[(s.dealer, s.fertilizer)] += s.kg
        report.total_sold_kg += s.kg

    wait_kg: Dict[Tuple[str, str], float] = defaultdict(float)
    for w in waiters:
        if w.dealer:
            wait_kg[(w.dealer, w.fertilizer)] += w.kg_needed

    # --- allocation / stock level -------------------------------------
    stock_by_key: Dict[Tuple[str, str], float] = {}
    for a in allocs:
        key = (a.dealer, a.fertilizer)
        unlifted = a.allocated_kg - a.lifted_kg
        stock = a.opening_kg + a.lifted_kg - a.damaged_kg - sold.get(key, 0.0)
        stock_by_key[key] = stock
        report.stock.append(
            StockLine(
                dealer=a.dealer,
                fertilizer=a.fertilizer,
                allocated_kg=a.allocated_kg,
                lifted_kg=a.lifted_kg,
                unlifted_kg=max(unlifted, 0.0),
                sold_kg=sold.get(key, 0.0),
                stock_kg=stock,
                waitlist_kg=wait_kg.get(key, 0.0),
            )
        )
        if unlifted > 0:
            report.total_unlifted_kg += unlifted
            pct = (unlifted / a.allocated_kg * 100) if a.allocated_kg else 0.0
            report.flags.append(
                Flag(
                    "UNLIFTED_ALLOCATION",
                    f"{a.dealer}/{a.fertilizer}",
                    f"{unlifted:.0f} kg of {a.allocated_kg:.0f} kg allocation "
                    f"not lifted ({pct:.0f}%)",
                    unlifted,
                )
            )
        if unlifted < 0:
            report.flags.append(
                Flag(
                    "OVER_LIFTED",
                    f"{a.dealer}/{a.fertilizer}",
                    f"lifted {-unlifted:.0f} kg more than allocated",
                    -unlifted,
                )
            )
        if stock < 0:
            report.flags.append(
                Flag(
                    "NEGATIVE_STOCK",
                    f"{a.dealer}/{a.fertilizer}",
                    f"sold {-stock:.0f} kg more than opening + lifted - damaged",
                    -stock,
                )
            )

    # --- sale level ----------------------------------------------------
    slip_seen: Dict[str, Sale] = {}
    farmer_totals: Dict[Tuple[str, str], float] = defaultdict(float)
    for s in sale_rows:
        alloc = by_key.get((s.dealer, s.fertilizer))
        subject = s.sale_id or f"{s.dealer}/{s.fertilizer}"
        if alloc is None or alloc.price_cap_per_kg is None:
            report.flags.append(
                Flag(
                    "MISSING_PRICE_CAP",
                    subject,
                    f"no price cap on file for {s.dealer}/{s.fertilizer}; "
                    "sale price cannot be verified",
                )
            )
        elif s.price_per_kg > alloc.price_cap_per_kg:
            over = (s.price_per_kg - alloc.price_cap_per_kg) * s.kg
            report.total_overcharge_taka += over
            report.flags.append(
                Flag(
                    "OVERPRICE",
                    subject,
                    f"{s.farmer} ({mask_phone(s.phone)}) paid "
                    f"{s.price_per_kg:.2f}/kg vs cap "
                    f"{alloc.price_cap_per_kg:.2f}/kg on {s.kg:.0f} kg",
                    over,
                )
            )
        if s.slip_no:
            if s.slip_no in slip_seen:
                first = slip_seen[s.slip_no]
                report.flags.append(
                    Flag(
                        "DUPLICATE_SLIP",
                        subject,
                        f"slip {s.slip_no} already used on sale "
                        f"{first.sale_id or '?'}",
                    )
                )
            else:
                slip_seen[s.slip_no] = s
        if max_kg_per_bigha > 0 and s.land_bigha > 0:
            per_bigha = s.kg / s.land_bigha
            if per_bigha > max_kg_per_bigha:
                report.flags.append(
                    Flag(
                        "EXCESS_PER_BIGHA",
                        subject,
                        f"{s.farmer} took {per_bigha:.1f} kg/bigha "
                        f"(limit {max_kg_per_bigha:.1f})",
                        s.kg - max_kg_per_bigha * s.land_bigha,
                    )
                )
        if (
            alloc is not None
            and alloc.dealer_union
            and s.union
            and s.union.lower() != alloc.dealer_union.lower()
        ):
            report.flags.append(
                Flag(
                    "OUTSIDE_UNION",
                    subject,
                    f"sold to {s.union} but dealer union is "
                    f"{alloc.dealer_union}",
                    s.kg,
                )
            )
        phone_key = normalize_phone(s.phone)
        if phone_key:
            farmer_totals[(phone_key, s.fertilizer)] += s.kg

    if max_kg_per_farmer > 0:
        for (phone, fert), total in sorted(farmer_totals.items()):
            if total > max_kg_per_farmer:
                report.flags.append(
                    Flag(
                        "REPEAT_BUYER_EXCESS",
                        f"{mask_phone(phone)}/{fert}",
                        f"same phone bought {total:.0f} kg {fert} "
                        f"(cap {max_kg_per_farmer:.0f} kg)",
                        total - max_kg_per_farmer,
                    )
                )

    # --- waitlist: held stock + fair FIFO plan -------------------------
    available: Dict[Tuple[str, str], float] = dict(stock_by_key)
    ordered = sorted(waiters, key=lambda w: (w.since or today, w.farmer))
    for w in ordered:
        key = (w.dealer, w.fertilizer)
        stock = available.get(key, 0.0)
        waited = (today - w.since).days if w.since else 0
        if w.dealer and stock > 0 and waited >= held_stock_days:
            report.flags.append(
                Flag(
                    "HELD_STOCK_WHILE_WAITING",
                    f"{w.dealer}/{w.fertilizer}",
                    f"{stock:.0f} kg in stock while {w.farmer} "
                    f"({mask_phone(w.phone)}) waits {waited} day(s) "
                    f"for {w.kg_needed:.0f} kg",
                    min(stock, w.kg_needed),
                )
            )
        give = 0.0
        if w.dealer and stock > 0:
            give = min(stock, w.kg_needed)
            if max_kg_per_farmer > 0:
                give = min(give, max_kg_per_farmer)
            available[key] = stock - give
        report.allocation_plan.append(
            {
                "farmer": w.farmer,
                "phone": mask_phone(w.phone),
                "union": w.union,
                "dealer": w.dealer,
                "fertilizer": w.fertilizer,
                "kg_needed": round(w.kg_needed, 2),
                "kg_allocated": round(give, 2),
                "kg_short": round(w.kg_needed - give, 2),
                "waiting_days": waited,
            }
        )

    report.flags.sort(key=lambda f: (not f.critical, f.code, f.subject))
    return report


def render_text(report: Report, lang: str = "en") -> str:
    lines: List[str] = []
    if lang == "bn":
        lines.append("সার বরাদ্দ অডিট রিপোর্ট")
        lines.append(
            f"বিক্রি যাচাই: {report.sales_checked}টি | মোট বিক্রি: "
            f"{report.total_sold_kg:.0f} কেজি | তোলা হয়নি: "
            f"{report.total_unlifted_kg:.0f} কেজি | অতিরিক্ত আদায়: "
            f"{report.total_overcharge_taka:.0f} টাকা"
        )
    else:
        lines.append("Fertilizer allocation audit")
        lines.append(
            f"Sales checked: {report.sales_checked} | sold: "
            f"{report.total_sold_kg:.0f} kg | unlifted: "
            f"{report.total_unlifted_kg:.0f} kg | overcharge: "
            f"Tk {report.total_overcharge_taka:.0f} | critical flags: "
            f"{report.critical_count}"
        )
    lines.append("")
    lines.append("Stock by dealer/fertilizer:")
    for s in report.stock:
        lines.append(
            f"  {s.dealer} {s.fertilizer}: allocated {s.allocated_kg:.0f} kg, "
            f"lifted {s.lifted_kg:.0f} kg, sold {s.sold_kg:.0f} kg, "
            f"stock {s.stock_kg:.0f} kg, waitlist {s.waitlist_kg:.0f} kg"
        )
    lines.append("")
    if report.flags:
        lines.append("Flags:")
        for f in report.flags:
            mark = "!" if f.critical else "-"
            lines.append(f"  {mark} [{f.code}] {f.subject}: {f.detail}")
    else:
        lines.append("Flags: none")
    if report.allocation_plan:
        lines.append("")
        lines.append("Fair FIFO allocation plan for waitlist:")
        for p in report.allocation_plan:
            lines.append(
                f"  {p['farmer']} ({p['phone']}) {p['fertilizer']}: "
                f"give {p['kg_allocated']:.0f} of {p['kg_needed']:.0f} kg "
                f"(short {p['kg_short']:.0f} kg, waiting "
                f"{p['waiting_days']} day(s))"
            )
    return "\n".join(lines) + "\n"


def render_json(report: Report) -> str:
    return json.dumps(report.as_dict(), indent=2, ensure_ascii=False) + "\n"


def render_csv(report: Report) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["code", "subject", "detail", "amount", "critical"])
    for f in report.flags:
        writer.writerow([f.code, f.subject, f.detail, f"{f.amount:.2f}", f.critical])
    return buf.getvalue()
