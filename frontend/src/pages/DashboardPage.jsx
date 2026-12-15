import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import Chart from "chart.js/auto";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Bell,
  ChevronRight,
  Eye,
  EyeOff,
  Plus,
  Send,
  Wallet,
  ArrowDownToLine,
  BadgeCheck,
  CheckCircle2,
  Clock3,
  Search,
} from "lucide-react";
import { AllocationDonut, ErrorBox, Field, Loading, StatusBadge } from "../components/common";
import SetupChecklistModal from "../components/SetupChecklistModal";
import BrandLogo from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { beneficiariesApi, executionsApi, incomeApi, opsApi, rulesApi } from "../services/api";
import { formatDateTime, formatMoney, toMinor } from "../utils/format";

const COLORS = ["#33a9f4", "#111315", "#e0e5e9", "#91d6ff", "#81909a", "#168de0"];
function percent(value, total) { return total > 0 ? Math.max(0, Math.min(100, (value / total) * 100)) : 0; }
function initials(name) { return (name || "?").split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase(); }
function timeGreeting() { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; }

function SetupChecklistBackground({ firstName }) {
  return <div className="setup-checklist-preview-bg">
    <section className="setup-preview-hero"><div className="setup-preview-kicker"><i/>YOUR PAY, MORE PURPOSEFUL</div><div className="setup-preview-greeting"><h1>Good Afternoon, {firstName}!</h1><p>Saturday, December 25th, 2025</p></div><div className="setup-preview-notice"><div><b>◉ Notification</b><span>View ›</span></div><p>Lorem Ipsum is simply dummy text of the printing and typesetting industry.</p></div><div className="setup-preview-actions"><button>Export</button><button>＋ Create Wallet</button></div></section>
    <section className="setup-preview-metrics"><article><small>SALARY ACCOUNT BALANCE</small><b>₦850,000</b><span>Direct deposit via Access Bank PLC</span></article><article><small>Split Allocation</small><b>₦612,500</b><span>72% of Salary</span></article><article><small>Total in Vaults</small><b>₦1,610,000</b><span>4 Target Pockets</span></article><article><small>Next Split Run</small><b>Nov 25, 2026</b><span>Fund Status · Unavailable</span></article></section>
    <section className="setup-preview-lower"><article><small>Salary Allocation &amp; Split Cash Flow</small><div className="setup-preview-bars"><i/><i/><i/><i/><i/></div></article><article><small>Salary Partition</small><div className="setup-preview-donut"/></article></section>
  </div>;
}

function SetupCompleteDashboardPreview() {
  return <div className="setup-complete-viewport"><img src="/setup-complete-dashboard-reference.png" alt="PaySplit dashboard after setup is complete" /></div>;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [summary, setSummary] = useState(null);
  const [beneficiaries, setBeneficiaries] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unread, setUnread] = useState(0);
  const [error, setError] = useState(null);
  const [showNotifications, setShowNotifications] = useState(false);
  const [hideBalance, setHideBalance] = useState(false);
  const [incomeMajor, setIncomeMajor] = useState("");
  const [hepaidAccount, setHePaidAccount] = useState(null);
  const [hepaidIdentityType, setHePaidIdentityType] = useState("bvn");
  const [hepaidIdentityNumber, setHePaidIdentityNumber] = useState("");
  const [hepaidConsent, setHePaidConsent] = useState(false);
  const [hepaidBusy, setHePaidBusy] = useState(false);
  const [hepaidError, setHePaidError] = useState(null);
  const [accountCopied, setAccountCopied] = useState(false);
  const [preview, setPreview] = useState(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [runBusy, setRunBusy] = useState(false);
  const [failedExecutions, setFailedExecutions] = useState([]);
  const [retryingId, setRetryingId] = useState(null);
  const [runMessage, setRunMessage] = useState(null);
  const [showSetupChecklist, setShowSetupChecklist] = useState(() => import.meta.env.DEV && new URLSearchParams(window.location.search).get("setup-checklist") === "1");
  const showSetupDashboardPreview = import.meta.env.DEV && new URLSearchParams(window.location.search).get("setup-dashboard") === "1";
  const setupStepParam = new URLSearchParams(window.location.search).get("setup-step");
  const setupInitialStep = setupStepParam === "link-account" ? 1 : setupStepParam === "wallets" ? 2 : setupStepParam === "recipients" ? 3 : setupStepParam === "rules" ? 4 : 0;
  const chartRef = useRef(null);
  const chartInstance = useRef(null);

  const load = useCallback(async () => {
    setError(null);
    const previewParams = new URLSearchParams(window.location.search);
    if (import.meta.env.DEV && (previewParams.get("setup-dashboard") === "1" || previewParams.get("figmaPreview") === "1" || previewParams.get("setup-checklist") === "1")) {
      setSummary({ available_balance_minor: 85000000, pending_outgoing_minor: 0, currency: "NGN", wallets: [], next_split_date: "28th", kyc_status: "approved", kyc_tier: "tier1_verified", recent_transactions: [], salary: { amount_minor: 85000000, received_at: new Date().toISOString() }, total_allocated_minor: 161000000, allocation_breakdown: [{ destination_type: "wallet", label: "Savings Wallet", amount_minor: 61250000 }, { destination_type: "beneficiary", label: "Recipients", amount_minor: 99750000 }] });
      setBeneficiaries([]);
      setFailedExecutions([]);
      setNotifications([{ id: "figma-preview-notice", title: "Salary split notification", body: "Split ₦47,500 to Emergency wallet account.", read_at: null, created_at: new Date().toISOString() }]);
      setUnread(1);
      return;
    }
    try {
      const [dash, bens, notes, execs] = await Promise.all([
        opsApi.dashboard(),
        beneficiariesApi.list(),
        opsApi.notifications(),
        executionsApi.list().catch(() => ({ items: [] })),
      ]);
      setSummary(dash);
      setBeneficiaries(bens.items || []);
      setNotifications(notes.items || []);
      setUnread((notes.items || []).filter((n) => !n.read_at).length);
      setFailedExecutions(
        (execs.items || []).filter((item) => item.status === "failed" || item.status === "partial")
      );
    } catch (err) { setError(err); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const breakdown = useMemo(() => summary?.allocation_breakdown || [], [summary]);
  const available = summary?.available_balance_minor || 0;
  const salaryAmount = summary?.salary?.amount_minor || 0;
  const allocated = summary?.total_allocated_minor || 0;
  const wallets = summary?.wallets || [];
  const walletAllocated = breakdown.filter((item) => item.destination_type === "wallet").reduce((sum, item) => sum + item.amount_minor, 0);
  const beneficiaryAllocated = breakdown.filter((item) => item.destination_type !== "wallet").reduce((sum, item) => sum + item.amount_minor, 0);
  const firstName = (user?.full_name || "there").split(/\s+/)[0];

  useEffect(() => {
    if (!chartRef.current || !summary) return;
    chartInstance.current?.destroy();
    const rows = breakdown.map((item) => ({ label: item.label, amount: item.amount_minor }));
    if (available > 0) rows.push({ label: "Spend account remainder", amount: available });
    if (!rows.length) rows.push({ label: "Unallocated", amount: 1 });
    chartInstance.current = new Chart(chartRef.current.getContext("2d"), {
      type: "doughnut",
      data: { labels: rows.map((item) => item.label), datasets: [{ data: rows.map((item) => item.amount), backgroundColor: rows.map((_, i) => COLORS[i % COLORS.length]), borderWidth: 4, borderColor: "#fff", hoverOffset: 5 }] },
      options: { responsive: true, maintainAspectRatio: false, cutout: "76%", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (ctx) => ` ${formatMoney(ctx.parsed, summary.currency)} · ${percent(ctx.parsed, salaryAmount).toFixed(1)}%` } } } },
    });
    return () => chartInstance.current?.destroy();
  }, [breakdown, available, salaryAmount, summary]);

  useEffect(() => {
    let active = true;
    incomeApi.hepaidAccount().then((account) => {
      if (active) setHePaidAccount(account);
    }).catch(() => {});
    return () => { active = false; };
  }, []);

  async function onRequestHePaidAccount(event) {
    event.preventDefault();
    setHePaidBusy(true);
    setHePaidError(null);
    try {
      const account = await incomeApi.createHePaidAccount({
        identity_type: hepaidIdentityType,
        identity_number: hepaidIdentityNumber,
        consent_accepted: hepaidConsent,
      });
      setHePaidAccount(account);
      setHePaidIdentityNumber("");
    } catch (err) {
      setHePaidError(err?.message || "Could not request a dedicated account.");
    } finally {
      setHePaidBusy(false);
    }
  }

  async function onRefreshHePaidAccount() {
    setHePaidError(null);
    try {
      setHePaidAccount(await incomeApi.hepaidAccount());
    } catch (err) {
      setHePaidError(err?.message || "Could not refresh account status.");
    }
  }

  async function onCopyHePaidAccount(accountNumber) {
    try {
      await navigator.clipboard.writeText(accountNumber);
      setAccountCopied(true);
      window.setTimeout(() => setAccountCopied(false), 1800);
    } catch {
      setHePaidError("Could not copy the account number. Please select and copy it manually.");
    }
  }

  async function onSimulateAndPreview(event) {
    event.preventDefault();
    if (previewBusy || runBusy) return;
    setPreviewBusy(true);
    setError(null);
    setRunMessage(null);
    try {
      const created = await incomeApi.simulate({ amount_minor: toMinor(incomeMajor) });
      const plan = await rulesApi.preview({ income_amount_minor: created.amount_minor });
      setPreview({ ...plan, income_event_id: created.id });
    } catch (err) {
      setError(err);
    } finally {
      setPreviewBusy(false);
    }
  }
  async function onRunNow() {
    if (!preview || runBusy) return;
    setRunBusy(true);
    setError(null);
    try {
      const created = await executionsApi.create(
        {
          income_event_id: preview.income_event_id,
          expected_total_allocated_minor: preview.total_allocated_minor,
          expected_remaining_minor: preview.remaining_minor,
        },
        `web:${preview.income_event_id}`,
      );
      setRunMessage(`Split finished: ${created.status} — allocated ${formatMoney(created.total_allocated_minor)}.`);
      setPreview(null);
      await load();
    } catch (err) {
      setError(err);
    } finally {
      setRunBusy(false);
    }
  }
  async function onRetryExecution(exec) {
    if (retryingId) return;
    setRetryingId(exec.id);
    setError(null);
    setRunMessage(null);
    try {
      const updated = await executionsApi.retry(exec.id, `retry:${exec.id}:${exec.updated_at || "1"}`);
      setRunMessage(`Retry completed for ${updated.pay_cycle_key}: status is now ${updated.status}.`);
      await load();
    } catch (err) {
      setError(err);
    } finally {
      setRetryingId(null);
    }
  }
  function closeSetupChecklist() {
    setShowSetupChecklist(false);
    navigate(import.meta.env.DEV ? "/dashboard?setup-dashboard=1" : "/dashboard", { replace: true });
  }
  function exportTransactions() {
    const rows = [["Description", "Date", "Type", "Amount", "Status"], ...(summary?.recent_transactions || []).map((t) => [t.description || t.type, t.created_at, t.type, (t.amount_minor / 100).toFixed(2), t.status])];
    const csv = rows.map((row) => row.map((cell) => `"${String(cell ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
    const link = document.createElement("a"); link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); link.download = "paysplit-activity.csv"; link.click(); URL.revokeObjectURL(link.href);
  }
  if (!summary && !error) return <Loading />;

  const latestNotification = notifications[0];
  const latestTransaction = summary?.recent_transactions?.[0];
  const dateLabel = showSetupChecklist ? "Saturday, December 25th, 2025" : new Intl.DateTimeFormat("en-NG", { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date());
  const greeting = showSetupChecklist ? "Good afternoon" : timeGreeting();
  if (showSetupDashboardPreview) return <SetupCompleteDashboardPreview firstName={firstName === "there" ? "Paul" : firstName}/>;

  return (
    <>
    {showSetupChecklist ? <header className="setup-dashboard-nav"><Link className="setup-nav-brand" to="/dashboard"><BrandLogo size="reference" tone="dark"/></Link><nav aria-label="Main navigation"><Link className="active" to="/dashboard">Dashboard</Link><Link to="/transactions">Transactions</Link><Link to="/wallets">My Wallet</Link><Link to="/rules">Split Rules</Link></nav><div className="setup-nav-actions"><button type="button" aria-label="Notifications"><Bell/></button><button type="button" aria-label="Search"><Search/></button><span>{initials(user?.full_name || "Paul")}</span></div></header> : null}
    {showSetupChecklist && import.meta.env.DEV ? <SetupChecklistBackground firstName={firstName}/> : <div className="ps-dashboard">
      <section className="ps-dashboard-hero">
        <div className="ps-dash-glow" aria-hidden="true" />
        <div className="ps-hero-topline"><span className="ps-live-dot" /> YOUR PAY, MORE PURPOSEFUL <button className="ps-hero-bell" type="button" onClick={() => setShowNotifications((v) => !v)} aria-label="Show notifications"><Bell />{unread > 0 ? <i>{unread}</i> : null}</button></div>
        <div className="ps-hero-layout">
          <div className="ps-hero-copy"><h1>{greeting}, {firstName}!</h1><p>{dateLabel}</p></div>
          <div className="ps-hero-notification">
            <div className="ps-notice-heading"><span><Bell /> Notification</span><button type="button" onClick={() => setShowNotifications((v) => !v)}>View <ChevronRight /></button></div>
            <p>{latestNotification?.body || (latestTransaction ? `${latestTransaction.description || "A transaction"} · ${formatMoney(latestTransaction.amount_minor, latestTransaction.currency)}.` : "Your money updates and salary split notifications will appear here.")}</p>
            <div className="ps-notice-dots"><i className="selected" /><i /><i /></div>
          </div>
          <div className="ps-hero-actions"><button type="button" className="ps-outline-action" onClick={exportTransactions}><ArrowDownToLine /> Export</button><button type="button" className="ps-main-action" onClick={() => navigate("/wallets")}><Plus /> Create wallet</button></div>
        </div>
        {showNotifications ? <div className="ps-notice-popover"><div className="ps-notice-popover-title"><b>Notifications</b><span>{unread} unread</span></div>{notifications.length ? notifications.slice(0, 4).map((n) => <div className="ps-notice-row" key={n.id}><span className="ps-notice-icon"><Bell /></span><span><b>{n.title}</b><small>{n.body || "PaySplit account update"}</small></span></div>) : <p className="ps-notice-empty">You’re all caught up.</p>}</div> : null}
      </section>

      <ErrorBox error={error} />
      {runMessage ? <p className="ps-success-note"><CheckCircle2 />{runMessage}</p> : null}

      <div className="ps-dash-top-grid">
        <section className="ps-account-card">
          <div className="ps-account-top"><div><span className="ps-card-kicker">SALARY ACCOUNT BALANCE</span><p className="ps-account-value">{hideBalance ? "••••••" : showSetupChecklist ? "₦850,000" : formatMoney(available, summary?.currency || "NGN")}<button type="button" aria-label={hideBalance ? "Show balance" : "Hide balance"} onClick={() => setHideBalance((v) => !v)}>{hideBalance ? <Eye /> : <EyeOff />}</button></p></div><button className="ps-account-more" type="button" aria-label="Account menu">···</button></div>
          <div className="ps-account-bottom"><span className="ps-card-account-mark">▰</span><span>{summary?.salary ? `Last salary · ${formatDateTime(summary.salary.received_at)}` : "Salary account not linked"}</span><Link to="/verify-identity">Account details <ChevronRight /></Link></div>
          <div className="ps-account-footer"><span className="ps-card-chip" /> PERSONAL ACCOUNT <span className="ps-card-owner">{user?.full_name || "PaySplit member"}</span></div>
        </section>

        <section className="ps-partition-card">
          <div className="ps-card-heading"><div><h2>Salary Partition</h2><p>See how your money is divided</p></div><Link to="/rules">See rules <ChevronRight /></Link></div>
          <div className="ps-partition-body"><div className="ps-partition-chart"><canvas ref={chartRef} aria-label="Salary partition chart" /><div className="ps-chart-center"><small>Spend account<br />remainder</small><b>{formatMoney(available, summary?.currency || "NGN")}</b></div></div><div className="ps-partition-legend"><div><i className="ps-legend-blue"/><span>Wallets</span><b>{formatMoney(walletAllocated, summary?.currency || "NGN")}</b></div><div><i className="ps-legend-dark"/><span>Beneficiaries</span><b>{formatMoney(beneficiaryAllocated, summary?.currency || "NGN")}</b></div></div></div>
        </section>
      </div>

      <Link to="/verify-identity" className="ps-onboarding"><span className="ps-onboarding-icon"><BadgeCheck /></span><span className="ps-onboarding-copy"><b>Complete Onboarding</b><small>Verify your account to unlock splitting and get a dedicated account number.</small></span><ChevronRight /></Link>

      <section className="ps-section-card" style={{ marginTop: 18 }}>
        <div className="ps-card-heading"><div><h2>HePaid salary account</h2><p>Request dedicated NGN account number(s) for incoming salary deposits.</p></div><span className="ps-card-kicker">{hepaidAccount?.status || "NOT SET UP"}</span></div>
        {hepaidAccount?.accounts?.length ? <div className="ps-wallet-grid" style={{ marginTop: 16 }}>
          {hepaidAccount.accounts.map((account) => <article className="ps-wallet-tile" key={`${account.bank_code}-${account.account_number}`}>
            <span className="ps-wallet-copy"><b>{account.bank_name || "Nigerian bank"}</b><small>{account.account_name || hepaidAccount.account_name || user?.full_name} · NGN</small></span>
            <strong style={{ fontSize: 20, letterSpacing: 2 }}>{account.account_number}</strong>
            <button type="button" className="ps-outline-action" onClick={() => onCopyHePaidAccount(account.account_number)}>{accountCopied ? "Copied" : "Copy account number"}</button>
          </article>)}
        </div> : hepaidAccount?.status === "provisioning" ? <div style={{ marginTop: 16 }}><p role="status">HePaid is still provisioning your account. Check again shortly.</p><button type="button" className="ps-outline-action" onClick={onRefreshHePaidAccount}>Refresh status</button></div> : <form onSubmit={onRequestHePaidAccount} style={{ display: "flex", flexWrap: "wrap", alignItems: "end", gap: 14, marginTop: 18 }}>
          <Field label="Identity type"><select className="input" value={hepaidIdentityType} onChange={(event) => setHePaidIdentityType(event.target.value)}><option value="bvn">BVN</option><option value="nin">NIN</option></select></Field>
          <Field label={`${hepaidIdentityType.toUpperCase()} (11 digits)`}><input className="input" type="password" inputMode="numeric" autoComplete="off" maxLength={11} pattern="\d{11}" required value={hepaidIdentityNumber} onChange={(event) => setHePaidIdentityNumber(event.target.value.replace(/\D/g, "").slice(0, 11))} /></Field>
          <label style={{ display: "flex", alignItems: "center", gap: 9, maxWidth: 520 }}><input type="checkbox" checked={hepaidConsent} onChange={(event) => setHePaidConsent(event.target.checked)} required /><span>I consent to HePaid and its account provider using my {hepaidIdentityType.toUpperCase()} to provision this account. The number is sent for provisioning and is not stored by PaySplit.</span></label>
          <button className="ps-main-action" disabled={hepaidBusy || !hepaidConsent || hepaidIdentityNumber.length !== 11}>{hepaidBusy ? "Requesting…" : "Request account"}</button>
          {hepaidError ? <p role="alert" style={{ width: "100%", color: "#b42318" }}>{hepaidError}</p> : null}
        </form>}
      </section>

      <div className="ps-dash-lower-grid">
        <section className="ps-section-card ps-wallets-section"><div className="ps-card-heading"><div><h2>My Wallets</h2><p>Money set aside for what matters</p></div><Link to="/wallets">See all <ChevronRight /></Link></div>
          {wallets.length ? <div className="ps-wallet-grid">{wallets.slice(0, 4).map((wallet) => <Link to="/wallets" className="ps-wallet-tile" key={wallet.wallet_id}><span className="ps-wallet-icon"><Wallet /></span><span className="ps-wallet-copy"><b>{wallet.name}</b><small>Personal wallet</small></span><strong>{formatMoney(wallet.balance_minor, wallet.currency)}</strong><span className="ps-wallet-progress"><i style={{ width: `${wallet.balance_minor > 0 ? Math.min(100, 32 + percent(wallet.balance_minor, Math.max(1, available))) : 0}%` }} /></span></Link>)}</div> : <div className="ps-wallet-empty"><span className="ps-wallet-icon"><Wallet /></span><span><b>No wallets yet</b><small>Create a wallet for savings, bills or a personal goal.</small></span><Link to="/wallets" className="ps-add-wallet"><Plus /> Create wallet</Link></div>}
        </section>
        <section className="ps-section-card ps-transactions-section"><div className="ps-card-heading"><div><h2>Recent Activity</h2><p>Your latest money movements</p></div><Link to="/transactions">View all <ChevronRight /></Link></div>
          {summary?.recent_transactions?.length ? <div className="ps-activity-list">{summary.recent_transactions.slice(0, 4).map((t) => <div className="ps-activity-row" key={t.id}><span className={`ps-activity-icon ${t.status === "success" ? "is-success" : t.status === "failed" ? "is-failed" : "is-pending"}`}>{t.type?.toLowerCase().includes("income") || t.type?.toLowerCase().includes("salary") ? <ArrowDownLeft /> : <ArrowUpRight />}</span><span className="ps-activity-copy"><b>{t.description || t.type}</b><small>{formatDateTime(t.created_at)}</small></span><span className="ps-activity-amount">{formatMoney(t.amount_minor, t.currency)}<StatusBadge status={t.status} /></span></div>)}</div> : <div className="ps-no-activity"><Clock3 /><b>No activity yet</b><small>When your salary is split, every movement will show up here.</small></div>}
        </section>
      </div>

      <section className="ps-cashflow-card"><div className="ps-card-heading"><div><h2>Salary Allocation &amp; Split Cash Flow</h2><p>A simple view of your latest split</p></div><span className="ps-cashflow-range">This month <ChevronRight /></span></div>
        {breakdown.length ? <div className="ps-flow-list">{breakdown.slice(0, 5).map((item, i) => <div className="ps-flow-row" key={`${item.destination_id}-${item.label}`}><span className="ps-flow-dot" style={{ background: COLORS[i % COLORS.length] }} /><span>{item.label}</span><div className="ps-flow-track"><i style={{ width: `${percent(item.amount_minor, salaryAmount || allocated)}%`, background: COLORS[i % COLORS.length] }} /></div><b>{formatMoney(item.amount_minor, summary?.currency || "NGN")}</b></div>)}</div> : <div className="ps-flow-empty"><div className="ps-flow-illustration"><span /><span /><span /></div><p>Once you add a split rule, your salary cash flow will appear here.</p><Link to="/rules">Set up split rules <ChevronRight /></Link></div>}
      </section>

      {failedExecutions.length ? (
        <section className="ps-section-card" style={{ marginTop: 18 }}>
          <div className="ps-card-heading">
            <div>
              <h2>Splits needing attention</h2>
              <p>Retry failed beneficiary payouts without re-running settled allocations.</p>
            </div>
          </div>
          <div className="ps-activity-list" style={{ marginTop: 12 }}>
            {failedExecutions.slice(0, 3).map((exec) => (
              <div className="ps-activity-row" key={exec.id}>
                <span className="ps-activity-copy">
                  <b>Cycle {exec.pay_cycle_key}</b>
                  <small>{formatMoney(exec.total_allocated_minor, exec.currency)} planned · {formatDateTime(exec.created_at)}</small>
                </span>
                <span className="ps-activity-amount" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <StatusBadge status={exec.status} />
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={retryingId === exec.id}
                    onClick={() => onRetryExecution(exec)}
                  >
                    {retryingId === exec.id ? "Retrying…" : "Retry failed payouts"}
                  </button>
                </span>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className="ps-run-card"><div><h2>Preview a salary split</h2><p>Sandbox only — no real money moves. Review the allocation before confirming.</p></div><form onSubmit={onSimulateAndPreview}><Field label="Income amount (₦)"><input className="input" type="number" min="0.01" step="0.01" required value={incomeMajor} onChange={(e) => setIncomeMajor(e.target.value)} /></Field><button className="ps-main-action" disabled={previewBusy || runBusy}><Send /> {previewBusy ? "Calculating…" : "Record & preview"}</button></form>{preview ? <div className="ps-preview-content"><AllocationDonut allocations={preview.allocations} remainingMinor={preview.remaining_minor} totalMinor={preview.income_amount_minor} /><table className="mt-5 w-full text-sm"><tbody>{preview.allocations.map((a) => <tr key={a.rule_id} className="border-b border-neutral-100"><td className="py-2">{a.label}</td><td className="py-2 text-right tabular-nums">{formatMoney(a.amount_minor)}</td></tr>)}<tr className="font-semibold"><td className="py-2">Remaining in available balance</td><td className="py-2 text-right tabular-nums">{formatMoney(preview.remaining_minor)}</td></tr></tbody></table><button type="button" className="btn-accent mt-4" disabled={runBusy} onClick={onRunNow}>{runBusy ? "Running split…" : "Confirm run"}</button></div> : null}</section>
    </div>}
    {showSetupChecklist ? <SetupChecklistModal onClose={closeSetupChecklist} referencePreview={import.meta.env.DEV} initialStep={import.meta.env.DEV ? setupInitialStep : 0}/> : null}
    </>
  );
}
