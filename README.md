# OpenProject Ticket Dashboard

A small FastAPI + Chart.js dashboard for visualizing OpenProject work packages
(tickets) by status, type, priority, assignee, accountable, and bucket/version.

## Setup

```bash
pip install -r requirements.txt
```

Edit `.env` and set your real API token:

```
OP_URL=https://project.intermesh.net
OP_TOKEN=your-openproject-api-key
```

You can generate an API key in OpenProject under **My account -> Access tokens
-> API**. The app authenticates with HTTP Basic Auth using username `apikey`
and your token as the password.

## Run

```bash
python3 app.py
```

Then open http://localhost:8080 in your browser.

## How it works

- `GET /api/projects` — lists all projects (paginated, up to 500).
- `GET /api/filters?project_id=75` — returns versions (buckets/sprints),
  types, priorities, and assignees/accountables seen in the first page of
  work packages for that project.
- `GET /api/tickets` — accepts `project_id`, `version_id`, `date_from`,
  `date_to`, `assignee_id`, `accountable_id`, `type_id`, `priority_id` and
  returns aggregated stats plus up to 500 raw tickets. Dates default to the
  last 7 days and filter on `createdAt` using OpenProject's `<>d` (date
  range) operator.
- `GET /` — serves `index.html`.

"Open" tickets are determined by a fixed list of non-closed status IDs, and
"bugs" by a fixed list of bug-related type IDs, both hardcoded in `app.py` to
match this OpenProject instance's workflow configuration. Update those lists
in `app.py` if your instance's statuses/types differ.

## Frontend

`index.html` is a single self-contained page (dark theme, Chart.js via CDN)
with filter dropdowns, 4 summary stat cards, 8 charts, and a searchable
ticket table. On load it fetches projects, picks the first one, loads its
filter options, and generates the dashboard for the last 7 days. Changing the
project reloads the dependent dropdowns; clicking **Generate** re-fetches and
re-renders everything based on the current filters.
