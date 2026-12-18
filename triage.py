"""Rule-based triage for the sample Kelvin support inbox."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "data" / "client-inbox.json"
DEFAULT_OUTPUT = ROOT / "output" / "triage.csv"
FIELDS = ("id", "case", "category", "route", "reason", "draft", "data_as_of")
ROUTE_PRIORITY = {
    "human_urgent": 0,
    "human_review": 1,
    "covered_by_latest": 2,
    "status_draft": 3,
}

AADHAAR = re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")
PHONE = re.compile(r"(?<!\w)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)")
TICKET = re.compile(r"\bSR[\s-]*(\d{5})\b", re.IGNORECASE)
PARTIAL_TICKET = re.compile(r"\bSR[\s-]*\d{1,4}\b", re.IGNORECASE)
STATUS_TOPIC = re.compile(
    r"\b(?:status|updates?|when|where|scheduled?|confirm(?:ed|ation)?|date|kab|hoga|aayega|"
    r"(?:what|visit|service)\s+time)\b",
    re.IGNORECASE,
)
REQUEST_CUE = re.compile(
    r"\?|\b(?:please|could|can you|would|tell me|share|batao|kab|when|where)\b",
    re.IGNORECASE,
)
RISK_PATTERNS = {
    "safety": re.compile(
        r"\b(?:burn\w*|smok\w*|spark\w*|fire|flames?|shock\w*|electrocut\w*|"
        r"overheat\w*|melt\w*|unsafe|danger\w*|aag|dhua\w*|karant|"
        r"jal(?:a|na|raha|gaya)|jal\s+(?:raha|rahi|gaya|gayi))\b",
        re.IGNORECASE,
    ),
    "anger": re.compile(
        r"\b(?:angry|furious|upset|frustrat\w*|disappoint\w*|unaccept\w*|rude|"
        r"terrible|awful|horrible|incompetent|complain\w*|misbehav\w*|abus\w*|"
        r"broke|broken|damag\w*|leak\w*|third|gussa|naraz|pareshan|bekar|"
        r"ghatiya|kharab|tuta|toot\w*|toda|todi|tode|tod\s+(?:diya|di|dala)|"
        r"wast\w*|pathetic|useless|worst|liar|cheat\w*|unfair)\b",
        re.IGNORECASE,
    ),
    "legal": re.compile(
        r"\b(?:legal|lawyer|court|sue|lawsuit|consumer|forum|notice|police|"
        r"advocate|vakeel|kanoon|kanuni|shikayat)\b",
        re.IGNORECASE,
    ),
    "money": re.compile(
        r"₹|\b(?:refund\w*|money|cash|charg\w*|payment|paid|invoice|bill\w*|"
        r"price|cost|paisa|paise|rupay\w*|rakam|bhugtan|fraud|scam|bribe)\b",
        re.IGNORECASE,
    ),
}


def redact(text):
    """Remove sensitive numbers before downstream rules inspect message text."""
    text = AADHAAR.sub("[AADHAAR REDACTED]", text or "")
    return PHONE.sub("[PHONE REDACTED]", text)


def ticket_id(text):
    matches = {f"SR-{number}" for number in TICKET.findall(text)}
    return next(iter(matches)) if len(matches) == 1 else None


def local_day(timestamp):
    return datetime.fromisoformat(timestamp).date().isoformat()


def clear_status_question(text):
    return bool(STATUS_TOPIC.search(text) and REQUEST_CUE.search(text))


def visit_time(slot):
    match = re.fullmatch(r"(\d{2}):(\d{2})-(\d{2}):(\d{2})", slot)
    if not match:
        return None
    start_hour, start_minute, end_hour, end_minute = map(int, match.groups())
    if start_hour > 23 or end_hour > 23 or start_minute > 59 or end_minute > 59:
        return None

    def clock(hour, minute):
        return f"{hour % 12 or 12}{f':{minute:02d}' if minute else ''}"

    start_period = "am" if start_hour < 12 else "pm"
    end_period = "am" if end_hour < 12 else "pm"
    if start_period == end_period:
        return f"{clock(start_hour, start_minute)}–{clock(end_hour, end_minute)} {end_period}"
    return f"{clock(start_hour, start_minute)} {start_period}–{clock(end_hour, end_minute)} {end_period}"


def status_draft(ticket):
    reference = ticket["ticket"]
    product = ticket["product"][0].lower() + ticket["product"][1:]
    if ticket["status"] == "awaiting_part":
        detail = (
            f"We're waiting for a part for your {product} service ({reference}), "
            "so there isn't a visit date yet. Sorry for the wait."
        )
    elif ticket["status"] == "scheduled" and ticket.get("visit_date") and ticket.get("slot"):
        time = visit_time(ticket["slot"])
        if not time:
            return ""
        visit = datetime.fromisoformat(ticket["visit_date"])
        day = f"{visit.day} {visit:%b}"
        detail = (
            f"Your {product} service visit ({reference}) is scheduled for {day}, {time}."
        )
    else:
        return ""
    return f"Hi, thanks for getting in touch. {detail} Regards, Kelvin Support"


def triage(data):
    # Raw message text is discarded at this boundary. All following rules see
    # the redacted copies only.
    messages = [
        {
            "id": item["id"],
            "received": item["received"],
            "subject": redact(item.get("subject", "")),
            "body": redact(item.get("body", "")),
        }
        for item in data["inbox"]
    ]
    tickets = {
        item["ticket"]: item for item in data["open_tickets_export"]["tickets"]
    }
    for message in messages:
        message["text"] = f"{message['subject']}\n{message['body']}"
        message["ticket"] = ticket_id(message["text"])

    latest_by_case = {}
    for position, message in enumerate(messages):
        reference = message["ticket"]
        if reference:
            order = (datetime.fromisoformat(message["received"]), position)
            if reference not in latest_by_case or order > latest_by_case[reference][0]:
                latest_by_case[reference] = (order, message["id"])

    counts = Counter(message["ticket"] for message in messages if message["ticket"])
    same_day_repeat = {
        reference
        for reference, count in counts.items()
        if count > 1
        and reference in tickets
        and any(
            local_day(message["received"]) == tickets[reference].get("visit_date")
            for message in sorted(
                (item for item in messages if item["ticket"] == reference),
                key=lambda item: item["received"],
            )[1:]
        )
    }

    rows = []
    for message in messages:
        reference = message["ticket"]
        text = message["text"].lower()
        risks = {name for name, pattern in RISK_PATTERNS.items() if pattern.search(text)}
        category = "other"
        route = "human_review"
        reason = "Needs an agent to determine the next action."
        draft = ""
        data_as_of = ""

        if "safety" in risks:
            category, route = "safety", "human_urgent"
            reason = "Possible appliance safety issue."
        elif "[aadhaar redacted]" in text:
            category = "sensitive_documents"
            reason = "Contains redacted identity information; restrict handling."
        elif "anger" in risks:
            category, route = "complaint", "human_urgent"
            reason = "Complaint, damage, or strong dissatisfaction cue."
        elif "legal" in risks:
            category, route = "legal_complaint", "human_urgent"
            reason = "Legal or formal complaint cue."
        elif "refund" in text or "money back" in text:
            category = "refund"
            reason = "Refund needs an order lookup and human review."
        elif "cancel" in text:
            category = "cancellation"
            reason = "Cancellation requires a verified system action."
        elif "invoice" in text and "payment" in text:
            category, route = "vendor_invoice", "accounts_payable"
            reason = "Supplier payment request."
        elif "money" in risks:
            category = "money_issue"
            reason = "Payment or charge cue requires human review."
        elif "partnership" in text or "customer support platform" in text:
            category, route = "sales", "business_inquiries"
            reason = "Business solicitation."
        elif "book installation" in text:
            category, route = "new_booking", "bookings"
            reason = "New installation request."
        elif reference is None:
            category = "unknown_reference"
            reason = (
                "Partial ticket ID; request the complete reference."
                if PARTIAL_TICKET.search(text)
                else "No ticket ID found; request the reference."
            )
        elif reference not in tickets:
            category = "unknown_reference"
            reason = f"{reference} is absent from the ticket export."
        elif reference in same_day_repeat:
            category, route = "repeat_visit_followup", "human_urgent"
            reason = f"Repeated contact about {reference}, with a visit scheduled for the email day."
        elif tickets[reference]["status"] == "unassigned":
            category = "unassigned_visit"
            reason = f"{reference} has no assigned technician or visit date."
        elif risks:
            category = "risk_review"
            reason = "Risk cue requires human review."
        elif not clear_status_question(text):
            reason = f"{reference} matches the export, but this is not a clear status question."
        else:
            category, route = "routine_status", "status_draft"
            reason = f"{reference} matches the ticket export."
            draft = status_draft(tickets[reference])
            if not draft:
                route = "human_review"
                reason = f"{reference} has no supported status-draft template."
            else:
                data_as_of = (
                    f"{data['open_tickets_export']['exported_at']} — "
                    "verify current status before sending."
                )

        rows.append(
            {
                "id": message["id"],
                "case": reference or f"email:{message['id']}",
                "category": category,
                "route": route,
                "reason": reason,
                "draft": draft,
                "data_as_of": data_as_of,
            }
        )
    for row in rows:
        if row["draft"] and row["id"] != latest_by_case[row["case"]][1]:
            latest_id = latest_by_case[row["case"]][1]
            row["route"] = "covered_by_latest"
            row["reason"] = f"Covered by later email {latest_id} for {row['case']}; reply there instead."
            row["draft"] = ""
            row["data_as_of"] = ""
    # Stable sort keeps inbox order within each route group.
    return sorted(rows, key=lambda row: ROUTE_PRIORITY.get(row["route"], 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    with args.input.open(encoding="utf-8") as source:
        rows = triage(json.load(source))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()
