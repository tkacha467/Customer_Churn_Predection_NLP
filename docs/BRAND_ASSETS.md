# VAJRA Techworks Canonical Brand Assets

## Canonical Source of Truth
- **Official Mark**: `vajra_ai/public/assets/images/vajra-icon.png` (234x234 RGBA emerald-green circular twisted ring)
- **Official SVG Favicon**: `vajra_ai/public/favicon.svg` (128x128 SVG wrapping the approved circular mark)

## Synchronized Copies (Zero Runtime Cross-Repo Coupling)
Each repository stores self-contained copies so production builds and runtime services never depend on external repository paths:

1. **`Customer_Churn_Predection_NLP`**
   - `backend/app/core/assets/vajra-icon.png` (loaded by `backend/app/core/brand_assets.py:get_vajra_logo_png` for `cid:vajra-logo` transactional emails and ReportLab PDF receipts)
   - `NastaGhar/frontend/public/vajra-icon.png` & `NastaGhar/frontend/public/favicon.svg`
   - `Digital_Card/frontend/public/vajra-icon.png` & `Digital_Card/frontend/public/favicon.svg`

2. **`QR_Code`**
   - `frontend/public/vajra-icon.png` & `frontend/public/favicon.svg`
   - `frontend/public/icon-192.png` & `frontend/public/icon-512.png` (transparent RGBA PWA icons generated from `vajra-icon.png` preserving aspect ratio)

## Synchronization Rule
Whenever the official mark is updated in `vajra_ai`, copy `vajra-icon.png` and `favicon.svg` to the target paths above, regenerate `icon-192.png` / `icon-512.png` for `QR_Code`, and bump the `?v=` query parameter on favicon/icon links for browser cache invalidation.
