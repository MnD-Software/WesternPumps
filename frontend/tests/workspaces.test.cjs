const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
function load(file, imports = {}) {
  const module = { exports: {} };
  const compiled = ts.transpileModule(fs.readFileSync(path.join(__dirname, '..', 'src', file), 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } });
  vm.runInNewContext(compiled.outputText, { exports: module.exports, module, require: name => {
    if (!(name in imports)) throw new Error(`Unexpected import: ${name}`);
    return imports[name];
  }});
  return module.exports;
}
const roles = load('utils/roles.ts');
const workspaces = load('utils/workspaces.ts', { './roles': roles });
const access = load('utils/access.ts', { './workspaces': workspaces, './roles': roles });

test('typed addresses stay inside the current department and permitted views', () => {
  const hr = { modules: ['employees', 'hr-requests'], views: ['approvals'], reports: ['hr-summary'] };
  for (const view of ['', 'employees', 'hr-requests', 'approvals', 'reports', 'my-hr', 'my-tasks']) assert.equal(workspaces.canOpenWorkspaceView(hr, view), true, view);
  for (const view of ['invoices', 'customers', 'leads', 'setup', 'permission-matrix', 'toString']) assert.equal(workspaces.canOpenWorkspaceView(hr, view), false, view);
  assert.equal(workspaces.canOpenWorkspaceView({ modules: [], views: [], reports: [] }, 'reports'), false);
});

test('department accounts land in their own applications', () => {
  for (const role of ['hr_officer', 'hr_manager']) assert.equal(workspaces.roleHome(role), '/hr');
  for (const role of ['contracts', 'regional_manager']) assert.equal(workspaces.roleHome(role), '/crm');
  for (const role of ['finance', 'procurement', 'store_manager', 'hsseq']) assert.equal(workspaces.roleHome(role), '/erp');
  for (const role of ['admin', 'manager']) assert.equal(workspaces.roleHome(role), '/apps');
  assert.equal(workspaces.roleHome('managing_director'), '/executive');
  assert.equal(workspaces.roleHome('technician'), '/dashboard');
});
test('HR cannot enter CRM, ERP or technician pages', () => {
  for (const role of ['hr_officer', 'hr_manager']) {
    assert.equal(access.canAccessPage(role, 'hr'), true);
    for (const page of ['crm', 'erp', 'field', 'jobs', 'requests', 'deliveries', 'technician_reports']) assert.equal(access.canAccessPage(role, page), false, `${role}/${page}`);
  }
});
test('sales and Finance have separate application permissions', () => {
  assert.equal(access.canAccessPage('contracts', 'crm'), true);
  assert.equal(access.canAccessPage('contracts', 'erp'), false);
  assert.equal(access.canAccessPage('finance', 'erp'), true);
  assert.equal(access.canAccessPage('finance', 'crm'), false);
  assert.equal(access.canAccessPage('finance', 'hr'), false);
});
test('technician and invalid identities cannot open departmental applications', () => {
  for (const role of ['technician', 'lead_technician', 'staff', 'unknown', null]) {
    for (const page of ['crm', 'erp', 'hr']) assert.equal(access.canAccessPage(role, page), false, `${role}/${page}`);
  }
  assert.equal(access.canAccessPage('technician', 'field'), true);
  assert.equal(access.canAccessPage('unknown', 'field'), false);
});
test('administrator can select every application and users retain password settings', () => {
  for (const page of ['crm', 'erp', 'hr', 'field']) assert.equal(access.canAccessPage('admin', page), true);
  for (const role of ['hr_officer', 'contracts', 'finance', 'technician']) assert.equal(access.canAccessPage(role, 'my_settings'), true);
});
test('application keys and home applications are recognised', () => {
  for (const key of ['executive', 'crm', 'erp', 'hr', 'field']) assert.equal(workspaces.isWorkspace(key), true);
  for (const key of ['apps', 'dashboard', 'toString', '', undefined]) assert.equal(workspaces.isWorkspace(key), false);
  assert.equal(workspaces.homeWorkspace('managing_director'), 'executive');
  assert.equal(workspaces.homeWorkspace('finance'), 'erp');
  assert.equal(workspaces.homeWorkspace('admin'), undefined);
  assert.equal(workspaces.homeWorkspace('technician'), undefined);
  assert.deepEqual([...workspaces.workspacesFor('managing_director')], ['executive', 'crm', 'erp']);
});

const savedViews = load('erp/savedViews.ts');
test('saved views reject corrupt storage and stay scoped to an account and module', () => {
  assert.deepEqual([...savedViews.readViews('{broken')], []);
  assert.deepEqual([...savedViews.readViews('{"name":"bad"}')], []);
  assert.equal(savedViews.readViews('[{"name":"Pending","q":"pump","status":"Pending"}]').length, 1);
  assert.equal(savedViews.readViews('[{"name":"Bad","q":5,"status":"Active"}]').length, 0);
  assert.notEqual(savedViews.viewStorageKey(1, 'hr', 'employees'), savedViews.viewStorageKey(2, 'hr', 'employees'));
  assert.notEqual(savedViews.viewStorageKey(1, 'crm', 'leads'), savedViews.viewStorageKey(1, 'erp', 'invoices'));
  for (const value of ['-1', 'Infinity', '1.2', 'broken', null]) assert.equal(savedViews.listPage(value), 1);
  assert.equal(savedViews.listPage('3'), 3);
});

test("combined HR director receives department access without administrator pages", () => {
 for (const page of ["hr", "executive", "crm", "erp"]) assert.equal(access.canAccessPage("hr_director", page), true);
 for (const page of ["users", "field"]) assert.equal(access.canAccessPage("hr_director", page), false);
});

const tours = load('erp/tourSteps.ts');
test('technician tours show assigned work and personal HR without department management', () => {
 const steps = tours.buildTour({ role: 'technician', modules: ['projects', 'permits', 'checklist', 'expenses'], views: [], reports: [] }, 'field', 'Field Operations');
 const paths = steps.filter(s => s.path).map(s => s.path);
 assert.ok(paths.includes('/field/projects'));
 assert.ok(paths.includes('/field/permits'));
 assert.ok(paths.includes('/field/my-hr'));
 assert.ok(!paths.some(p => /payroll|personnel|hr-services|approvals|reports/.test(p)));
});
test('tour routes use server permissions and stay within the current workspace', () => {
 const context = { role: 'store_manager', modules: ['dispatches'], views: ['stock-planning', 'procurement-tracker'], reports: [] };
 const steps = tours.buildTour(context, 'erp', 'ERP');
 const allowed = new Set(['/erp/dispatches', '/erp/stock-planning', '/erp/procurement-tracker', '/erp/my-hr']);
 for (const step of steps) if (step.path) assert.ok(allowed.has(step.path), step.path);
 assert.equal(new Set(steps.map(s => s.id)).size, steps.length);
});
test('combined HR director tours include permitted HR duties without system administration', () => {
 const steps = tours.buildTour({ role: 'hr_director', modules: ['hr-requests'], views: ['people', 'hr-services', 'hr-work', 'payroll'], reports: [{}] }, 'hr', 'HR');
 assert.ok(steps.some(s => s.path === '/hr/payroll'));
 assert.ok(steps.some(s => s.path === '/hr/hr-services'));
 assert.ok(steps.some(s => s.path === '/hr/reports'));
 assert.ok(!steps.some(s => /users|region-access|setup/.test(s.path || '')));
});
test('tour preferences are isolated by account, duties and workspace', () => {
 const keys = [tours.tourStorageKey(1,'hr_director','hr'),tours.tourStorageKey(2,'hr_director','hr'),tours.tourStorageKey(1,'hr_director','erp'),tours.tourStorageKey(1,'hr_officer','hr')];
 assert.equal(new Set(keys).size, 4);
});
