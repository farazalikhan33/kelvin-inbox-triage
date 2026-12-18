**To:** Head of Customer Operations, Kelvin Home Appliances\
**Re:** Support inbox automation, what I can put live on Monday

Hi,

I went through Thursday's inbox (24 emails) and the ticket export. 14 of the 24 are customers asking about their service visit, so I started with that.

## What I built for this

A script that sorts every email into one of these categories:

- Urgent, needs a person now: 6
- Needs a person: 7
- Other teams (accounts, bookings, sales): 3
- Status question with a reply ready: 8 (7 replies, one customer wrote twice)

Security first: Aadhaar and phone numbers are masked before anything else runs.

The replies use the visit date from your tickets, e.g. "Your split AC service visit (SR-40087) is scheduled for 12 Dec, 2–5 pm." 

## What I would not do yet

Auto-reply to every email. 6 of Thursday's emails would have gone wrong with an automatic answer:

- burning smell from a microwave, customer asking if it's safe to use
- technician asked for ₹500 cash
- third leak repair, customer mentions consumer forum
- SR-40112, customer wrote three times because the technician didn't come. The export says "today 10–1", so an auto-reply would have said that at 12:22 while they were still waiting.

Also, I wouldn't send the inbox to an AI model as-is. One email has a customer's Aadhaar number, sent because a technician asked for it. That should stop too.

## What I need from you to improve this system

1. Live ticket status. The 7 am export was already wrong by noon.
2. Who handles refunds, complaints and safety cases.
3. Order/refund data and your FAQs (e.g. installation booking).
4. Should replies go in Hindi? A few customers write in Hinglish.

## Next steps

Monday: your team uses the sorted list and checks each ready reply before sending. We track how often they send it without edits. Email types that almost never need edits can then go out automatically. After that, connect it to the live ticket system.

Faraz
