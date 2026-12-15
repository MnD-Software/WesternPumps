"""Connected documents, stage boards and next actions over existing business rules."""
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from app.access_roles import role_matches
from app.db import get_db
from app.deps import get_current_user
from app.models import User, Customer, PurchaseOrder, GoodsReceipt
from app import erp_models as m, erp_advanced_models as a, erp_operations_models as o
from app.routers import erp as e
from app.erp_labels import document_no, labels_for
from app.erp_workspaces import workspace_of, allowed_modules, views, allowed_reports

router=APIRouter(prefix="/api/erp",tags=["Connected workspaces"])
STAGES=("Lead","Qualified","Surveyed","Quoted","Lost")


@router.get("/pipeline")
def pipeline(region: str | None=None, q: str=Query("",max_length=100), stage: str | None=None, limit: int=Query(30,ge=1,le=100),
             db: Session=Depends(get_db),user: User=Depends(get_current_user)):
    e.permit_role(user,e.SALES)
    stmt=e.query(db,user,m.Lead)
    if region:
        e.region_check(user,region,db); stmt=stmt.where(m.Lead.region==region)
    if stage:
        if stage not in STAGES: e.fail("Unknown opportunity stage")
        stmt=stmt.where(m.Lead.stage==stage)
    if q.strip():
        customers=select(Customer.id).where(Customer.tenant_id==e.tenant(db,user),Customer.name.ilike(f"%{q.strip()}%"))
        stmt=stmt.where(or_(m.Lead.title.ilike(f"%{q.strip()}%"),m.Lead.customer_id.in_(customers)))
    columns=[]
    for value in STAGES:
        scoped=stmt.where(m.Lead.stage==value)
        count,total=db.execute(scoped.with_only_columns(func.count(m.Lead.id),func.coalesce(func.sum(m.Lead.estimated_value),0))).one()
        rows=list(db.scalars(scoped.order_by(m.Lead.follow_up_on.is_(None),m.Lead.follow_up_on,m.Lead.id.desc()).limit(limit)))
        columns.append({"stage":value,"count":count,"value":str(e.money(total)),"rows":e.present(db,user,m.Lead,rows)})
    return {"columns":columns,"total":sum(x["count"] for x in columns),"limit":limit,"can_move":user.role in e.SALES}


class FollowUp(BaseModel):
    assigned_to: int
    due_on: date
    note: str=Field(min_length=1,max_length=2000)


@router.post("/leads/{record_id}/follow-up",status_code=201)
def follow_up(record_id: int,payload: FollowUp,db: Session=Depends(get_db),user: User=Depends(get_current_user)):
    e.permit_role(user,e.SALES)
    if not payload.note.strip(): e.fail("Enter the next action")
    lead=e.get(db,user,m.Lead,record_id,True)
    if lead.stage=="Lost": e.fail("Reopen the opportunity before scheduling another follow-up",409)
    target=e.reference(db,user,User,payload.assigned_to)
    if not target.is_active or target.role not in e.SALES or lead.region not in e.regions_for(db,target):
        e.fail("Choose an active sales colleague with access to this region")
    if payload.due_on<e.business_day(): e.fail("Choose today or a future follow-up date")
    existing=db.scalar(e.query(db,user,a.RecordAssignment).where(a.RecordAssignment.entity_type=="leads",a.RecordAssignment.entity_id==lead.id,
                      a.RecordAssignment.assigned_to==target.id,a.RecordAssignment.due_on==payload.due_on,a.RecordAssignment.status=="Open"))
    if existing: e.fail("An open follow-up for this colleague and date already exists",409)
    earliest=db.scalar(e.query(db,user,a.RecordAssignment).with_only_columns(func.min(a.RecordAssignment.due_on)).where(a.RecordAssignment.entity_type=="leads",a.RecordAssignment.entity_id==lead.id,a.RecordAssignment.status=="Open"))
    lead.follow_up_on=min(earliest,payload.due_on) if earliest else payload.due_on
    task=a.RecordAssignment(**e.scope(db,user,lead.region),entity_type="leads",entity_id=lead.id,**payload.model_dump())
    return e.save(db,user,task,"schedule_follow_up",{"lead_id":lead.id,"due_on":str(payload.due_on)})


def brief(db,user,kind,rows):
    return [{"id":x["id"],"title":x.get("title") or x.get("reference") or x.get("document_no"),"document_no":x.get("document_no"),
             "status":x.get("status"),"workspace":workspace_of(user,kind)} for x in e.present(db,user,e.READERS[kind][0],rows)]


@router.get("/connections/{kind}/{record_id}")
def connections(kind: str,record_id: int,db: Session=Depends(get_db),user: User=Depends(get_current_user)):
    row=e.document_entity(db,user,kind,record_id)
    groups=[]
    def add(key,label,condition):
        if key not in e.READERS or user.role not in e.READERS[key][1] or not workspace_of(user,key): return
        model=e.READERS[key][0]
        stmt=e.query(db,user,model).where(condition)
        count=db.scalar(stmt.with_only_columns(func.count(model.id))) or 0
        rows=list(db.scalars(stmt.order_by(model.id.desc()).limit(12)))
        groups.append({"kind":key,"label":label,"count":count,"records":brief(db,user,key,rows)})
    if kind=="leads":
        quotes=select(m.Quotation.id).where(m.Quotation.lead_id==row.id,m.Quotation.tenant_id==row.tenant_id)
        add("site-surveys","Site surveys",o.SiteSurvey.lead_id==row.id)
        add("quotations","Quotations",m.Quotation.lead_id==row.id)
        add("contracts","Contracts",m.Contract.quotation_id.in_(quotes))
    elif kind=="quotations":
        add("leads","Opportunity",m.Lead.id==row.lead_id)
        add("contracts","Contracts",m.Contract.quotation_id==row.id)
    elif kind=="contracts":
        projects=select(m.Project.id).where(m.Project.contract_id==row.id,m.Project.tenant_id==row.tenant_id)
        add("quotations","Source quotation",m.Quotation.id==row.quotation_id)
        add("projects","Projects",m.Project.contract_id==row.id)
        add("contract-bom","Reserved items",a.ContractBom.contract_id==row.id)
        add("invoices","Invoices",m.Invoice.project_id.in_(projects))
    elif kind=="projects":
        add("contracts","Contract",m.Contract.id==row.contract_id)
        for key,label,model in [("milestones","Milestones",m.Milestone),("invoices","Invoices",m.Invoice),("permits","Safety permits",m.Permit),("assets","Installed assets",m.InstalledAsset),("requisitions","Material requests",m.Requisition)]:
            add(key,label,model.project_id==row.id)
    elif kind=="invoices":
        add("projects","Project",m.Project.id==row.project_id)
        add("receipts","Payments",m.Receipt.invoice_id==row.id)
        add("credit-notes","Credit notes",m.CreditNote.invoice_id==row.id)
    elif kind=="requisitions":
        add("vendor-quotes","Supplier offers",m.VendorQuote.requisition_id==row.id)
        if row.project_id: add("projects","Project",m.Project.id==row.project_id)
        if row.purchase_order_id:
            add("supplier-bills","Supplier invoices",m.SupplierBill.purchase_order_id==row.purchase_order_id)
            if role_matches(user.role, {"admin","manager","finance","procurement","store_manager","managing_director"}):
                order=e.reference(db,user,PurchaseOrder,row.purchase_order_id)
                groups.append({"kind":"purchase-orders","label":"Purchase order","count":1,"records":[{"id":order.id,"title":f"PO-{order.id:06d}","status":order.status.value,"workspace":"erp"}]})
    elif kind=="supplier-bills":
        add("requisitions","Material request",m.Requisition.purchase_order_id==row.purchase_order_id)
    elif kind=="milestones":
        add("projects","Project",m.Project.id==row.project_id)
        add("invoices","Invoice",m.Invoice.milestone_id==row.id)
    return {"kind":kind,"id":row.id,"connections":groups}


@router.get("/procurement-tracker")
def procurement_tracker(region: str | None=None,q: str=Query("",max_length=100),page: int=Query(1,ge=1),page_size: int=Query(20,ge=1,le=50),
                        db: Session=Depends(get_db),user: User=Depends(get_current_user)):
    e.permit_role(user,e.READERS["requisitions"][1])
    stmt=e.query(db,user,m.Requisition)
    if region: e.region_check(user,region,db); stmt=stmt.where(m.Requisition.region==region)
    if q.strip(): stmt=stmt.where(m.Requisition.title.ilike(f"%{q.strip()}%"))
    total=db.scalar(stmt.with_only_columns(func.count(m.Requisition.id))) or 0
    requests=list(db.scalars(stmt.order_by(m.Requisition.id.desc()).offset((page-1)*page_size).limit(page_size)))
    ids=[x.id for x in requests]; order_ids=[x.purchase_order_id for x in requests if x.purchase_order_id]
    offers=dict(db.execute(select(m.VendorQuote.requisition_id,func.count()).where(m.VendorQuote.tenant_id==e.tenant(db,user),m.VendorQuote.requisition_id.in_(ids)).group_by(m.VendorQuote.requisition_id)).all()) if ids else {}
    orders={x.id:x for x in db.scalars(select(PurchaseOrder).where(PurchaseOrder.tenant_id==e.tenant(db,user),PurchaseOrder.id.in_(order_ids)))} if order_ids else {}
    receipts={}
    for x in db.scalars(select(GoodsReceipt).where(GoodsReceipt.tenant_id==e.tenant(db,user),GoodsReceipt.purchase_order_id.in_(order_ids))) if order_ids else []:
        receipts.setdefault(x.purchase_order_id,[]).append({"id":x.id,"reference":x.grn_number,"received_at":x.received_at})
    see_bills=user.role in e.READERS["supplier-bills"][1]
    bills={}
    for x in db.scalars(e.query(db,user,m.SupplierBill).where(m.SupplierBill.purchase_order_id.in_(order_ids))) if order_ids and see_bills else []:
        bills.setdefault(x.purchase_order_id,[]).append({"id":x.id,"reference":x.reference,"status":x.status})
    from app.routers.erp_operations import order_lines
    line_totals=order_lines(db,list(orders.values())) if orders else {}
    rows=[]
    for request in requests:
        order=orders.get(request.purchase_order_id)
        got=receipts.get(request.purchase_order_id,[])
        invoices=bills.get(request.purchase_order_id,[])
        next_action="Collect supplier offers" if not order else "Review purchase approval" if request.status!="Approved" else "Receive outstanding goods" if order.status.value!="CLOSED" else "Match supplier invoice" if see_bills and not invoices else "Authorize or settle supplier invoice" if see_bills and any(x["status"]!="Paid" for x in invoices) else "Buying cycle complete" if see_bills else "View received goods"
        remaining_receipt=any(x["to_receive"]>0 for x in line_totals.get(request.purchase_order_id,[]))
        remaining_bill=any(x["to_bill"]>0 for x in line_totals.get(request.purchase_order_id,[]))
        if order and request.status=="Approved":
            if remaining_receipt: next_action="Receive outstanding goods"
            elif see_bills and remaining_bill: next_action="Match remaining accepted goods"
            elif see_bills and any(x["status"]!="Paid" for x in invoices): next_action="Authorize or settle supplier invoice"
            elif see_bills: next_action="Buying cycle complete"
            else: next_action="View received goods"
        if request.status=="Rejected": next_action="Resolve rejected request"
        rows.append({"id":request.id,"title":request.title,"document_no":document_no(request),"region":request.region,"status":request.status,"offers":offers.get(request.id,0),
                     "order_id":order.id if order else None,"order_status":order.status.value if order else None,"receipts":got,"bills":invoices if see_bills else None,"next_action":next_action})
    return {"rows":rows,"total":total,"page":page,"page_size":page_size}


@router.get("/workbench")
def workbench(workspace: str,region: str | None=None,db: Session=Depends(get_db),user: User=Depends(get_current_user)):
    modules=set(allowed_modules(user,workspace)); visible=set(views(user,workspace))
    if region: e.region_check(user,region,db)
    tasks_stmt=e.query(db,user,a.RecordAssignment).where(a.RecordAssignment.assigned_to==user.id,a.RecordAssignment.status=="Open",a.RecordAssignment.entity_type.in_(modules))
    if region: tasks_stmt=tasks_stmt.where(a.RecordAssignment.region==region)
    tasks=list(db.scalars(tasks_stmt.order_by(a.RecordAssignment.due_on,a.RecordAssignment.id).limit(12)))
    today=e.business_day()
    offered=[]
    for task in tasks:
        if task.entity_type not in modules or task.entity_type not in e.READERS: continue
        model,roles=e.READERS[task.entity_type]
        if user.role not in roles or not db.scalar(e.query(db,user,model).where(model.id==task.entity_id)): continue
        offered.append({"id":task.id,"kind":task.entity_type,"record_id":task.entity_id,"note":task.note,"due_on":task.due_on,"overdue":task.due_on<today,"workspace":workspace_of(user,task.entity_type)})
    links=[]
    candidates=[("leads","Sales pipeline"),("contracts","Contracts"),("projects","Projects"),("employees","Employee directory"),("hr-requests","Leave and per diem"),("permits","Safety clearances"),("dispatches","Regional dispatches"),("gate-passes","Gate clearance"),("requisitions","Material requests"),("invoices","Customer invoicing")]
    for key,label in candidates:
        if key in modules: links.append({"label":label,"path":key})
    for key,label in [("stock-planning","Replenishment planning"),("procurement-tracker","Procurement tracker"),("purchase-orders","Purchase orders"),("financial-sign-off","Financial sign-off"),("company-readiness","Company data readiness")]:
        if key in visible: links.append({"label":label,"path":key})
    for key,label in [("support","Account helpdesk"),("system-health","System health"),("region-access","Regional access"),("setup","Company setup")]:
        if key in visible: links.append({"label":label,"path":key})
    if allowed_reports(user,workspace): links.append({"label":"Reports","path":"reports"})
    return {"tasks":offered,"links":links,"today":today,"overdue":sum(x["overdue"] for x in offered)}


@router.get("/sales-assignees")
def sales_assignees(region: str,db: Session=Depends(get_db),user: User=Depends(get_current_user)):
    e.permit_role(user,e.SALES); e.region_check(user,region,db)
    users=list(db.scalars(select(User).where(User.tenant_id==e.tenant(db,user),User.is_active==True,User.role.in_(e.SALES)).order_by(User.full_name)))
    return [{"id":x.id,"name":x.full_name or x.email} for x in users if region in e.regions_for(db,x)]
