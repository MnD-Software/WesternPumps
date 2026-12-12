# Western Pumps implementation review - 12 December 2026

The current working tree includes the expanded departmental applications and operational workflows. This review focuses on theme consistency, departmental routing, list behaviour and regression checks; it is not a production acceptance sign-off.

## Findings and changes

- The global workspace stylesheet replaced the established theme on existing inventory and administration pages. Removed its replacement fonts, surfaces and control overrides. The original `styles.css` owns the shared navy/cyan palette, Space Grotesk/Orbitron typography, glass panels and rounded controls again.
- Department layouts now use those existing tokens for panels, dashboard cards, headers and navigation. The saved light/dark preference remains supported; new sessions default to the original dark theme. Semantic warning, error and disabled states remain explicit.
- Departmental pages previously resolved any recognised module URL after loading the department context. Manual addresses now pass the same module/view restrictions as the department menu. API role, tenant, region and assignment checks remain the data-access authority.
- Clear filters previously retained the global region restriction. It now clears region, search, status and pagination. Changing region resets pagination, so a later page from the previous region does not hide results.
- Module lists now display the result range and total, identify the active region and provide a Refresh control.
- The install splash now uses the original navy background; the public-shell cache version was advanced for the update.
- Chart outlines use a solid theme colour, so restoring gradient panel backgrounds does not create invalid SVG paint values.
- Updated the user guide for the phone navigation drawer, list controls and shared theme.

- Preview builds now use an explicit same-origin API path, avoiding PowerShell empty-environment overrides falling back to a configured deployment. The preview launcher refuses bundles containing a live API address.

## Review and restart

Run `python scripts/preview_workspace.py --build --port 8021` from the repository root. It uses its own fictional SQLite data and keeps sign-in enabled. Preview accounts include `admin@demo.example.com`, `contracts@demo.example.com`, `finance@demo.example.com` and `hr@demo.example.com`; their local-only password is `Preview-2026`.

Open `/apps`, `/crm`, `/erp`, `/hr` or `/workspace-guide` on `http://localhost:8021`. The account menu contains the theme selector and install instructions. Real phone installation requires an HTTPS deployment; a localhost preview is for this computer.

## Validation

Phone navigation uses an opaque themed panel, bounded width and a visible dismiss area. Final browser verification passed on the rebuilt application with no uncaught page errors.

- Backend regression suite: 86 tests passed.
- TypeScript: `npx tsc --noEmit` passed.
- Frontend workspace access tests: 7 passed, including typed departmental addresses.
- Browser checks passed for all five workspaces, original inventory, dark/light switching, filter reset and refresh, HR URL isolation, three departmental sign-ins and phone navigation at 390 px.
- Printable user guide refreshed and checked: six non-empty pages.

The production-mode preview build passed. Vite reports a large existing main bundle and a mixed static/dynamic navigation import; these are non-blocking build warnings and remain performance follow-up work. Automated browser coverage is in `scripts/verify_design_review.py`; screenshots and machine-readable results are stored under ignored `backend/devdata/design-review`.

No production deployment, live-company database changes or native-device installation sign-off is included in this review.
