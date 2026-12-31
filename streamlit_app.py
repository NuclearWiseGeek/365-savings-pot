"""365 Savings Pot: pick any open day, transfer that amount, cross it off."""

import csv
import hmac
import io
import json
import time
import urllib.request
from datetime import date, datetime, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

import streamlit as st

TOTAL_DAYS = 365
STEP = 10
TARGET = STEP * TOTAL_DAYS * (TOTAL_DAYS + 1) // 2
BANDS = {
    "₹10–₹1,000": (10, 1000),
    "₹1,010–₹2,500": (1010, 2500),
    "₹2,510–₹3,650": (2510, 3650),
}
DEMO_DAYS = [
    1, 2, 5, 12, 18, 25, 34, 40, 55, 62, 75, 88, 97, 100, 104, 120, 145, 150,
    181, 200, 215, 240, 265, 291, 294, 310, 325, 340, 350, 356, 359, 363, 365,
]


def inr(amount):
    """Format with Indian digit grouping: 667950 -> ₹6,67,950."""
    head, tail = str(amount)[:-3], str(amount)[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*groups, tail])


def clean_date(text):
    """The sheet passes hand-typed dates through as raw text; blank out the unreadable ones."""
    try:
        return str(date.fromisoformat(text or ""))
    except ValueError:
        return ""


def pretty(iso):
    return f"{date.fromisoformat(iso):%d %b %Y}" if iso else "No date"


def today():
    # The cloud server runs in UTC, so use the visitor's own time zone.
    return datetime.now(ZoneInfo(st.context.timezone or "Asia/Kolkata")).date()


def normalize(raw):
    days = {n: {"day": n, "amount": n * STEP, "cut": False, "dateSaved": "", "updatedAt": ""}
            for n in range(1, TOTAL_DAYS + 1)}
    for item in raw:
        n = item.get("day")
        if n in days and item.get("cut"):
            days[n].update(cut=True, dateSaved=clean_date(item.get("dateSaved")),
                           updatedAt=item.get("updatedAt") or "")
    return days


def demo_days():
    start = today() - timedelta(days=2 * len(DEMO_DAYS))
    return normalize({"day": n, "cut": True, "dateSaved": str(start + timedelta(days=2 * i))}
                     for i, n in enumerate(DEMO_DAYS))


def call_sheet(action, **payload):
    """Call the JSON API that apps-script/Code.gs already exposes."""
    request = urllib.request.Request(
        st.secrets["APPS_SCRIPT_URL"],
        data=json.dumps({"action": action, **payload}).encode(),
        headers={"Content-Type": "text/plain;charset=utf-8"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if not result.get("ok"):
        raise ValueError(result.get("error") or "The sheet returned an error.")
    return result


def sync(action="state", **payload):
    """Run one sheet call and refresh the board. Returns False if it failed."""
    try:
        with st.spinner("Syncing with Google Sheet…"):
            result = call_sheet(action, **payload)
    except (OSError, ValueError) as err:
        # Never show the raw error: it can contain the private deployment URL.
        print(f"Sheet sync failed: {type(err).__name__}")
        st.error("Could not reach the Google Sheet. Refresh before you retry: "
                 "the change may already be saved.")
        return False
    st.session_state.days = normalize(result["days"])
    st.session_state.sheet_url = result.get("sheetUrl", "")
    if result.get("notice"):
        st.session_state.toast = result["notice"]
    return True


def save(action, day, message, **payload):
    if st.session_state.live:
        if not sync(action, day=day, **payload):
            return
    else:
        cut = payload.get("cut", True)
        st.session_state.days[day].update(
            cut=cut, dateSaved=payload["dateSaved"] if cut else "",
            updatedAt=datetime.now(ZoneInfo("UTC")).isoformat())
    st.session_state.setdefault("toast", message)
    st.rerun()


@st.dialog("Savings day")
def day_dialog(day):
    item = st.session_state.days[day]
    amount = inr(item["amount"])
    st.subheader(f"Day {day} · {amount}")
    if item["cut"]:
        st.success(f"Saved on {pretty(item['dateSaved'])}")
    else:
        st.write(f"Confirm you transferred {amount} into your savings account.")

    default = date.fromisoformat(item["dateSaved"]) if item["dateSaved"] else today()
    saved_on = st.date_input("Date saved", default, format="DD/MM/YYYY")

    if item["cut"]:
        if st.button("Update saved date", type="primary", width="stretch", disabled=not saved_on):
            save("updateDate", day, f"Day {day} date updated", dateSaved=str(saved_on))
        if st.button("Un-cut this day", width="stretch"):
            save("setDay", day, f"Day {day} is open again", cut=False, dateSaved="")
    elif st.button(f"Mark {amount} cut", type="primary", width="stretch", disabled=not saved_on):
        save("setDay", day, f"{amount} saved", cut=True, dateSaved=str(saved_on))


def render_summary(days, saved):
    total = sum(d["amount"] for d in saved)
    with st.container(border=True):
        st.metric("Saved so far", inr(total), f"{total / TARGET:.1%} of {inr(TARGET)}",
                  delta_color="off", delta_arrow="off")
        st.progress(total / TARGET)
        with st.container(horizontal=True, gap="medium"):
            st.markdown(f"**{inr(TARGET - total)}**  \nRemaining", width="content")
            st.markdown(f"**{len(days) - len(saved)} left**  \nOpen days", width="content")
            last = f"{pretty(saved[0]['dateSaved'])} · {inr(saved[0]['amount'])}" if saved else "None yet"
            st.markdown(f"**{last}**  \nLast saved", width="content")


def render_board(days):
    query = st.text_input("Search by amount or day", placeholder="Search ₹ or day…")
    choice = st.pills("Show", ["All", "Open", "Cut", *BANDS], default="All")
    descending = st.toggle("Highest amount first")

    query = query.strip().lower().lstrip("₹d").replace(",", "")
    low, high = BANDS.get(choice, (0, TARGET))
    shown = [d for d in days.values()
             if (query in str(d["day"]) or query in str(d["amount"]))
             and low <= d["amount"] <= high
             and not (choice == "Open" and d["cut"])
             and not (choice == "Cut" and not d["cut"])]
    if not shown:
        st.info("No days match. Clear the search or pick another filter.")
    with st.container(horizontal=True, gap="small", key="board"):
        for d in reversed(shown) if descending else shown:
            if st.button(inr(d["amount"]), key=f"day_{d['day']}", width=96,
                         type="primary" if d["cut"] else "secondary",
                         icon=":material/check:" if d["cut"] else None,
                         help=f"Day {d['day']}" + (f", saved {pretty(d['dateSaved'])}" if d["cut"] else ", open")):
                day_dialog(d["day"])


def render_log(days, saved):
    if not saved:
        st.info("No days cut yet. Mark your first deposit on the board.")
        return
    with st.container(horizontal=True, gap="medium", border=True):
        for month, items in groupby(saved, key=lambda d: d["dateSaved"][:7]):
            items = list(items)
            label = f"{date.fromisoformat(month + '-01'):%b %Y}" if month else "No date"
            st.markdown(f"**{inr(sum(d['amount'] for d in items))}**  \n{label} · {len(items)} cut", width="content")
    st.dataframe(
        [{"Date saved": pretty(d["dateSaved"]), "Day": d["day"], "Amount": inr(d["amount"])} for d in saved],
        hide_index=True, width="stretch",
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Day", "Amount (INR)", "Cut", "Date Saved", "Updated At"])
    writer.writerows([d["day"], d["amount"], d["cut"], d["dateSaved"], d["updatedAt"]] for d in days.values())
    st.download_button("Download CSV", out.getvalue().encode("utf-8-sig"), "365-savings.csv", "text/csv")


def render_sync():
    if st.session_state.live:
        st.success("Connected to your Google Sheet.")
        with st.container(horizontal=True):
            if st.button("Refresh", icon=":material/sync:") and sync():
                st.rerun()
            if st.session_state.get("sheet_url"):
                st.link_button("Open Google Sheet", st.session_state.sheet_url)
            if st.button("Lock"):
                st.session_state.clear()
                st.rerun()
        return

    st.info("This is a demo with sample data. Changes stay in this browser tab and reset when you reload.")
    try:
        configured = bool(st.secrets.get("APPS_SCRIPT_URL")) and bool(st.secrets.get("APP_PASSCODE"))
    except FileNotFoundError:
        configured = False
    if not configured:
        st.caption("Owner: set `APPS_SCRIPT_URL` and `APP_PASSCODE` in the app's secrets to connect a Google Sheet.")
        return
    with st.form("unlock"):
        # autocomplete lets the phone's password manager fill this in.
        passcode = st.text_input("Owner passcode", type="password", autocomplete="current-password")
        if st.form_submit_button("Unlock my pot"):
            # shortcut: the delay only slows guessing, use st.login if the passcode is not long and random.
            time.sleep(1)
            if not hmac.compare_digest(passcode.encode(), str(st.secrets["APP_PASSCODE"]).encode()):
                st.error("Wrong passcode.")
            elif sync():
                st.session_state.live = True
                st.rerun()


def main():
    st.set_page_config("365 Savings Pot", ":material/savings:")
    state = st.session_state
    state.setdefault("live", False)
    if "days" not in state:
        state.days = demo_days()
    if "toast" in state:
        st.toast(state.pop("toast"))

    days = state.days
    saved = sorted((d for d in days.values() if d["cut"]),
                   key=lambda d: (d["dateSaved"], d["updatedAt"], d["day"]), reverse=True)

    with st.container(horizontal=True, vertical_alignment="center"):
        st.header("365 Savings Pot", width="content")
        st.badge("Google Sheet" if state.live else "Demo data", color="green" if state.live else "orange")
    render_summary(days, saved)
    board, log, sheet = st.tabs(["365 Board", f"Saved Dates ({len(saved)})", "Sheet Sync"])
    with board:
        render_board(days)
    with log:
        render_log(days, saved)
    with sheet:
        render_sync()


if __name__ == "__main__":
    main()
