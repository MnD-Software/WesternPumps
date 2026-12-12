from sqlalchemy.orm import Session
from app.models import User
from test_erp_workflows import env, quote


def test_hr_has_own_context_dashboard_and_no_technician_modules(env):
    client, actor, engine, post = env
    actor["id"] = 6
    r = client.get("/api/erp/context?workspace=hr")
    assert r.status_code == 200
    context = r.json()
    assert set(context["modules"]) == {"employees", "leave-allocations", "hr-requests", "certifications", "perdiem-payments", "closures"}
    assert context["settings"] is None
    assert {x["key"] for x in context["applications"]} == {"hr"}
    dashboard = client.get("/api/erp/dashboard?workspace=hr")
    assert dashboard.status_code == 200
    labels = {x["label"] for x in dashboard.json()["cards"]}
    assert "Active employees" in labels and "Leave awaiting review" in labels
    assert not labels.intersection({"Billed (KES)", "Receivables (KES)", "Projects in progress"})
    assert client.get("/api/erp/context?workspace=crm").status_code == 403
    assert client.get("/api/erp/dashboard?workspace=erp").status_code == 403
    assert client.get("/api/erp/hr/project-closures").status_code == 200
    assert client.get("/api/erp/records/projects").status_code == 200  # permitted shared read-only reporting
    post("projects", {"contract_id": 1, "title": "HR cannot create work orders", "scheduled_start": "2026-12-11T12:00:00Z", "allowance_budget":"10"}, 6, 403)


def test_crm_sales_has_commercial_context_without_hr_and_field_data(env):
    client, actor, engine, post = env
    actor["id"] = 2
    context = client.get("/api/erp/context?workspace=crm").json()
    assert {"leads", "contacts", "quotations", "contracts"}.issubset(context["modules"])
    assert not set(context["modules"]).intersection({"employees", "attendance", "permits", "hr-requests", "dispatches"})
    assert client.get("/api/erp/context?workspace=hr").status_code == 403
    assert client.get("/api/erp/context?workspace=erp").status_code == 403
    dashboard = client.get("/api/erp/dashboard?workspace=crm").json()
    assert any(card["label"] == "Opportunities not yet quoted" for card in dashboard["cards"])
    assert len(next(x for x in dashboard["charts"] if x["key"] == "pipeline")["data"]) == 5
    assert client.get("/api/erp/search?q=employee&workspace=hr").status_code == 403


def test_finance_erp_keeps_quote_margin_approvals_without_crm_hr_apps(env):
    client, actor, engine, post = env
    quotation = quote(env)
    actor["id"] = 3
    context = client.get("/api/erp/context?workspace=erp").json()
    assert {"invoices", "receipts", "quotations", "supplier-bills"}.issubset(context["modules"])
    assert not set(context["modules"]).intersection({"employees", "certifications", "leads", "hr-requests"})
    inbox = client.get("/api/erp/approvals?workspace=erp").json()
    assert any(x["module"] == "quotations" and x["id"] == quotation["id"] for x in inbox)
    assert client.get("/api/erp/context?workspace=crm").status_code == 403
    assert client.get("/api/erp/context?workspace=hr").status_code == 403
    assert client.get("/api/erp/hr/project-closures").status_code == 403


def test_technicians_cannot_open_department_applications_even_by_direct_url(env):
    client, actor, engine, post = env
    actor["id"] = 5
    for key in ["crm", "erp", "hr"]:
        for endpoint in ["context", "dashboard", "approvals"]:
            assert client.get(f"/api/erp/{endpoint}?workspace={key}").status_code == 403
        assert client.get(f"/api/erp/search?q=test&workspace={key}").status_code == 403
    field = client.get("/api/erp/context?workspace=field")
    assert field.status_code == 200
    assert not set(field.json()["modules"]).intersection({"employees", "invoices", "quotations", "receipts"})
    assert client.get("/api/erp/dashboard?workspace=field").status_code == 200


def test_admin_can_choose_distinct_apps_without_mixed_dashboards(env):
    client, actor, engine, post = env
    actor["id"] = 1
    contexts = {key: client.get(f"/api/erp/context?workspace={key}").json() for key in ["crm", "erp", "hr", "field"]}
    assert all(context["workspace"] == key for key, context in contexts.items())
    assert "employees" in contexts["hr"]["modules"] and "employees" not in contexts["erp"]["modules"]
    assert "leads" in contexts["crm"]["modules"] and "leads" not in contexts["hr"]["modules"]
    assert "attendance" not in contexts["erp"]["modules"]
    assert client.get("/api/erp/context?workspace=unknown").status_code == 404


def test_crm_can_create_customer_without_using_admin_or_technician_screens(env):
    client, actor, engine, post = env
    customer = post("crm/customers", {"region":"Mombasa","name":"New CRM company","contact_name":"Sales contact","email":"sales@example.com"}, 2)
    actor["id"] = 2
    dossier = client.get(f"/api/erp/customers/{customer['id']}/workspace")
    assert dossier.status_code == 200
    assert dossier.json()["records"]["contacts"][0]["name"] == "Sales contact"
    assert [(x["action"], x["entity"], x["by"]) for x in dossier.json()["events"]] == [("create", "customers", "Staff 2")]
    post("crm/customers", {"region":"Mombasa","name":"Blocked HR company","contact_name":"Contact"}, 6, 403)
