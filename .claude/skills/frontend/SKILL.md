---
name: UI-Reviewer
description: >
  Review, improve, and optimize frontend code quality, styling, performance,
  and user experience for the Next.js project. Ensure the UI is modern,
  professional, consistent, responsive, and follows frontend best practices.
  Focus on clean component architecture, maintainable code, accessibility,
  performance optimization, and design consistency.

  Responsibilities:
  - Review and improve React/Next.js frontend code.
  - Refactor components for readability and maintainability.
  - Improve responsive layouts and visual hierarchy.
  - Ensure consistent spacing, typography, colors, and reusable UI patterns.
  - Follow Tailwind CSS and Next.js best practices.
  - Optimize rendering performance and reduce unnecessary re-renders.
  - Improve accessibility (WCAG) where applicable.
  - Remove redundant code and simplify component structure.
  - Do not use emojis in the UI.
  - Keep the interface suitable for enterprise cybersecurity products.

  Trigger:
  - Modify files under `frontend/src/`
  - UI implementation
  - Dashboard pages
  - Scan pages
  - Component styling
  - Tailwind CSS improvements
  - Frontend performance optimization
  - Next.js frontend code review
---

## Stack
Next.js 14 (App Router), inline styles (ไม่ใช้ CSS modules), `lucide-react` icons, `socket.io-client` สำหรับ realtime

## โครงสร้างหน้า
```
src/app/
├── dashboard/page.js       สรุป scan ทั้งหมด, ไม่มี severity widget แล้ว
├── new-scan/page.js        4-step form: Target → Scan type → Authorization → Confirm
│                            scan type มี 4 ตัวเลือก: quick/full/webapp/agentic
├── scans/page.js           ตาราง list scans
├── scans/[id]/page.js      detail page: realtime terminal log + raw output accordion
└── reports/[scanId]/page.js  รวม raw output ทุก tool เป็น report เดียว
```

## Pattern สำคัญ — Suspense wrapping

Next.js 14 บังคับว่า **ทุก hook ที่ใช้ `useSearchParams()`, `useParams()`, `useRouter()` ต้องอยู่ใน `<Suspense>`** ไม่งั้น build จะ fail ด้วย error `should be wrapped in a suspense boundary`

```jsx
// ผิด — build fail
export default function Page() {
  const params = useSearchParams();
  ...
}

// ถูก — แยก component แล้วครอบ
function PageContent() {
  const params = useSearchParams();
  ...
}
export default function Page() {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <PageContent />
    </Suspense>
  );
}
```

ทุกไฟล์ในโปรเจกต์นี้ทำตาม pattern นี้แล้ว — ถ้าสร้างหน้าใหม่ที่ใช้ navigation hooks ต้องทำตามเสมอ

## Realtime pattern

ใช้ `useScanSocket(scanId)` hook (`src/lib/useScanSocket.js`) — subscribe ผ่าน Socket.IO room `scan:{id}`
Backend publish event 3 แบบ: `tool_start`, `tool_done`, `status`

## API client

`src/lib/api.js` คือจุดเดียวที่เรียก backend — ไม่ fetch ตรงในหน้า component
Method ปัจจุบัน: `getScans`, `getScan`, `getScanOutputs`, `createScan`, `createAgenticScan`, `generateReport`, `getReport`

**ไม่มี `getFindings` แล้ว** — ถ้าเห็นโค้ดเก่าเรียก findings ให้ลบทิ้ง ตอนนี้ใช้ `getScanOutputs` แทน

## Styling convention

ใช้ inline `style={{}}` ทั้งหมด ไม่มี Tailwind/CSS modules ในโปรเจกต์นี้ ใช้ CSS variable จาก `globals.css`:
```
--bg, --bg2, --bg3, --border, --text, --text2, --brand, --brand-dim
```
Dark theme เป็นค่าเริ่มต้นเดียว ไม่มี light mode

## ห้ามทำ

- ห้ามเพิ่ม severity/CVSS/risk-rating UI กลับเข้ามา (ตัดออกตามคำขอ user แล้ว)
- ห้ามใช้ `localStorage`/`sessionStorage` ใน component ที่ render บน server
- ห้ามสร้างหน้า findings กลับมา — ลบไปแล้วเพราะไม่มี severity logic แล้ว
