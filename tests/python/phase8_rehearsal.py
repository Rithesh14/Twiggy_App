"""Explicit local walkthrough and rollback on the isolated test stack."""

import os
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from conftest import serve
from test_genie import turn
from test_mcp import call

pytestmark = pytest.mark.integration


def test_three_decisions(shop: httpx.Client):
    empty = turn(shop, "make it two")
    assert empty["calls"] == ["view_cart"] and not empty["cart"]["items"] and "?" in empty["reply"]
    undisplayed = turn(shop, "add D9501", empty)
    assert undisplayed["calls"] == ["view_cart"] and not undisplayed["cart"]["items"]
    choices = turn(shop, "show test cumin", undisplayed)
    assert any(d["dish_id"] == "D9501" for d in choices["options"])
    added = turn(shop, "add D9501", choices)
    assert added["cart"]["total"] == 130.25 and added["card"]
    changed = turn(shop, "make it two", added)
    assert changed["cart"]["total"] == 260.50 and changed["card"]
    assert changed["calls"] == ["view_cart", "add_to_cart", "preview_order"]
    mixed = turn(shop, "yes, but add a drink", changed)
    assert mixed["cart"] == changed["cart"] and not mixed.get("card")
    assert mixed["calls"] == ["view_cart"] and "?" in mixed["reply"]
    for name, state in (("unresolved", empty), ("edited", changed), ("mixed", mixed)):
        print(
            name,
            ",".join(state["calls"]),
            state["cart"]["total"],
            "review",
            bool(state.get("card")),
        )


@pytest.mark.skipif(not os.getenv("CATALOGUE_DIR"), reason="requires private catalogue")
def test_rollback_and_forward(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    old = Path(".local/phase8/previous.zip")
    assert (
        sha256(old.read_bytes()).hexdigest()
        == "393001786d8a718d3cda6fb322483cfed5c2df1de922f63e71c3d7f702ebe85a"
    )
    current = Path("dist/twiggy-release.zip")
    for folder, archive in (("previous", old), ("candidate", current)):
        with ZipFile(archive) as files:
            files.extractall(tmp_path / folder)
    auth = ""
    cart = None
    order = ""
    for step, folder in enumerate(("candidate", "previous", "candidate")):
        monkeypatch.chdir(tmp_path / folder)
        monkeypatch.setenv("TWIGGY_SERVE_WEB", str(folder == "candidate"))
        with (
            serve([sys.executable, "-E", "-m", "apps.api"]) as base,
            httpx.Client(base_url=base, trust_env=False, timeout=10) as c,
        ):
            if folder == "candidate":
                assert c.get("/readyz").status_code == 200
                assert c.get("/").status_code == 200
            if step == 0:
                r = c.post(
                    "/api/eval/token",
                    json={"city": "Bengaluru", "allergens": [], "diet": "veg", "budget": 500},
                )
                auth = "Bearer " + r.json()["token"]
                cart = call(c, auth, "add_to_cart", dish_id="D0001")["cart"]
                assert cart["total"] == 343
                print("candidate basket saved")
            elif step == 1:
                assert call(c, auth, "view_cart")["cart"] == cart
                quote = call(c, auth, "preview_order")
                assert quote["cart"] == cart
                placed = call(
                    c,
                    auth,
                    "place_order",
                    confirmation_id=quote["confirmation_id"],
                    request_id="rollback-smoke",
                )
                order = placed["order"]["order_id"]
                assert (
                    call(c, auth, "cancel_order", order_id=order)["order"]["status"] == "CANCELLED"
                )
                print("previous API recovered basket, placed and cancelled")
            else:
                recovered = call(c, auth, "track_order", order_id="request:rollback-smoke")
                assert (
                    recovered["order"]["order_id"] == order
                    and recovered["order"]["status"] == "CANCELLED"
                )
                assert not call(c, auth, "view_cart")["cart"]["items"]
                print("candidate recovered same cancelled receipt and empty basket")
