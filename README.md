# Kelvin inbox triage

Rule-based triage of the sample support inbox. The generated CSV is included so the 24 decisions can be reviewed without running the script.

The note to the client is in [NOTE.md](NOTE.md).

Run with Python 3.10 or newer:

```sh
python triage.py
```

This reads `data/client-inbox.json` and writes `output/triage.csv` with one row per email: `id`, `case`, `category`, `route`, `reason`, `draft`, and `data_as_of`. `case` is the normalized ticket ID when one can be extracted; otherwise it is `email:<id>`.

The sample data is invented and committed so it runs as-is. Real client data would never go in the repo.

Rows are ordered by route: `human_urgent`, `human_review`, specialist and `covered_by_latest` rows, then `status_draft`. Inbox order is retained within each group. For a ticket with multiple emails, only the latest email can carry a draft; an earlier draft candidate is marked `covered_by_latest` and points to the later email in `reason`.

Message text is redacted before classification. Ticket ID serves as the case grouping key because this sample has no sender identifiers. Repeated contact about a visit scheduled for the follow-up day routes to `human_urgent`. A draft requires a clear status request, a matching ticket, a supported export status, and no safety, anger, money, or legal cue. The cue lists include common English and Hinglish wording; uncertain messages go to human review. The `data_as_of` column tells the approving agent when the ticket export was taken and to check the live service system before sending. The script makes no API calls.

To run tests:

```sh
python -m pip install -r requirements.txt
python -m pytest
```
