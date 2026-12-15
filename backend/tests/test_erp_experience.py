"""ERP workspace patterns remain scoped and use the real workflow gates."""
from datetime import date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import select
from app import erp_models as m, erp_advanced_models as a
from app.models import User
from test_erp_workflows import env, configure, project, quote


def get(env,path,who=1,status=200):
    client,actor,_,_=env;actor['id']=who
    response=client.get('/api/erp/'+path)
    assert response.status_code==status,response.text
    return response.json()


def post(env,path,body,who=1,status=200):
    client,actor,_,_=env;actor['id']=who
    response=client.post('/api/erp/'+path,json=body)
    assert response.status_code==status,response.text
    return response.json()


def test_pipeline_counts_all_records_and_limits_each_column(env):
    _,_,engine,_=env
    with Session(engine) as db:
        db.add_all(m.Lead(tenant_id=1,region='Mombasa',created_by=2,customer_id=1,title=f'Opportunity {i}',estimated_value=100) for i in range(7))
        db.add(m.Lead(tenant_id=2,region='Mombasa',created_by=1,customer_id=2,title='Other tenant',estimated_value=500))
        db.add(m.Lead(tenant_id=1,region='Western',created_by=9,customer_id=1,title='Other region',estimated_value=300))
        db.commit()
    result=get(env,'pipeline?limit=2',2)
    assert result['total']==7
    lead=result['columns'][0]
    assert lead['count']==7 and len(lead['rows'])==2 and lead['value']=='700.00'
    assert get(env,'pipeline',5,403)['detail']
    assert get(env,'pipeline?region=Western',2,403)['detail']


def test_stage_moves_require_loss_reason_and_reject_stale_state(env):
    client,actor,engine,_=env
    with Session(engine) as db:
        row=m.Lead(tenant_id=1,region='Mombasa',created_by=2,customer_id=1,title='Stage test')
        db.add(row);db.commit();lead=row.id
    post(env,f'leads/{lead}/stage',{'stage':'Qualified','expected_stage':'Lead'},2)
    post(env,f'leads/{lead}/stage',{'stage':'Surveyed','expected_stage':'Lead'},2,409)
    post(env,f'leads/{lead}/stage',{'stage':'Lost','expected_stage':'Qualified'},2,422)
    post(env,f'leads/{lead}/stage',{'stage':'Lost','expected_stage':'Qualified','lost_reason':'Customer deferred the project'},2)
    with Session(engine) as db:
        assert db.get(m.Lead,lead).lost_reason=='Customer deferred the project'
    post(env,f'leads/{lead}/stage',{'stage':'Lead','expected_stage':'Lost'},2)
    with Session(engine) as db: assert db.get(m.Lead,lead).lost_reason==''


def test_follow_up_is_assigned_scoped_and_completion_clears_next_contact(env):
    _,_,engine,_=env
    with Session(engine) as db:
        row=m.Lead(tenant_id=1,region='Mombasa',created_by=2,customer_id=1,title='Contact customer')
        db.add(row);db.commit();lead=row.id
    due=str(date.today()+timedelta(days=2))
    task=post(env,f'leads/{lead}/follow-up',{'assigned_to':2,'due_on':due,'note':'Confirm survey appointment'},2,201)
    post(env,f'leads/{lead}/follow-up',{'assigned_to':2,'due_on':due,'note':'Duplicate'},2,409)
    post(env,f'leads/{lead}/follow-up',{'assigned_to':9,'due_on':due,'note':'Wrong region'},2,422)
    board=get(env,'workbench?workspace=crm',2)
    assert any(x['id']==task['id'] for x in board['tasks'])
    post(env,f"assignments/{task['id']}/complete",{},2)
    with Session(engine) as db: assert db.get(m.Lead,lead).follow_up_on is None


def test_connection_counts_preserve_source_links_and_permissions(env):
    p=project(env)
    with Session(env[2]) as db:
        contract=db.get(m.Contract,p['contract_id']);quote_id=contract.quotation_id
    data=get(env,f'connections/quotations/{quote_id}',2)
    contract=next(x for x in data['connections'] if x['kind']=='contracts')
    assert contract['count']==1 and contract['records'][0]['id']==p['contract_id']
    get(env,f'connections/quotations/{quote_id}',9,404)
    get(env,f'connections/quotations/{quote_id}',5,403)
    hr=get(env,f"connections/projects/{p['id']}",6)
    assert all(x['kind'] not in ['invoices','contracts','leads'] for x in hr['connections'])


def test_losing_opportunity_cancels_pending_follow_ups(env):
    with Session(env[2]) as db:
        lead=m.Lead(tenant_id=1,region='Mombasa',created_by=2,customer_id=1,title='Lost work')
        db.add(lead);db.commit();id=lead.id
    task=post(env,f'leads/{id}/follow-up',{'assigned_to':2,'due_on':str(date.today()),'note':'Check acceptance'},2,201)
    post(env,f'leads/{id}/stage',{'stage':'Lost','lost_reason':'Budget cancelled'},2)
    with Session(env[2]) as db:
        assert db.get(a.RecordAssignment,task['id']).status=='Cancelled'
        assert db.get(m.Lead,id).follow_up_on is None
    assert not get(env,'workbench?workspace=crm',2)['tasks']


def test_procurement_tracker_and_workbench_exclude_foreign_and_unauthorized_data(env):
    configure(env)
    req=post(env,'requisitions',{'region':'Mombasa','title':'Pump seals','lines':[{'part_id':1,'quantity':2}]},1,201)
    data=get(env,'procurement-tracker',3)
    row=next(x for x in data['rows'] if x['id']==req['id'])
    assert row['offers']==0 and row['order_id'] is None and row['next_action']=='Collect supplier offers'
    get(env,'procurement-tracker',5,403)
    get(env,'workbench?workspace=hr',2,403)
    hr=get(env,'workbench?workspace=hr',6)
    assert not any(x['path'] in ['leads','invoices','procurement-tracker'] for x in hr['links'])
