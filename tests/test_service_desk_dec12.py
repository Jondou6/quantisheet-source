"""Dec 12 (Jon: "yes" to the service desk features): the dispatch calendar
and route, the technician's day with GPS clock-in, reminders and review
requests, online booking and card / bank pay links. Made-up data only;
no test reaches the network (every outside call takes a fake fetch)."""
import datetime as dt
import json
import os
import urllib.parse

import pytest

from app.service import (booking, dispatch, messages, payments, schedule,
                         techday, workorder, checklists)
from r111_support import isolate, qapp, use_company  # noqa: F401

DAY = "2026-12-14"           # a Monday


@pytest.fixture(autouse=True)
def svc_home(tmp_path, monkeypatch):
    home = isolate(tmp_path, monkeypatch)
    from app import settings
    monkeypatch.setattr(settings, "PATH", os.path.join(home, "settings.json"))
    secrets = {}
    from app import secretstore
    monkeypatch.setattr(secretstore, "set_secret",
                        lambda k, v: secrets.__setitem__(k, v))
    monkeypatch.setattr(secretstore, "get_secret", lambda k: secrets.get(k))
    return home


# Made-up sites around a made-up town (real-looking coordinates only so
# the distances are real numbers)
SITES = {
    "A": (41.0800, -81.5200), "B": (41.1500, -81.4400),
    "C": (41.0850, -81.5100), "D": (41.1450, -81.4500),
}


def _day(store, tech="Tech One"):
    ids = {}
    for k, (lat, lon) in SITES.items():
        wo_id = workorder.add(store, customer=f"Made-up Customer {k}",
                              site=f"{k} Made-up Rd", address=f"{k} Made-up Rd",
                              complaint="No heat")
        schedule.set_location(store, wo_id, f"{lat}, {lon}")
        schedule.move(store, wo_id, tech, DAY)
        ids[k] = wo_id
    return ids


# ---- times and places -------------------------------------------------------

def test_times_and_map_links_read_the_way_people_type_them():
    assert schedule.hhmm("8:30") == "08:30"
    assert schedule.hhmm("830") == "08:30"
    assert schedule.hhmm("2pm") == "14:00"
    assert schedule.hhmm("12:15 am") == "00:15"
    assert schedule.nice("13:30") == "1:30 pm" and schedule.nice("08:00") == "8 am"
    for bad in ("25:00", "8:75", "lunch", "13pm"):
        with pytest.raises(schedule.ScheduleError):
            schedule.hhmm(bad)
    assert schedule.parse_latlon("41.0814, -81.5190") == (41.0814, -81.519)
    assert schedule.parse_latlon(
        "https://www.google.com/maps/place/X/@41.0814,-81.519,17z") == (41.0814, -81.519)
    assert schedule.parse_latlon("https://maps.apple.com/?ll=41.08,-81.51&q=x") == (41.08, -81.51)
    assert schedule.parse_latlon("") is None
    with pytest.raises(schedule.ScheduleError):
        schedule.parse_latlon("Main Street")
    with pytest.raises(schedule.ScheduleError):
        schedule.parse_latlon("141.0, 12.0")


def test_a_location_is_remembered_for_the_next_ticket_at_that_address():
    store = workorder.blank()
    a = workorder.add(store, customer="Made-up Customer", site="1 Made-up Rd",
                      address="1 Made-up Rd", complaint="No heat")
    schedule.set_location(store, a, "41.08, -81.52")
    b = workorder.add(store, customer="Made-up Customer", site="1 Made-up Rd",
                      address="1  made-up rd", complaint="Noise")
    assert not schedule.has_location(workorder.get(store, b))
    assert schedule.fill_known(store) == 1
    assert (workorder.get(store, b)["lat"], workorder.get(store, b)["lon"]) == (41.08, -81.52)


def test_looking_up_an_address_is_off_until_turned_on_and_uses_openstreetmap():
    with pytest.raises(schedule.ScheduleError) as e:
        schedule.geocode("1 Made-up Rd")
    assert "off" in str(e.value)
    seen = {}

    def fetch(url, headers):
        seen["url"], seen["ua"] = url, headers["User-Agent"]
        return json.dumps([{"lat": "41.1", "lon": "-81.5"}]).encode()
    assert schedule.geocode("1 Made-up Rd", fetch=fetch) == (41.1, -81.5)
    assert seen["url"].startswith("https://nominatim.openstreetmap.org/search?")
    assert "QuantiSheet" in seen["ua"]


# ---- the week and the route ---------------------------------------------------

def test_the_week_puts_each_ticket_in_its_tech_and_day_in_time_order():
    store = workorder.blank()
    dispatch.add_tech(store, "Tech One")
    dispatch.add_tech(store, "Tech Two")
    a = workorder.add(store, customer="Made-up A", site="A", complaint="x")
    b = workorder.add(store, customer="Made-up B", site="B", complaint="x")
    c = workorder.add(store, customer="Made-up C", site="C", complaint="x")
    schedule.move(store, a, "Tech One", DAY, start="13:00")
    schedule.move(store, b, "Tech One", DAY, start="8:00")
    schedule.move(store, c, "Tech Two", "2026-12-16")
    wk = schedule.week(store, "2026-12-17")             # any day of that week
    assert wk["days"][0] == DAY and len(wk["days"]) == 7
    assert [w["id"] for w in wk["cells"]["Tech One"][DAY]] == [b, a]
    assert [w["id"] for w in wk["cells"]["Tech Two"]["2026-12-16"]] == [c]
    assert wk["unassigned"] == []
    schedule.move(store, a, "", "")
    wk = schedule.week(store, DAY)
    assert [w["id"] for w in wk["unassigned"]] == [a]
    assert workorder.get(store, a)["start"] == ""
    schedule.set_time(store, b, "9", 90, "9 - 11 am")
    assert workorder.get(store, b)["minutes"] == 90
    assert schedule.window_text(workorder.get(store, b)) == "9 - 11 am"
    with pytest.raises(schedule.ScheduleError):
        schedule.set_time(store, b, "9", "2")


def test_the_route_visits_nearby_stops_together_and_sets_arrival_times(monkeypatch):
    store = workorder.blank()
    ids = _day(store)
    home = (41.0700, -81.5300)                           # the shop, near A and C
    r = schedule.plan(store, "Tech One", DAY, home=home)
    order = [s["wo"]["id"] for s in r["stops"]]
    # A and C sit together near the shop, B and D together farther out
    pos = {k: order.index(v) for k, v in ids.items()}
    # (a round trip from the shop: the first and last stops sit together too)
    near = lambda x, y: abs(pos[x] - pos[y]) in (1, 3)       # noqa: E731
    assert near("A", "C") and near("B", "D")
    assert {order[0], order[-1]} <= {ids["A"], ids["C"]}
    assert r["miles"] > 0 and r["drive_min"] > 0 and not r["unplaced"]
    # no worse than any other order (4 stops: try them all)
    import itertools
    pts = [(float(workorder.get(store, i)["lat"]), float(workorder.get(store, i)["lon"]))
           for i in order]
    best = min(schedule._length(list(p), pts, home, True)
               for p in itertools.permutations(range(4)))
    assert schedule._length(list(range(4)), pts, home, True) <= best + 1e-6
    # arrival times go up through the day from 8:00
    times = [s["arrive"] for s in r["stops"]]
    assert times == sorted(times) and times[0] >= "08:00"
    assert schedule.apply_plan(store, r) == 4
    assert [workorder.get(store, i)["route_stop"] for i in order] == [1, 2, 3, 4]
    # the Google Maps link: from the shop, through the stops, back
    q = urllib.parse.parse_qs(urllib.parse.urlparse(r["url"]).query)
    assert r["url"].startswith("https://www.google.com/maps/dir/?")
    assert q["origin"] == q["destination"] == ["41.07,-81.53"]
    assert len(q["waypoints"][0].split("|")) == 4
    # a ticket with no location is named, not guessed
    x = workorder.add(store, customer="Made-up X", site="X", complaint="x")
    schedule.move(store, x, "Tech One", DAY)
    r = schedule.plan(store, "Tech One", DAY, home=home)
    assert [w["id"] for w in r["unplaced"]] == [x]
    # with no shop set the route starts at the first stop
    r = schedule.plan(store, "Tech One", DAY, home=False)
    assert r["home"] is None and len(r["stops"]) == 4


def test_a_day_sheet_still_prints_with_times(tmp_path, monkeypatch):
    use_company(monkeypatch)
    store = workorder.blank()
    _day(store)
    path = dispatch.day_sheet(store, DAY, str(tmp_path / "d.pdf"))
    assert os.path.getsize(path) > 500


# ---- the tech's day -----------------------------------------------------------

def test_clock_in_and_out_with_the_phones_location_puts_hours_on_the_ticket():
    store = workorder.blank()
    ids = _day(store)
    a = ids["A"]
    t0 = dt.datetime(2026, 12, 14, 8, 5)
    at_site = {"lat": SITES["A"][0] + 0.0005, "lon": SITES["A"][1], "acc": 12}
    p = techday.clock_in(store, a, "Tech One", at_site, now=t0)
    assert techday.state(workorder.get(store, a), "Tech One") == "on site"
    assert not p.get("flag") and p["in_miles"] < 0.1
    with pytest.raises(techday.TechDayError):              # one place at a time
        techday.clock_in(store, ids["B"], "Tech One", now=t0)
    p = techday.clock_out(store, a, "Tech One", at_site,
                          now=t0 + dt.timedelta(minutes=75))
    wo = workorder.get(store, a)
    assert p["hours"] == "1.25" and wo["time"][-1]["hours"] == "1.25"
    assert wo["time"][-1]["date"] == DAY
    assert techday.state(wo, "Tech One") == "done"
    # a punch a few miles away is flagged for the office, not refused
    far = {"lat": SITES["B"][0], "lon": SITES["B"][1], "acc": 20}
    p = techday.clock_in(store, ids["C"], "Tech One", far, now=t0)
    assert "mi from the site" in p["flag"]
    assert techday.flags(store)[0]["number"] == workorder.get(store, ids["C"])["number"]
    # a site with no location learns it from a good fix at the door
    n = workorder.add(store, customer="Made-up N", site="N", complaint="x")
    schedule.move(store, n, "Tech Two", DAY)
    techday.clock_in(store, n, "Tech Two", {"lat": 41.2, "lon": -81.6, "acc": 30}, now=t0)
    assert workorder.get(store, n)["loc_source"] == "tech at the door"
    with pytest.raises(techday.TechDayError):
        techday.clock_in(store, ids["D"], "Tech One", {"lat": "x", "lon": 1}, now=t0)


def test_the_day_goes_to_the_truck_and_comes_back_once(tmp_path):
    office = workorder.blank()
    ids = _day(office)
    schedule.apply_plan(office, schedule.plan(office, "Tech One", DAY, home=False))
    data = techday.pack(office, "Tech One", DAY, "Made-up Co", tpls=checklists.templates())
    path = techday.write(data, str(tmp_path / techday.file_name("Tech One", DAY)))
    assert path.endswith("Tech One 2026-12-14.qsday")

    truck, truck_cl = workorder.blank(), checklists.blank()
    got = techday.take_pack(truck, techday.read(path))
    assert got["added"] == 4 and truck["my_tech"] == "Tech One"
    assert [w["id"] for w in techday.stops(truck, "Tech One", DAY)] == \
        [w["id"] for w in techday.stops(office, "Tech One", DAY)]
    a = ids["A"]
    t0 = dt.datetime(2026, 12, 14, 9, 0)
    techday.clock_in(truck, a, "Tech One", now=t0)
    techday.clock_out(truck, a, "Tech One", now=t0 + dt.timedelta(hours=1))
    techday.set_notes(truck, a, "Cleaned flame sensor (made-up).")
    checklists.record(truck_cl, "heating", {"filter": "done"}, work_order_id=a,
                      tech="Tech One", when=DAY)
    # the office's day file again: the tech's work on the ticket stays
    again = techday.take_pack(truck, techday.read(path))
    assert again["updated"] == 4 and workorder.get(truck, a)["notes"]

    done = techday.results(truck, truck_cl, "Tech One", DAY)
    p2 = techday.write(done, str(tmp_path / techday.file_name("Tech One", DAY, True)))
    off_cl = checklists.blank()
    got = techday.take_results(office, off_cl, techday.read(p2))
    assert (got["punches"], got["hours"], got["checklists"], got["notes"]) == (1, 1, 1, 1)
    wo = workorder.get(office, a)
    assert wo["time"][0]["hours"] == "1.00" and "flame sensor" in wo["notes"]
    got = techday.take_results(office, off_cl, techday.read(p2))       # twice: nothing new
    assert (got["punches"], got["hours"], got["checklists"], got["notes"]) == (0, 0, 0, 0)
    with pytest.raises(techday.TechDayError):
        techday.take_results(office, off_cl, data)                      # the wrong file
    with pytest.raises(techday.TechDayError):
        techday.pack(office, "Nobody", DAY)


# ---- reminders and reviews --------------------------------------------------

def test_reminders_are_due_once_and_read_naturally(monkeypatch):
    use_company(monkeypatch)
    store = workorder.blank()
    a = workorder.add(store, customer="Pat Example", site="1 Made-up Rd",
                      complaint="No heat")
    schedule.move(store, a, "Sam Tech", DAY, start="13:30")
    messages.set_contact(store, a, phone="(330) 555-0100", email="pat@example.com")
    wo = workorder.get(store, a)
    assert wo["phone"] == "+13305550100"
    assert [w["id"] for w in messages.due_reminders(store, DAY)] == [a]
    subject, body = messages.render("reminder", wo)
    assert "Hi Pat" in body and "Test Plumbing Co" in body and "Sam" in body
    assert "Monday, December 14" in body and "between 1:30 and 3:30 pm" in body
    assert subject.startswith("Your appointment with Test Plumbing Co")
    url = messages.sms_url(wo["phone"], body)
    assert url.startswith("sms:+13305550100?&body=Hi%20Pat")
    mt = messages.mailto_url(wo["email"], subject, body)
    assert mt.startswith("mailto:pat@example.com?subject=Your%20appointment")
    messages.mark(wo, "reminder", "text", wo["phone"])
    assert messages.due_reminders(store, DAY) == []
    # moved to another day: a new reminder is due for that day
    schedule.move(store, a, "Sam Tech", "2026-12-15")
    assert [w["id"] for w in messages.due_reminders(store, "2026-12-15")] == [a]
    # the next ticket for the same customer knows the phone
    b = workorder.add(store, customer="Pat Example", site="1 Made-up Rd", complaint="x")
    assert messages.contact(store, workorder.get(store, b))[0] == "+13305550100"
    with pytest.raises(messages.MessageError):
        messages.set_contact(store, a, phone="12")
    with pytest.raises(messages.MessageError):
        messages.set_template("reminder", "Hi {nickname}")
    messages.set_template("reminder", "See you {day}, {first_name}.")
    assert messages.render("reminder", wo)[1].startswith("See you Tuesday")


def test_review_requests_after_closing_not_for_callbacks(monkeypatch):
    use_company(monkeypatch)
    with pytest.raises(messages.MessageError):
        messages.set_review_link("g.page/made-up")
    messages.set_review_link("https://g.page/r/made-up/review")
    store = workorder.blank()
    a = workorder.add(store, customer="Made-up Builders LLC", site="1 Made-up Rd",
                      complaint="No heat", tech="Sam Tech", when="2026-12-01")
    workorder.add_time(store, a, "Sam Tech", "1")
    workorder.no_parts(store, a)
    workorder.close(store, a, notes="Fixed (made-up).", when="2026-12-10")
    today = dt.date(2026, 12, 12)
    assert [w["id"] for w in messages.due_reviews(store, today)] == [a]
    body = messages.render("review", workorder.get(store, a))[1]
    assert "Thank you for choosing Test Plumbing Co, there." in body
    assert "https://g.page/r/made-up/review" in body
    messages.mark(workorder.get(store, a), "review", "email")
    assert messages.due_reviews(store, today) == []
    assert messages.due_reviews(store, dt.date(2027, 2, 1)) == []


def test_texts_through_sms_only_when_the_office_turned_it_on():
    with pytest.raises(messages.MessageError):
        messages.sms_send("3305550100", "hello")
    with pytest.raises(messages.MessageError):
        messages.set_sms("not-a-sid", "t", "3305550199")
    messages.set_sms("AC" + "0" * 32, "made-up-token", "3305550199")
    assert messages.sms_ready()
    seen = {}

    def fetch(url, data, headers):
        seen.update(url=url, data=urllib.parse.parse_qs(data.decode()),
                    auth=headers["Authorization"])
        return b'{"sid": "SM123"}'
    assert messages.sms_send("(330) 555-0100", "hello", fetch=fetch) == "SM123"
    assert seen["url"].endswith("/Accounts/AC" + "0" * 32 + "/Messages.json")
    assert seen["data"]["To"] == ["+13305550100"] and seen["data"]["From"] == ["+13305550199"]
    assert seen["auth"].startswith("Basic ")


# ---- booking and payments ---------------------------------------------------

def test_the_booking_page_and_a_pasted_request_make_an_unassigned_ticket():
    with pytest.raises(booking.BookingError):
        booking.page_html({"name": "Made-up Co"}, email="")
    page = booking.page_html({"name": "Made-up Co", "phone": "555-0100"},
                             email="office@example.com")
    assert page.startswith("<!DOCTYPE html>") and "office@example.com" in page
    assert "<script src" not in page and "http" not in page.split("<script>")[1]
    assert "Repair - not working" in page
    mail = ("> QS-BOOKING v1\n> Name: Pat Example\n> Phone: 330-555-0100\n"
            "> Email: pat@example.com\n> Address: 1 Made-up Rd\n"
            "> Service: Maintenance / tune-up\n> First choice: 2026-12-15\n"
            "> Second choice: \n> Time of day: Morning\n> Notes: Dog in yard\n"
            "> Texts OK: yes\n> END QS-BOOKING\n")
    req = booking.parse(mail)
    store = workorder.blank()
    wo_id = booking.make_work_order(store, req)
    wo = workorder.get(store, wo_id)
    assert wo["customer"] == "Pat Example" and wo["site"] == "1 Made-up Rd"
    assert "Dog in yard" in wo["complaint"] and "2026-12-15" in wo["complaint"]
    assert wo["phone"] == "+13305550100" and wo["booked_online"]
    assert [w["id"] for w in schedule.week(store, DAY)["unassigned"]] == [wo_id]
    with pytest.raises(booking.BookingError):
        booking.make_work_order(store, req)              # pasted twice
    with pytest.raises(booking.BookingError):
        booking.parse("Hi, can you come fix my furnace?")


def test_a_pay_link_from_the_card_processor_and_checking_it_was_paid():
    inv = {"number": "INV-0007", "customer": "Pat Example", "total": "245.50",
           "work_order_number": "WO-0003"}
    with pytest.raises(payments.PaymentError):
        payments.set_key("pk_live_123")                  # the publishable key
    payments.set_key("sk_test_" + "a" * 24)
    assert payments.ready() and payments.test_mode()
    calls = []

    def fetch(url, data, headers, method):
        calls.append((url, method, urllib.parse.parse_qs((data or b"").decode())))
        assert headers["Authorization"] == "Bearer sk_test_" + "a" * 24
        if url.endswith("/prices"):
            return b'{"id": "price_1"}'
        if url.endswith("/payment_links"):
            return b'{"id": "plink_1", "url": "https://buy.stripe.com/test_1"}'
        return json.dumps({"data": [{"payment_status": "paid", "status": "complete",
                                     "created": 1797000000, "amount_total": 24550,
                                     "payment_intent": "pi_1"}]}).encode()
    url = payments.make_link(inv, fetch=fetch)
    assert url == "https://buy.stripe.com/test_1" and inv["pay_link_id"] == "plink_1"
    assert calls[0][2]["unit_amount"] == ["24550"] and calls[0][2]["currency"] == ["usd"]
    assert calls[1][2]["line_items[0][price]"] == ["price_1"]
    assert calls[1][2]["metadata[invoice]"] == ["INV-0007"]
    assert payments.make_link(inv, fetch=fetch) == url and len(calls) == 2
    assert payments.check_paid(inv, fetch=fetch)
    assert inv["paid_amount"] == "245.50" and inv["paid_ref"] == "pi_1"
    assert payments.status(inv).startswith("Paid ")
    with pytest.raises(payments.PaymentError):
        payments.make_link({"number": "INV-1", "total": "0.10"}, fetch=fetch)
    body = messages.render("invoice", {"customer": "Pat Example"}, pay_link=url)[1]
    assert "https://buy.stripe.com/test_1" in body


# ---- the windows on a computer ------------------------------------------------

def test_the_calendar_window_drags_moves_routes_and_sends_the_day(qapp, tmp_path, monkeypatch):
    from app.service import calendar_ui, techday_ui
    use_company(monkeypatch)
    store = workorder.blank()
    ids = _day(store)
    x = workorder.add(store, customer="Made-up Unassigned", site="Z Made-up Rd",
                      complaint="Leak")
    workorder.save(store)
    win = calendar_ui.CalendarWindow(today=DAY)
    # the grid: Unassigned plus one box per day for Tech One
    cells = [w for w in win.findChildren(calendar_ui._Cell)]
    assert len(cells) == 1 + 7
    assert cells[0].count() == 1 and cells[1].count() == 4        # Mon
    win.drop(x, "Tech One", "2026-12-16")                          # dragged to Wed
    assert workorder.get(workorder.load(), x)["scheduled"] == "2026-12-16"
    # Move / save from the fields
    win.pick(x)
    win.start.setText("2:30 pm")
    win.minutes.setValue(90)
    win.place.setText("41.10, -81.50")
    win.save_clicked()
    wo = workorder.get(workorder.load(), x)
    assert (wo["start"], wo["minutes"], wo["lat"]) == ("14:30", 90, 41.1)
    # the route for Monday
    win.shop.setText("41.07, -81.53")
    win.shop_clicked()
    win.route_tech.setCurrentText("Tech One")
    win.route_day.setDate(win.week_of.date())
    win.plan_clicked()
    assert win.route.rowCount() == 4 and "from the shop and back" in win.route_text.text()
    opened = []
    monkeypatch.setattr(calendar_ui.uiutil, "open_link", lambda u: opened.append(u) or True)
    win.maps_clicked()
    assert opened and opened[0].startswith("https://www.google.com/maps/dir/")
    win.apply_clicked()
    assert all(workorder.get(workorder.load(), i).get("route_stop") for i in ids.values())
    path = win.send_clicked(path=str(tmp_path / "day.qsday"))
    assert path and os.path.isfile(path)

    # the tech's side, on the same computer for the test
    tw = techday_ui.TechDayWindow(today=DAY)
    tw.me.setCurrentText("Tech One")
    assert tw.table.rowCount() == 4
    tw.table.setCurrentCell(0, 0)
    tw.fix.setText(f"{SITES['A'][0]}, {SITES['A'][1]}, 10")
    tw.clock_in_clicked()
    assert "Clocked in" in tw.msg.text()
    assert tw.table.item(0, 5).text() == "on site"
    tw.clock_out_clicked()
    assert "Clocked out" in tw.msg.text()
    tw.notes.setPlainText("Made-up notes.")
    tw.notes_clicked()
    out = tw.send_clicked(path=str(tmp_path / "back.qsdone"))
    assert out and os.path.isfile(out)
    got = win.bring_clicked(path=out)          # same store: nothing new
    assert got is not None and got["punches"] == 0


def test_reminders_window_texts_and_emails(qapp, monkeypatch):
    from app import mail
    from app.service import messages_ui
    use_company(monkeypatch)
    store = workorder.blank()
    a = workorder.add(store, customer="Pat Example", site="1 Made-up Rd", complaint="No heat")
    schedule.move(store, a, "Sam Tech", "2026-12-13", start="9")
    workorder.save(store)
    win = messages_ui.MessagesWindow(today="2026-12-12")
    assert win.table.rowCount() == 1
    win.phone.setText("330-555-0100")
    win.email.setText("pat@example.com")
    win.contact_clicked()
    opened = []
    monkeypatch.setattr(messages_ui.uiutil, "open_link", lambda u: opened.append(u) or True)
    win.text_clicked()
    assert opened[0].startswith("sms:+13305550100")
    assert win.table.rowCount() == 0                       # sent: not due any more
    monkeypatch.setattr(mail, "OUTBOX", [])
    b = workorder.add(win.store, customer="Lee Example", site="2 Made-up Rd", complaint="x")
    schedule.move(win.store, b, "Sam Tech", "2026-12-13")
    messages.set_contact(win.store, b, email="lee@example.com")
    workorder.save(win.store)
    win.reload()
    win.email_clicked()
    assert mail.OUTBOX and mail.OUTBOX[0]["to"] == ["lee@example.com"]


def test_online_window_makes_the_page_and_the_ticket(qapp, tmp_path, monkeypatch):
    from app.service import online_ui
    use_company(monkeypatch)
    win = online_ui.OnlineWindow()
    win.office.setText("office@example.com")
    p = win.page_clicked(path=str(tmp_path / "booking.html"))
    assert p and "office@example.com" in open(p, encoding="utf-8").read()
    win.paste.setPlainText("QS-BOOKING v1\nName: Pat Example\nPhone: 3305550100\n"
                           "Address: 1 Made-up Rd\nService: Other\nEND QS-BOOKING")
    win.request_clicked()
    assert "made for Pat Example" in win.msg.text()
    assert workorder.load()["orders"][0]["booked_online"]
