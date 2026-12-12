# Third-party code and design references

## Frappe Framework (MIT)

`frontend/src/vendor/frappe/desk-spacing.css` adapts spacing-variable declarations from Frappe Framework:

- Source: https://github.com/frappe/frappe/blob/develop/frappe/public/scss/common/css_variables.scss
- Retrieved: 11 December 2026
- Copyright (c) 2016-2021 Frappe Technologies Pvt. Ltd.
- Licence: `frontend/src/vendor/frappe/LICENSE.txt` (the complete upstream MIT licence).

The React workspace uses these spacing variables. Its components, routing and responsive layout are implemented for Western Pumps.

## ERPNext workflow references

The following public ERPNext sources informed independent implementations of reservation, document history and workflow controls:

- https://github.com/frappe/erpnext
- https://github.com/frappe/erpnext/blob/develop/erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.py
- https://docs.frappe.io/erpnext/workflows
- https://docs.frappe.io/erpnext/stock-settings
- https://docs.frappe.io/erpnext/document-naming-settings

ERPNext is GPL-3.0 licensed. ERPNext application source is not copied into the Western Pumps Python/React code. There is no Frappe runtime dependency or ERPNext database migration. No ERPNext logos are used. This application is independently maintained and is not represented as an official ERPNext distribution.

## PWA platform guidance

Installation and offline behavior follow browser platform guidance:

- https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable
- https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Offline_and_background_operation

The service worker caches public static resources only; private API data, credentials and mutations are excluded.

Operational planning and saved-filter patterns are independently implemented. References: ERPNext Material Request documentation and Odoo Inventory reordering rules; no upstream source code was copied for these additions.
