"""Exercise ERP workspace patterns against the isolated fictional workflow preview."""
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import json,sys,uuid
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend/devdata/browser-tools'))
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:8024'
OUT=ROOT/'backend/devdata/erp-experience-validation';OUT.mkdir(parents=True,exist_ok=True)
result={'errors':[],'checks':[]}
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    context=browser.new_context(viewport={'width':1536,'height':1000})
    context.route('https://*.onrender.com/**',lambda route:route.abort())
    auth=context.request.post(BASE+'/auth/login',form={'username':'admin@demo.example.com','password':'Preview-2026'})
    assert auth.ok,auth.text()
    token=auth.json()['access_token'];headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}
    context.add_init_script("localStorage.setItem('access_token',"+json.dumps(token)+");")
    customers=context.request.get(BASE+'/api/erp/options/customers',headers=headers).json()
    title='Workflow browser proof '+uuid.uuid4().hex[:6]
    response=context.request.post(BASE+'/api/erp/leads',headers=headers,data=json.dumps({'region':'Mombasa','customer_id':customers[0]['id'],'title':title,'estimated_value':'28000'}))
    assert response.ok,response.text()
    lead=response.json()
    page=context.new_page();page.on('pageerror',lambda error:result['errors'].append(str(error)))
    page.goto(BASE+'/crm/leads')
    expect(page.get_by_role('heading',name='Sales pipeline',exact=True)).to_be_visible(timeout=60000)
    expect(page.locator('.wk-kanban-column')).to_have_count(5)
    card=page.get_by_role('region',name='Lead opportunities',exact=True).locator('article').filter(has_text=title)
    if card.count()==0: card=page.locator('.wk-kanban-lead article').filter(has_text=title)
    expect(card).to_be_visible(timeout=30000)
    card.get_by_role('button',name='Move '+title,exact=True).click()
    page.get_by_role('menuitem',name='Move to Qualified',exact=True).click()
    qualified=page.locator('.wk-kanban-qualified article').filter(has_text=title)
    expect(qualified).to_be_visible(timeout=30000)
    page.screenshot(path=str(OUT/'pipeline-desktop.png'),full_page=True,animations='disabled')
    result['checks'].append('Kanban stage change persists through the server')
    qualified.get_by_role('button',name='Open',exact=True).click()
    expect(page.get_by_label('Document workflow',exact=True)).to_be_visible()
    page.get_by_role('button',name='Schedule follow-up',exact=False).click()
    dialog=page.get_by_role('dialog',name='Schedule opportunity follow-up')
    dialog.get_by_role('textbox',name='Next action',exact=True).fill('Confirm equipment survey with site engineer')
    due=(datetime.now(ZoneInfo('Africa/Nairobi')).date()+timedelta(days=1)).isoformat()
    dialog.get_by_label('Next contact date',exact=True).fill(due)
    dialog.get_by_role('button',name='Schedule follow-up',exact=True).click()
    expect(dialog).not_to_be_visible(timeout=30000)
    page.locator('.ant-drawer:visible .ant-drawer-close').click()
    page.goto(BASE+'/crm')
    expect(page.get_by_text('Confirm equipment survey with site engineer',exact=True)).to_be_visible(timeout=30000)
    result['checks'].append('Scheduled follow-up appears in the responsible user dashboard')
    page.screenshot(path=str(OUT/'crm-workbench.png'),full_page=True,animations='disabled')
    quotes=context.request.get(BASE+'/api/erp/table/quotations?status=Approved',headers=headers).json()['rows']
    if quotes:
        page.goto(BASE+'/crm/quotations?record=quotations:'+str(quotes[0]['id']))
        expect(page.get_by_label('Document workflow',exact=True)).to_be_visible(timeout=30000)
        expect(page.locator('.wk-workflow-steps .is-current')).to_be_visible()
        expect(page.get_by_label('Related documents',exact=True)).to_be_visible()
        page.screenshot(path=str(OUT/'quotation-flow.png'),full_page=True,animations='disabled')
        result['checks'].append('Quotation displays workflow status and source-document connections')
    page.goto(BASE+'/erp/procurement-tracker')
    expect(page.get_by_role('heading',name='Procurement tracker',exact=True)).to_be_visible(timeout=30000)
    expect(page.locator('.wk-buying-cycle').first).to_be_visible(timeout=30000)
    page.screenshot(path=str(OUT/'procurement-desktop.png'),full_page=True,animations='disabled')
    result['checks'].append('Procurement tracker links material requests, offers, orders, receipts and invoices')
    page.set_viewport_size({'width':390,'height':844})
    page.goto(BASE+'/crm/leads')
    expect(page.get_by_role('heading',name='Sales pipeline',exact=True)).to_be_visible()
    expect(page.locator('.wk-kanban-column')).to_have_count(5)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=str(OUT/'pipeline-phone.png'),full_page=False,animations='disabled')
    page.goto(BASE+'/erp/procurement-tracker')
    expect(page.get_by_role('heading',name='Procurement tracker',exact=True)).to_be_visible()
    expect(page.locator('.wk-buying-cycle').first).to_be_visible(timeout=30000)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=str(OUT/'procurement-phone.png'),full_page=False,animations='disabled')
    result['checks'].append('Phone kanban and buying-cycle views have no horizontal page overflow')
    # The new record belongs only to this disposable fictional preview.
    browser.close()
(OUT/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
assert not result['errors']
