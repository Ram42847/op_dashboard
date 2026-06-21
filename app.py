import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse

load_dotenv()

OP_URL = os.getenv("OP_URL", "").rstrip("/")
OP_TOKEN = os.getenv("OP_TOKEN", "")
API_BASE = f"{OP_URL}/api/v3"
AUTH = ("apikey", OP_TOKEN)

OPEN_STATUS_IDS = {
    39, 44, 88, 36, 97, 42, 37, 40, 43, 46, 96, 59, 60, 61, 62, 63, 47, 98,
    93, 94, 95, 64, 89, 90, 91, 92, 82, 48, 49, 52, 50, 51, 53, 65, 54, 66,
    67, 68, 57, 69, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 1, 38, 99,
    100, 101,
}
BUG_TYPE_IDS = {7, 19, 38}

app = FastAPI(title="OpenProject Ticket Dashboard")


def op_get(path, params=None):
    resp = requests.get(f"{API_BASE}{path}", auth=AUTH, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def href_id(link):
    if not link:
        return None
    href = link.get("href")
    if not href:
        return None
    m = re.search(r"/(\d+)$", href)
    return int(m.group(1)) if m else None


def href_title(link, default=None):
    if not link:
        return default
    return link.get("title") or default


def paginate(path, params=None, page_size=100, max_results=5000):
    results = []
    offset = 1
    while True:
        p = dict(params or {})
        p["pageSize"] = page_size
        p["offset"] = offset
        data = op_get(path, p)
        elements = data.get("_embedded", {}).get("elements", [])
        results.extend(elements)
        total = data.get("total", len(results))
        if not elements or len(results) >= total or len(results) >= max_results:
            break
        offset += 1
    return results[:max_results]


@app.get("/api/projects")
def get_projects():
    projects = paginate("/projects", {}, page_size=100, max_results=500)
    return [{"id": p["id"], "name": p.get("name", "")} for p in projects]


@app.get("/api/filters")
def get_filters(project_id: int = Query(...)):
    versions_data = op_get(f"/projects/{project_id}/versions")
    versions = [
        {"id": v["id"], "name": v.get("name", "")}
        for v in versions_data.get("_embedded", {}).get("elements", [])
    ]

    types_data = op_get("/types")
    types = [
        {"id": t["id"], "name": t.get("name", "")}
        for t in types_data.get("_embedded", {}).get("elements", [])
    ]

    priorities_data = op_get("/priorities")
    priorities = [
        {"id": pr["id"], "name": pr.get("name", "")}
        for pr in priorities_data.get("_embedded", {}).get("elements", [])
    ]

    filters = [{"project": {"operator": "=", "values": [str(project_id)]}}]
    wp_data = op_get(
        "/work_packages",
        {"filters": json.dumps(filters), "pageSize": 100, "offset": 1},
    )
    elements = wp_data.get("_embedded", {}).get("elements", [])

    assignees = {}
    accountables = {}
    for wp in elements:
        links = wp.get("_links", {})
        a = links.get("assignee") or {}
        aid = href_id(a)
        if aid:
            assignees[aid] = href_title(a, "Unknown")
        r = links.get("responsible") or {}
        rid = href_id(r)
        if rid:
            accountables[rid] = href_title(r, "Unknown")

    return {
        "versions": versions,
        "types": types,
        "priorities": priorities,
        "assignees": [{"id": k, "name": v} for k, v in sorted(assignees.items(), key=lambda x: x[1])],
        "accountables": [{"id": k, "name": v} for k, v in sorted(accountables.items(), key=lambda x: x[1])],
    }


@app.get("/api/tickets")
def get_tickets(
    project_id: int = Query(None),
    version_id: int = Query(None),
    date_from: str = Query(None),
    date_to: str = Query(None),
    assignee_id: int = Query(None),
    accountable_id: int = Query(None),
    type_id: int = Query(None),
    priority_id: int = Query(None),
):
    today = datetime.utcnow().date()
    if not date_to:
        date_to = today.isoformat()
    if not date_from:
        date_from = (today - timedelta(days=7)).isoformat()

    filters = [{"createdAt": {"operator": "<>d", "values": [date_from, date_to]}}]
    if project_id:
        filters.append({"project": {"operator": "=", "values": [str(project_id)]}})
    if version_id:
        filters.append({"version": {"operator": "=", "values": [str(version_id)]}})
    if assignee_id:
        filters.append({"assignee": {"operator": "=", "values": [str(assignee_id)]}})
    if accountable_id:
        filters.append({"responsible": {"operator": "=", "values": [str(accountable_id)]}})
    if type_id:
        filters.append({"type": {"operator": "=", "values": [str(type_id)]}})
    if priority_id:
        filters.append({"priority": {"operator": "=", "values": [str(priority_id)]}})

    params = {"filters": json.dumps(filters)}
    work_packages = paginate("/work_packages", params, page_size=100, max_results=5000)

    total = len(work_packages)
    open_count = 0
    bugs_open_count = 0
    overdue_count = 0

    by_status = Counter()
    by_type = Counter()
    by_priority = Counter()
    by_assignee = Counter()
    by_accountable = Counter()
    by_version = Counter()
    open_by_month = Counter()
    bugs_by_month = Counter()

    today_date = datetime.utcnow().date()
    tickets_out = []

    for wp in work_packages:
        links = wp.get("_links", {})
        status_link = links.get("status") or {}
        type_link = links.get("type") or {}
        priority_link = links.get("priority") or {}
        assignee_link = links.get("assignee") or {}
        responsible_link = links.get("responsible") or {}
        version_link = links.get("version") or {}

        status_id = href_id(status_link)
        status_name = href_title(status_link, "Unknown")
        type_id_val = href_id(type_link)
        type_name = href_title(type_link, "Unknown")
        priority_name = href_title(priority_link, "Unknown")
        assignee_name = href_title(assignee_link, "Unassigned")
        accountable_name = href_title(responsible_link, "Unassigned")
        version_name = href_title(version_link, "No bucket")

        created_at = wp.get("createdAt")
        due_date = wp.get("dueDate")

        is_open = status_id in OPEN_STATUS_IDS
        is_bug = type_id_val in BUG_TYPE_IDS

        if is_open:
            open_count += 1
        if is_open and is_bug:
            bugs_open_count += 1

        is_overdue = False
        if due_date and is_open:
            try:
                due = datetime.fromisoformat(due_date).date()
                if due < today_date:
                    is_overdue = True
                    overdue_count += 1
            except ValueError:
                pass

        by_status[status_name] += 1
        by_type[type_name] += 1
        by_priority[priority_name] += 1
        by_assignee[assignee_name] += 1
        by_accountable[accountable_name] += 1
        by_version[version_name] += 1

        if created_at:
            month = created_at[:7]
            if is_open:
                open_by_month[month] += 1
            if is_bug:
                bugs_by_month[month] += 1

        tickets_out.append(
            {
                "id": wp.get("id"),
                "subject": wp.get("subject"),
                "status": status_name,
                "type": type_name,
                "priority": priority_name,
                "assignee": assignee_name,
                "version": version_name,
                "createdAt": created_at,
                "dueDate": due_date,
                "overdue": is_overdue,
            }
        )

    return {
        "summary": {
            "total": total,
            "open": open_count,
            "bugs_open": bugs_open_count,
            "overdue": overdue_count,
        },
        "by_status": dict(by_status),
        "by_type": dict(by_type),
        "by_priority": dict(by_priority),
        "by_assignee": dict(by_assignee),
        "by_accountable": dict(by_accountable),
        "by_version": dict(by_version),
        "open_by_month": dict(sorted(open_by_month.items())),
        "bugs_by_month": dict(sorted(bugs_by_month.items())),
        "tickets": tickets_out[:500],
    }


@app.get("/")
def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8080, reload=False)
