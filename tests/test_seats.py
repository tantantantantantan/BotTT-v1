"""Seat-stage regressions: free seats must be booked, not skipped."""

SEATS = "https://booking.thaiticketmajor.com/booking/3m/seats.php"


def _open(site, query=""):
    site.page.goto(SEATS + ("?" + query if query else ""), wait_until="domcontentloaded")
    return site.page


def _titles(selected):
    return [s["title"] for s in selected]


def test_free_seat_is_booked(site, make_bot):
    page = _open(site)
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]
    assert page.locator("#hid-checkseat-A-1").count() == 1


def test_seat_map_still_rendering_is_not_a_zone_switch(site, make_bot):
    # The first snapshot sees every seat as unavailable; the real state
    # arrives a moment later. The bot must wait instead of leaving the zone.
    page = _open(site, "render=700")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]
    assert not bot._request_zone_switch


def test_slow_validate_response_is_not_a_failure(site, make_bot):
    page = _open(site, "vdelay=2500")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]
    # one click only: the bot must not move on and click a second seat
    assert page.evaluate("window.validations") == ["A-1"]


def test_dom_updates_after_validate(site, make_bot):
    page = _open(site, "domlag=400")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]


def test_unrelated_visible_modal_is_not_a_seat_popup(site, make_bot):
    page = _open(site, "modal=1")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]


def test_numeric_result_is_accepted(site, make_bot):
    page = _open(site, "result=1")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]


def test_taken_seat_popup_moves_to_next_seat(site, make_bot):
    page = _open(site, "taken=A-1")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-2"]


def test_pair_rolls_back_and_takes_next_pair(site, make_bot):
    page = _open(site, "taken=A-2")
    bot = make_bot()
    assert _titles(bot.select_seats_hybrid(page, 2)) == ["A-3", "A-4"]
    assert page.locator("#hid-checkseat-A-1").count() == 0


def test_price_parsed_from_data_info(site, make_bot):
    page = _open(site)
    bot = make_bot(min_price=3000, max_price=4000)
    assert _titles(bot.select_seats_hybrid(page, 1)) == ["A-1"]


# ---------------------------------------------------------------- recovery

from bots.thaiticketmajor import TTMState  # noqa: E402

ZONE_MAP = "https://booking.thaiticketmajor.com/booking/3m/zonemap.php"
QUEUE = "https://wait.thaiticketmajor.com/view"


def test_only_zone_and_seat_errors_are_recovered(make_bot):
    bot = make_bot()
    err = Exception("กลับ Zone Map ไม่สำเร็จ")
    for stage, expected in (
        (TTMState.ZONE, True), (TTMState.SEAT, True),
        ("CONFIRM", False), (TTMState.ROUND, False), (None, False),
    ):
        bot._stage = stage
        assert bot._is_recoverable(err) is expected, stage
    bot._stage = TTMState.ZONE
    assert not bot._is_recoverable(Exception("ไม่มี Zone Candidate ตาม Priority ในรอบนี้"))


def test_recovery_returns_to_remembered_zone_map(site, make_bot):
    page = _open(site)
    bot = make_bot()
    bot._stage = TTMState.SEAT
    bot._zone_map_url = ZONE_MAP
    bot.selected_zone = "A1"
    page2 = bot._recover_booking_page(None, page, Exception("boom"))
    assert page2 is page
    assert page.locator('map area[onclick*="selectzone"]').count() > 0
    assert "A1" in bot._attempted_zones
    assert bot._stage is None


def test_recovery_never_reloads_queue(site, make_bot):
    site.page.goto(QUEUE, wait_until="domcontentloaded")
    bot = make_bot()
    bot._stage = TTMState.ZONE
    bot._zone_map_url = ZONE_MAP
    before = site.count("/view")
    bot._recover_booking_page(None, site.page, Exception("boom"))
    assert site.count("/view") == before
    assert site.count("zonemap.php") == 0
