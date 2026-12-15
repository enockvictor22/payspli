# PaySplit — UX/UI Specification

## 1. Design principles

- Trustworthy, calm fintech visual language.
- Clear hierarchy for balances, allocations and execution status.
- Make every money movement understandable before confirmation.
- Never hide failed or partial outcomes.
- Responsive web layouts are the MVP; the future mobile client shares the same product model.
- Every screen includes loading, empty, error and success states.
- Accessible contrast, keyboard operation, readable labels and clear focus states.

## 2. Suggested visual direction

- Primary: deep navy / dark ink for trust and structure.
- Accent: green for confirmed/successful financial actions.
- Warning: amber for pending or attention-needed states.
- Error: red for failed actions.
- Background: soft neutral surface; cards use clear borders and restrained shadows.
- Typography: modern sans-serif with tabular numerals for money.
- Use NGN formatting consistently, e.g. `₦600,000.00`.

These are design recommendations, not supplied Talent Nation brand rules. Replace them if official brand assets are provided.

## 3. Main navigation

**Web:** Dashboard · Split Rules · Beneficiaries · Wallets · Transactions · Settings

**Mobile:** per Scope §7 the native mobile app is the separate Mobile Engineer track (same API, same product model) — it is not part of this Full-Stack repo, whose client is the responsive web app below. For that track, bottom navigation is Home, Rules, Activity and Profile, with secondary items under Profile/More; no mobile-specific wireframes exist in this pack — do not treat the web wireframes below as mobile designs.

## 4. Low-fidelity wireframes

### A. Sign in

```text
+------------------------------------------------+
| PaySplit                                       |
|                                                |
| Welcome back                                   |
| Email address  [________________________]      |
| Password       [________________________]      |
| [ Sign in ]                                    |
| Forgot password?       Create account          |
+------------------------------------------------+
```

### B. Dashboard

```text
+------------------------------------------------+
| PaySplit                         Notifications  |
|------------------------------------------------|
| Good morning                                   |
| Available balance                              |
| ₦600,000.00                                    |
|                                                |
| [ Next split: 25 Jan ]  [ KYC: Verified ]       |
|                                                |
| Allocation overview                            |
| Tithe       ₦60,000     Mother    ₦100,000      |
| Brother     ₦50,000     Savings   ₦200,000      |
|                                                |
| [ Preview split ]  [ Run now ]                 |
|                                                |
| Recent activity                                |
| Salary received       Successful               |
| Savings allocation    Pending                  |
+------------------------------------------------+
```

> Wireframe B is shown *before* the first split runs: the ₦600,000.00 available balance is the credited income and the allocation overview is the planned preview, not yet executed. After a run, available balance shows the remainder, settled allocations move to activity, and any in-flight provider transfers additionally appear as pending outgoing.

### C. Beneficiaries

```text
+------------------------------------------------+
| Beneficiaries                    [ + Add ]      |
|------------------------------------------------|
| Name          Destination       Status          |
| Mother        Bank account      Active          |
| Brother       Bank account      Active          |
| Ojay Cuisine  Business          Active          |
|                                                |
| Select a row to view/edit details               |
+------------------------------------------------+
```

### D. Split rule builder

```text
+------------------------------------------------+
| Create split rule                               |
|------------------------------------------------|
| Rule name       [________________________]      |
| Destination     [ Select beneficiary/wallet ]   |
| Allocation type ( ) Percentage  ( ) Fixed      |
| Amount / rate   [________________________]      |
| Priority        [________]                      |
| [ Save rule ]                                   |
+------------------------------------------------+
```

### E. Split preview

```text
+------------------------------------------------+
| Review your split                               |
|------------------------------------------------|
| Income amount                     ₦600,000      |
| Tithe (10%)                        ₦60,000      |
| Mother (fixed)                    ₦100,000      |
| Brother (fixed)                    ₦50,000      |
| Savings (fixed)                  ₦200,000      |
|------------------------------------------------|
| Total allocated                  ₦410,000       |
| Remaining                        ₦190,000       |
|                                                |
| [ Edit rules ]              [ Confirm run ]     |
+------------------------------------------------+
```

### F. Transaction history

```text
+------------------------------------------------+
| Transactions                                    |
| [ Date range ] [ Status ] [ Search ]            |
|------------------------------------------------|
| Date       Description       Amount    Status   |
| 25 Jan     Salary received   ₦600,000  Success  |
| 25 Jan     Mother payout     ₦100,000  Pending  |
| 25 Jan     Savings move      ₦200,000  Success  |
|                                                |
| [ Previous ]                         [ Next ]   |
+------------------------------------------------+
```

### G. KYC

```text
+------------------------------------------------+
| Verify your identity                            |
|------------------------------------------------|
| Verification status: Not started                |
| Choose supported identity method                |
| [ Start NIN/BVN verification ]                  |
|                                                |
| Follow provider-hosted verification steps      |
| Complete selfie/liveness check when requested  |
|                                                |
| Status and next action appear here              |
+------------------------------------------------+
```

Use the KYC provider's supported hosted/SDK flow. Avoid collecting or retaining raw identity documents unless the provider and applicable requirements explicitly require it.

## 5. Key user flows

### Registration and onboarding
1. User opens app.
2. User creates account with email/password. (OTP sign-in is in assessment scope and sequenced later — `PRD.md` §5.)
3. System verifies contact details as configured.
4. User enters dashboard with KYC marked incomplete.
5. User can explore setup and create rules (active or inactive; there is no separate "draft rule" state — `is_active` is the only lifecycle flag).
6. User is prompted to complete KYC before money movement.

### KYC
1. User selects Start verification.
2. Backend creates a verification session with the region-selected provider adapter.
3. User completes provider's identity and liveness process.
4. Provider sends a signed callback/webhook.
5. Backend verifies callback authenticity and updates normalized KYC state.
6. User sees approved, rejected or action-required status.

### Add beneficiary
1. User opens Beneficiaries.
2. User selects Add beneficiary.
3. User enters beneficiary name and supported payout details.
4. Backend validates and stores protected details.
5. UI shows masked details and active status.

### Create and preview split
1. User opens Split Rules.
2. User creates fixed or percentage rules.
3. User assigns destination and priority.
4. Backend validates the rules.
5. User previews allocation against an income amount.
6. UI displays per-rule amounts, total allocated and remainder.
7. User saves the configuration.

### Execute a split
1. User selects Run now or scheduler initiates a due cycle.
2. Backend checks authentication, KYC, available income and idempotency.
3. Engine calculates allocations.
4. User confirms the previewed plan; the client sends the preview's expected totals with the run request, and if the server recomputes a different plan it rejects with `PLAN_CHANGED` and the UI re-previews instead of executing (scheduler runs skip this guard).
5. Backend creates execution and ledger journal records.
6. Provider adapter submits sandbox transfers.
7. Webhooks update statuses; reconciliation checks provider state.
8. UI shows success, partial success or failure with transaction detail.
9. Notifications and receipts are sent.

## 6. Reusable UI components

- App shell and responsive navigation
- Balance card
- Status badge
- Allocation row and allocation summary
- Beneficiary card/table
- Form field with inline validation
- Confirmation dialog
- Transaction list and filters
- Empty state, skeleton/loading state and error panel
- Notification item
- Accessible data table and pagination

## 7. Interaction and content rules

- Show currency and amount together.
- Clearly label whether a value is fixed money or a percentage.
- Preview the exact allocation before execution.
- Confirm high-impact actions.
- Never display a transfer as successful until the provider outcome is confirmed/reconciled.
- Explain pending, retrying, failed and partial states in plain language.
- Mask bank/account identifiers in lists and dashboard surfaces.
