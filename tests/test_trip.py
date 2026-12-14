import json
from datetime import date
from pathlib import Path

import pytest
from icalendar import Calendar

from tripsync.exports import outputs, route_map
from tripsync.plan import itinerary, matrix
from tripsync.store import Trips

CFG = json.loads((Path(__file__).parents[1] / "config/lake.json").read_text())
P = {
    "name": "A",
    "must": ["island"],
    "no": ["museum"],
    "food": ["vegetarian"],
    "pace": 2,
    "drive": 90,
}


def test_group_constraints_cost_split_and_exports():
    plan = itinerary(
        CFG, [P, {**P, "name": "B", "must": ["garden"], "pace": 1}], 3, matrix(CFG), 1
    )
    seen = {k for day in plan["days"] for k in day["stops"]}
    assert {"island", "garden"} <= seen and "museum" not in seen
    assert all(r["drive"] <= 90 and len(r["stops"]) <= 1 for r in plan["days"])
    assert (
        sum(plan["shares"].values()) == plan["total"]
        and abs(plan["shares"]["A"] - plan["shares"]["B"]) == 1
    )
    lines, pdf, ics = outputs(CFG, plan, date(2030, 1, 1), "fixture")
    lodging = sum(CFG["places"][d["base"]]["night"] for d in plan["days"][:-1])
    tickets = sum(CFG["places"][k]["ticket"] for k in seen)
    assert plan["total"] == lodging + 2 * tickets + 1
    assert f"Group lodging: {lodging / 100:.2f}" in lines
    assert f"Tickets per person: {tickets / 100:.2f} x 2" in lines
    assert "Extra shared costs: 0.01" in lines
    assert f"Group total: {plan['total'] / 100:.2f}" in lines
    assert pdf.startswith(b"%PDF") and len(Calendar.from_ical(ics).walk("VEVENT")) == 3
    assert any("Confirm lodging" in s for s in lines) and "<polyline" in route_map(
        CFG, plan
    )


def test_hard_conflicts_and_unreachable_legs_are_not_relaxed():
    with pytest.raises(ValueError, match="conflicts"):
        itinerary(CFG, [{**P, "must": ["museum"]}], 2, matrix(CFG))
    unreachable = [[0 if i == j else None for j in range(5)] for i in range(5)]
    with pytest.raises(ValueError, match="No feasible"):
        itinerary(CFG, [P], 3, unreachable)


def test_invite_cannot_read_group_or_replace_another_member(tmp_path):
    db = Trips(tmp_path)
    owner, invite = db.create(date(2030, 1, 1), 2)
    db.member_submit(invite, P, CFG)
    with pytest.raises(ValueError):
        db.owner_view(invite)
    with pytest.raises(ValueError):
        db.member_submit(invite, P, CFG)
    with pytest.raises(ValueError):
        db.member_submit("invalid", P, CFG)
    assert Trips(tmp_path).owner_view(owner)[1] == [P]


def test_day_trip_has_no_lodging():
    plan = itinerary(CFG, [{**P, "drive": 240}], 1, matrix(CFG))
    assert plan["lodging"] == plan["shared"] == 0
    assert plan["total"] == plan["tickets_each"] == plan["shares"]["A"]
