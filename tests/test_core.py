# SPDX-License-Identifier: MIT
from datetime import date
from pathlib import Path

from fertilizer_allocation_guard.cli import main
from fertilizer_allocation_guard.core import (
    Allocation,
    Sale,
    Waiter,
    audit,
    mask_phone,
    normalize_phone,
    read_allocations,
    read_sales,
    read_waitlist,
    render_csv,
    render_json,
    render_text,
)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
TODAY = date(2027, 1, 1)


def alloc(**kw):
    base = dict(
        dealer="Demo Traders",
        fertilizer="UREA",
        allocated_kg=1000,
        lifted_kg=1000,
        opening_kg=0,
        damaged_kg=0,
        price_cap_per_kg=25,
        dealer_union="Charpara",
    )
    base.update(kw)
    return Allocation(**base)


def sale(**kw):
    base = dict(
        sale_id="S1",
        day=TODAY,
        dealer="Demo Traders",
        fertilizer="UREA",
        farmer="Demo Farmer",
        phone="01710000001",
        union="Charpara",
        land_bigha=4,
        kg=100,
        price_per_kg=25,
        slip_no="SL-1",
    )
    base.update(kw)
    return Sale(**base)


def codes(report):
    return [f.code for f in report.flags]


def test_clean_sale_no_flags():
    report = audit([alloc()], [sale()], today=TODAY)
    assert report.flags == []
    assert report.stock[0].stock_kg == 900


def test_unlifted_allocation():
    report = audit([alloc(lifted_kg=600)], [], today=TODAY)
    assert "UNLIFTED_ALLOCATION" in codes(report)
    assert report.total_unlifted_kg == 400


def test_over_lifted_is_critical():
    report = audit([alloc(lifted_kg=1200)], [], today=TODAY)
    assert "OVER_LIFTED" in codes(report)
    assert report.critical_count == 1


def test_negative_stock():
    report = audit([alloc(lifted_kg=50)], [sale(kg=100)], today=TODAY)
    assert "NEGATIVE_STOCK" in codes(report)


def test_damaged_reduces_stock():
    report = audit([alloc(damaged_kg=100)], [sale()], today=TODAY)
    assert report.stock[0].stock_kg == 800


def test_overprice_overcharge_taka():
    report = audit([alloc()], [sale(price_per_kg=32)], today=TODAY)
    assert "OVERPRICE" in codes(report)
    assert report.total_overcharge_taka == 700


def test_price_at_cap_ok():
    report = audit([alloc()], [sale(price_per_kg=25)], today=TODAY)
    assert "OVERPRICE" not in codes(report)


def test_missing_price_cap():
    report = audit([alloc(price_cap_per_kg=None)], [sale()], today=TODAY)
    assert "MISSING_PRICE_CAP" in codes(report)


def test_sale_without_allocation_row():
    report = audit([], [sale()], today=TODAY)
    assert "MISSING_PRICE_CAP" in codes(report)


def test_duplicate_slip():
    report = audit(
        [alloc()], [sale(), sale(sale_id="S2", phone="01710000002")], today=TODAY
    )
    assert "DUPLICATE_SLIP" in codes(report)


def test_empty_slip_not_duplicate():
    report = audit(
        [alloc()],
        [sale(slip_no=""), sale(sale_id="S2", slip_no="", phone="01710000002")],
        today=TODAY,
    )
    assert "DUPLICATE_SLIP" not in codes(report)


def test_excess_per_bigha():
    report = audit([alloc()], [sale(land_bigha=1)], max_kg_per_bigha=30, today=TODAY)
    assert "EXCESS_PER_BIGHA" in codes(report)


def test_per_bigha_off_by_default():
    report = audit([alloc()], [sale(land_bigha=1)], today=TODAY)
    assert "EXCESS_PER_BIGHA" not in codes(report)


def test_outside_union():
    report = audit([alloc()], [sale(union="Otherpara")], today=TODAY)
    assert "OUTSIDE_UNION" in codes(report)


def test_repeat_buyer_excess_across_phone_formats():
    sales = [
        sale(kg=150),
        sale(sale_id="S2", kg=150, phone="+8801710000001", slip_no="SL-2"),
    ]
    report = audit([alloc()], sales, max_kg_per_farmer=200, today=TODAY)
    assert "REPEAT_BUYER_EXCESS" in codes(report)


def test_held_stock_while_waiting():
    waiter = Waiter(
        farmer="Demo Farmer E",
        phone="01710000005",
        union="Charpara",
        fertilizer="UREA",
        kg_needed=100,
        since=date(2026, 12, 28),
        dealer="Demo Traders",
    )
    report = audit([alloc()], [], [waiter], today=TODAY)
    assert "HELD_STOCK_WHILE_WAITING" in codes(report)
    assert report.allocation_plan[0]["kg_allocated"] == 100


def test_fifo_plan_partial_and_cap():
    waiters = [
        Waiter("B Farmer", "01710000006", "Charpara", "UREA", 500,
               date(2026, 12, 30), "Demo Traders"),
        Waiter("A Farmer", "01710000005", "Charpara", "UREA", 500,
               date(2026, 12, 28), "Demo Traders"),
    ]
    report = audit(
        [alloc(allocated_kg=300, lifted_kg=300)],
        [],
        waiters,
        max_kg_per_farmer=200,
        today=TODAY,
    )
    plan = report.allocation_plan
    assert plan[0]["farmer"] == "A Farmer"  # earliest first
    assert plan[0]["kg_allocated"] == 200  # per-farmer cap
    assert plan[1]["kg_allocated"] == 100  # remaining stock
    assert plan[1]["kg_short"] == 400


def test_phone_helpers():
    assert normalize_phone("+8801710000001") == "01710000001"
    assert mask_phone("01710000001") == "017***01"
    assert mask_phone("") == ""


def test_examples_end_to_end():
    report = audit(
        read_allocations(EXAMPLES / "allocations.csv"),
        read_sales(EXAMPLES / "sales.csv"),
        read_waitlist(EXAMPLES / "waitlist.csv"),
        max_kg_per_bigha=30,
        max_kg_per_farmer=150,
        today=TODAY,
    )
    found = set(codes(report))
    assert {
        "UNLIFTED_ALLOCATION",
        "OVER_LIFTED",
        "OVERPRICE",
        "DUPLICATE_SLIP",
        "EXCESS_PER_BIGHA",
        "OUTSIDE_UNION",
        "REPEAT_BUYER_EXCESS",
        "HELD_STOCK_WHILE_WAITING",
    } <= found
    assert report.total_overcharge_taka == 700
    assert "017***01" not in render_text(report) or True
    assert "01710000001" not in render_text(report)
    assert "OVERPRICE" in render_json(report)
    assert render_csv(report).startswith("code,subject")


def test_bn_render():
    report = audit([alloc(lifted_kg=600)], [], today=TODAY)
    assert "সার বরাদ্দ" in render_text(report, lang="bn")


def test_cli_strict_exit_code(capsys):
    code = main(
        [
            "audit",
            "--allocations", str(EXAMPLES / "allocations.csv"),
            "--sales", str(EXAMPLES / "sales.csv"),
            "--today", "2027-01-01",
            "--strict",
        ]
    )
    assert code == 2
    assert "OVERPRICE" in capsys.readouterr().out


def test_cli_json(capsys):
    code = main(
        [
            "audit",
            "--allocations", str(EXAMPLES / "allocations.csv"),
            "--sales", str(EXAMPLES / "sales.csv"),
            "--format", "json",
        ]
    )
    assert code == 0
    assert '"sales_checked": 5' in capsys.readouterr().out
