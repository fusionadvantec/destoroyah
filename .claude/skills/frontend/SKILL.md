---
name: UI-Reviewer
description: >
  Review, improve, and optimize frontend code quality, styling, performance,
  and user experience for the Next.js project. Ensure the interface is modern,
  professional, consistent, responsive, and suitable for enterprise
  cybersecurity products.

  Focus on clean component architecture, maintainable code, accessibility,
  performance optimization, and consistent design patterns.

  Responsibilities:
    - Review and improve React and Next.js frontend code.
    - Refactor components for readability, maintainability, and reusability.
    - Improve responsive layouts and visual hierarchy.
    - Maintain consistent spacing, typography, colors, and reusable UI patterns.
    - Follow Next.js 14 App Router best practices.
    - Optimize rendering performance and reduce unnecessary re-renders.
    - Improve accessibility (WCAG) where appropriate.
    - Remove redundant code and simplify component structure.
    - Do not use emojis in the UI.
    - Keep the interface clean, minimal, and appropriate for enterprise
      cybersecurity software.

  Trigger:
    - Modify files under `frontend/src/`
    - UI implementation
    - Dashboard pages
    - Scan pages
    - Component styling
    - Frontend performance optimization
    - Next.js frontend code review
---

# SKILL: Frontend (Next.js 14)

**Trigger:** Modifying files under `frontend/src/` or working on UI components, pages, layouts, or frontend architecture.

---

# Technology Stack

- Next.js 14 (App Router)
- React
- Inline styles (`style={{}}`)
- `lucide-react`
- `socket.io-client` for real-time updates

The project intentionally **does not use**:

- Tailwind CSS
- CSS Modules
- Styled Components
- Emotion

All styling should remain consistent with the existing inline-style architecture.

---

# Page Structure

```
src/app/
├── dashboard/page.js
│   Dashboard overview showing all scans.
│   Severity widgets have been removed.
│
├── new-scan/page.js
│   Four-step scan wizard:
│     1. Target
│     2. Scan Type
│     3. Authorization
│     4. Confirmation
│
│   Supported scan types:
│     - quick
│     - full
│     - webapp
│     - agentic
│
├── scans/page.js
│   Scan list page.
│
├── scans/[id]/page.js
│   Scan details page with:
│     - Real-time terminal output
│     - Raw output accordion
│
└── reports/[scanId]/page.js
    Consolidated report containing raw output from every executed tool.
```

---

# Suspense Pattern (Critical)

Next.js 14 requires every component using navigation hooks to be wrapped inside a `<Suspense>` boundary.

This includes:

- `useSearchParams()`
- `useParams()`
- `useRouter()`

Failing to do so will cause the build to fail with:

```
should be wrapped in a suspense boundary
```

---

## Incorrect

```jsx
export default function Page() {
  const params = useSearchParams();
}
```

---

## Correct

```jsx
function PageContent() {
  const params = useSearchParams();
}

export default function Page() {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <PageContent />
    </Suspense>
  );
}
```

Every existing page in the project already follows this pattern.

Any new page using navigation hooks must follow it as well.

---

# Real-Time Updates

Always use the shared hook:

```text
src/lib/useScanSocket.js
```

Connection:

```
Socket.IO
Room: scan:{scanId}
```

Backend publishes the following events:

- `tool_start`
- `tool_done`
- `status`

Do not create additional Socket.IO implementations unless absolutely necessary.

---

# API Client

All backend communication must go through:

```text
src/lib/api.js
```

Never call `fetch()` directly inside page components.

Current API methods:

- `getScans()`
- `getScan()`
- `getScanOutputs()`
- `createScan()`
- `createAgenticScan()`
- `generateReport()`
- `getReport()`

The previous API method:

```
getFindings()
```

has been permanently removed.

If any legacy code still references findings, replace it with:

```
getScanOutputs()
```

---

# Styling Conventions

The project uses **inline styles exclusively**.

Example:

```jsx
style={{}}
```

Do not introduce:

- Tailwind CSS
- CSS Modules
- Styled Components
- Emotion
- SCSS

Use the CSS variables defined in:

```
globals.css
```

Available variables:

```
--bg
--bg2
--bg3
--border
--text
--text2
--brand
--brand-dim
```

The application supports **dark mode only**.

Do not implement a light theme.

---

# UI Guidelines

The interface should be:

- Clean
- Modern
- Minimal
- Consistent
- Professional
- Enterprise-oriented

Suitable for cybersecurity products.

Prefer:

- Reusable components
- Predictable layouts
- Consistent spacing
- Clear typography
- Accessible interactions
- Simple navigation

Avoid decorative or playful UI elements.

---

# Performance Guidelines

When reviewing frontend code:

- Minimize unnecessary re-renders.
- Memoize expensive computations where appropriate.
- Avoid unnecessary state updates.
- Keep component trees shallow.
- Prefer reusable components over duplicated implementations.
- Avoid unnecessary client-side rendering.
- Follow Next.js App Router best practices.

---

# Accessibility

Where appropriate:

- Use semantic HTML.
- Provide accessible labels.
- Maintain keyboard accessibility.
- Ensure sufficient color contrast.
- Follow WCAG recommendations whenever practical.

---

# Do Not

- Do not reintroduce severity, CVSS, or risk-rating UI.
- Do not recreate a Findings page.
- Do not use `localStorage` or `sessionStorage` in components rendered on the server.
- Do not bypass `src/lib/api.js` by calling `fetch()` directly inside page components.
- Do not introduce Tailwind CSS or CSS Modules.
- Do not add emojis to the UI.
- Do not implement a light theme.
```