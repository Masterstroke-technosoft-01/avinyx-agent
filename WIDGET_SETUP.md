# CivicCare AI Widget — Setup & Embed Guide

Embed the **CivicCare AI** glassmorphic 3D widget (**AI Photo Scan**, **File a Complaint**, and **Complaints & Departments Status**) into any external website with two lines of HTML.

---

## 1. Quick Embed (Any HTML Website)

Paste the container `<div>` wherever you want the widget to appear on your page, and add the `<script>` tag before `</body>`:

```html
<!-- 1. Place this where the widget should appear as the user scrolls -->
<div id="civiccare-widget-container" style="scroll-margin-top: 88px;"></div>

<!-- 2. Load the widget script (replace with your hosted widget domain) -->
<script src="https://YOUR_WIDGET_DOMAIN/widget.js" defer></script>
```

> **Local testing:** Use `http://localhost:4000/widget.js` while running locally.

### How It Behaves
- **Auto-Reveal on Scroll:** As soon as the user scrolls `#civiccare-widget-container` into view, the glassmorphic 3D widget smoothly unfolds inside the page — no extra button or popup required.
- **Zero CSS/JS Conflicts:** Uses Shadow DOM + an isolated `<iframe>` so the host website's styles never clash with the widget.
- **Mobile Friendly:** Automatically adapts to narrow screens and supports GPS + camera uploads (`allow="geolocation; camera; microphone"`).

---

## 2. Optional Configuration Attributes

You can customize `widget.js` with `data-*` attributes on the `<script>` tag:

| Attribute | Default | Description |
| :--- | :--- | :--- |
| `data-tab` | `scan` | Starting tab: `scan` (AI Scan), `complaint` (Report), or `board` (Status) |
| `data-target` | `#civiccare-widget-container` | Custom CSS selector for the inline container element |
| `data-base-url` | Script's own origin | Explicitly set the widget server URL if hosting `widget.js` on a CDN |
| `data-auto-open` | `true` | Set to `"false"` if you only want it to open on a button click |
| `data-launcher` | `false` | Set to `"true"` to show a floating corner button (when no inline container is used) |

### Example: Start on the "Report" Tab
```html
<div id="civiccare-widget-container"></div>
<script
  src="https://YOUR_WIDGET_DOMAIN/widget.js"
  data-tab="complaint"
  defer
></script>
```

### Example: Button-Triggered Mode (Optional)
If you ever want a button to open/toggle the widget instead of auto-opening on scroll:
```html
<button data-civic-widget-open>Open CivicCare AI</button>
<div id="civiccare-widget-container"></div>
<script
  src="https://YOUR_WIDGET_DOMAIN/widget.js"
  data-auto-open="false"
  defer
></script>
```
Or via JavaScript:
```js
window.CivicCareWidget.open("scan"); // "scan" | "complaint" | "board"
window.CivicCareWidget.close();
```

---

## 3. Framework Examples

### React / Next.js
```tsx
import Script from "next/script";

export default function CityPage() {
  return (
    <main>
      <div id="civiccare-widget-container" style={{ scrollMarginTop: 88 }} />
      <Script src="https://YOUR_WIDGET_DOMAIN/widget.js" strategy="afterInteractive" />
    </main>
  );
}
```

### WordPress / Webflow / Static CMS
1. Add a **Custom HTML** block where you want the widget to appear and paste:
   ```html
   <div id="civiccare-widget-container" style="scroll-margin-top: 88px;"></div>
   <script src="https://YOUR_WIDGET_DOMAIN/widget.js" defer></script>
   ```
2. Publish or preview the page and scroll down to the block.

---

## 4. Running Locally & Previewing the Demo

From the project root (`c:\Users\Masterstroke\Desktop\Avinyx Agents`):

```powershell
# Start RabbitMQ, FastAPI backend (port 8001), and Next.js frontend (port 4000)
Set-Location "c:\Users\Masterstroke\Desktop\Avinyx Agents"
docker-compose up -d rabbitmq
Start-Process -FilePath ".venv\Scripts\uvicorn.exe" -ArgumentList "app.main:app --host 127.0.0.1 --port 8001 --reload"
Set-Location "c:\Users\Masterstroke\Desktop\Avinyx Agents\frontend"
npm run dev
```

- **Host Website + Widget Demo:** <http://localhost:4000/widget-demo.html>
- **Direct Widget View:** <http://localhost:4000/widget>
- **API Docs (Swagger):** <http://127.0.0.1:8001/docs>

---

## 5. Production Deployment Checklist

1. **Serve over HTTPS:** Browsers require HTTPS for GPS (`navigator.geolocation`) and camera access inside an `<iframe>`.
2. **Frame Permissions (`frontend/next.config.ts`):**
   - `/widget` currently sets `Content-Security-Policy: frame-ancestors *` so any site can embed it.
   - For stricter security in production, replace `*` with your allowed host domains (e.g. `frame-ancestors 'self' https://your-other-site.com`).
3. **CORS (`app/main.py`):**
   - Ensure `CORSMiddleware` allows requests from your deployed frontend/widget domain.
4. **Backend URL (`frontend/next.config.ts`):**
   - Set `BACKEND_URL` in your frontend environment to your deployed FastAPI server URL (defaults to `http://127.0.0.1:8001`).

---

## 6. Widget Files in This Repository

- `frontend/app/widget/page.tsx` — Glassmorphic 3D widget UI with book page-turn tab transitions
- `frontend/public/widget.js` — Embeddable Shadow DOM loader script
- `frontend/app/globals.css` — Glassmorphism, 3D animations, and book page-flip keyframes
- `frontend/proxy.ts` — Allows `/widget` through single-page mode
- `frontend/next.config.ts` — `frame-ancestors` and CORS headers for `/widget` and `/widget.js`
- `frontend/public/widget-demo.html` — Sample external website demonstrating scroll-reveal embedding
