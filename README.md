# Service Usage Morning Brief

A small dashboard for quickly checking requests, errors, and recorded service costs over 30 days. It uses Python's standard library and has no package installation step.

## Run locally

You need Python 3.11 or newer.

1. Open PowerShell in this project folder.
2. Run:

   ```powershell
   python server.py
   ```

3. Open <http://127.0.0.1:8000>.
4. Stop the server with **Ctrl+C**.

The server prints its listening address when it starts. If PowerShell says `python` is not recognized, install Python and reopen the terminal.

## Use the dashboard

- Choose a service, date range, or search for a service name or region such as `search` or `ap-south-1`.
- The request total, error rate, cost, chart, and records update together.
- Use **Previous** and **Next** to page through 10 records at a time. Changing a filter returns to page one.
- The theme button switches between dark and light mode and remembers your choice in that browser.
- The health callout compares each service's error rate in the latest 7 days with the 7 days before.

The API is available at <http://127.0.0.1:8000/api/usage>.

## Run tests

From the project folder:

```powershell
python -m unittest -v
```

## Data decisions

- One exact duplicate was removed so it would not double-count.
- `Payments-API` was treated as the same service as `payments-api`.
- Missing p95 latency is shown as missing; the dashboard does not guess a value.
- The dataset has one negative cost but no reason for it. It is kept, marked **Unclassified**, and included in **Net recorded cost**. It may be a credit or correction; the data does not tell us.

## Deploy on Render

The included `render.yaml` describes a free Render web service. To deploy after this project is in a GitHub repository:

1. Sign in to Render and choose **New → Blueprint**.
2. Connect the GitHub repository containing these files.
3. Review the service named `service-usage-morning-brief` and deploy it.
4. Open the public URL shown in the Render dashboard.

Render's free web services sleep after 15 minutes without traffic and can take about a minute to wake on the next request. See [Render's free-service limits](https://render.com/docs/free).

## What I would improve with more time

I would connect a live usage source and confirm whether negative costs are refunds or corrections. Then I would add service-level reliability targets so the warning can be judged against an agreed goal rather than only a recent comparison.
