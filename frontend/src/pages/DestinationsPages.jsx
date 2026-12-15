import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowDownLeft, ArrowDownToLine, ArrowUpRight, Bell, ChevronLeft, ChevronRight, Plus, Search, ShieldCheck, Wallet } from "lucide-react";

import { EmptyState, ErrorBox, Field, Loading, PageHeader, StatusBadge } from "../components/common";
import BrandLogo from "../components/BrandLogo";
import { beneficiariesApi, paymentsApi, walletsApi } from "../services/api";

const PREVIEW_WALLETS = [
  { id: "trip", name: "Dec Trip Fund", category: "Vacation", balance: "₦220,000", target: "₦50,000", progress: 30, accent: "green" },
  { id: "emergency", name: "Emergency Buffer", category: "Emergency", balance: "₦220,000", target: "₦50,000", progress: 75, accent: "orange" },
  { id: "wealth", name: "Wealth Pocket", category: "Investment", balance: "₦220,000", target: "₦50,000", progress: 80, accent: "purple" },
];
const PREVIEW_ACTIVITY = [
  { ref: "PAY-20251025-0001", destination: "Dec Trip Fund Wallet", category: "Savings", direction: "out", amount: "-₦50,000" },
  { ref: "PAY-20251025-0002", destination: "Emergency Buffer Wallet", category: "Emergency", direction: "out", amount: "-₦50,000" },
  { ref: "PAY-20251025-0003", destination: "Dec Trip Fund Wallet", category: "Savings", direction: "out", amount: "-₦50,000" },
  { ref: "PAY-20251025-0004", destination: "Emergency Buffer Wallet", category: "Emergency", direction: "out", amount: "-₦50,000" },
  { ref: "PAY-20251025-0005", destination: "Split from Salary", category: "Salary", direction: "in", amount: "+₦50,000" },
];

function DestinationsReferencePreview({ initialTab = "Wallets" }) {
  const isReferencePreview = import.meta.env.DEV;
  const navigate = useNavigate();
  const [filter, setFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [wallets, setWallets] = useState(PREVIEW_WALLETS);
  const [progress, setProgress] = useState(Object.fromEntries(PREVIEW_WALLETS.map((wallet) => [wallet.id, wallet.progress])));
  const [createOpen, setCreateOpen] = useState(false);
  const [walletName, setWalletName] = useState("");
  const [walletCategory, setWalletCategory] = useState("Emergency");
  const [walletBudget, setWalletBudget] = useState("");
  const [walletAccent, setWalletAccent] = useState("Green");
  const [noTargetAmount, setNoTargetAmount] = useState(false);
  const [message, setMessage] = useState("");
  const rows = PREVIEW_ACTIVITY.filter((row) => (filter === "All" || (filter === "Money in" ? row.direction === "in" : row.direction === "out")) && `${row.ref} ${row.destination} ${row.category}`.toLowerCase().includes(search.toLowerCase()));
  function saveWallet() {
    if (!walletName.trim()) return false;
    const wallet = { id: `custom-${Date.now()}`, name: walletName.trim(), category: walletCategory, balance: "₦0", target: noTargetAmount ? "No target" : walletBudget ? `₦${walletBudget}` : "No target", progress: 0, accent: walletAccent.toLowerCase() };
    setWallets((current) => [wallet, ...current]); setProgress((current) => ({ ...current, [wallet.id]: 0 })); setWalletName(""); setWalletBudget(""); setWalletCategory("Emergency"); setWalletAccent("Green"); setNoTargetAmount(false); setCreateOpen(false); setMessage("Wallet created.");
    window.setTimeout(() => setMessage(""), 1800);
    return true;
  }
  function createWallet(event) { event.preventDefault(); saveWallet(); }
  function createRule() { if (saveWallet()) navigate("/rules"); }
  function exportActivity() {
    const csv = [["Reference","Destination","Category","Date","Status","Amount"], ...rows.map((row) => [row.ref,row.destination,row.category,"Nov 21, 2025 12:00PM","Success",row.amount])].map((line) => line.map((cell) => `"${String(cell).replaceAll('"','""')}"`).join(",")).join("\n");
    const anchor=document.createElement("a");anchor.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));anchor.download="wallet-activity.csv";anchor.click();URL.revokeObjectURL(anchor.href);
  }
  const isWallets = initialTab === "Wallets";
  return <div className="dest-reference-screen">
    <div className="dest-reference-caption">Destinations</div>
    <header className="dest-reference-nav"><Link className="dest-reference-brand" to="/dashboard?setup-dashboard=1"><BrandLogo size="compact" tone="dark"/></Link><nav aria-label="Main navigation"><Link to="/dashboard?setup-dashboard=1">Dashboard</Link><Link to="/transactions?transactionsPreview=1">Transactions</Link><Link className="active" to="/wallets?destinationsPreview=1">Destination</Link><Link to="/rules">Split Rules</Link></nav><div className="dest-reference-tools"><button aria-label="Search" onClick={()=>document.querySelector(".dest-activity-search input")?.focus()}><Search/></button><button aria-label="Notifications"><Bell/></button><button className="dest-reference-user" aria-label="Paul Clarke profile"><img src="/profile-avatar-reference.png" alt=""/><span>Paul</span></button></div></header>
    <main className="dest-reference-main">
      <div className="dest-reference-page-heading"><div><h1>Destinations</h1><div><Link to="/dashboard?setup-dashboard=1">Dashboard</Link><span>›</span><b>Destinations</b></div></div></div>
      <nav className="dest-tabs" aria-label="Destination type"><div className="dest-tab-links"><Link className={isWallets?"active":""} to="/wallets?destinationsPreview=1">Wallets</Link><Link className={!isWallets?"active":""} to="/beneficiaries?destinationsPreview=1">Beneficiary</Link></div><button className="dest-create-button" type="button" onClick={()=>setCreateOpen(true)}><Plus/>Create Wallet</button></nav>
      {isWallets ? <div className="dest-wallet-cards">{wallets.slice(0,3).map((wallet,index)=><article className={`dest-wallet-card is-${wallet.accent}`} key={wallet.id}><div className="dest-wallet-card-head"><span className="dest-wallet-icon">{index===1?<ShieldCheck/>:<Wallet/>}</span><span className="dest-wallet-name"><b>{wallet.name}</b><small>{wallet.category}</small></span><strong>{wallet.balance}</strong></div><div className="dest-target-line"><span>Target {wallet.target}</span><b>{progress[wallet.id]||0}%</b></div><input className="dest-wallet-range" aria-label={`${wallet.name} target progress`} type="range" min="0" max="100" value={progress[wallet.id]||0} onChange={(event)=>setProgress((current)=>({...current,[wallet.id]:Number(event.target.value)}))}/><footer><span>Created&nbsp; Dec 23, 2025</span><Link to="/wallets">View wallet <ChevronRight/></Link></footer></article>)}</div> : <div className="dest-wallet-cards">{["Funke Adebayo","Glory Adebayo","Daniel Taylor Nelson"].map((name,index)=><article className={`dest-wallet-card is-${["green","orange","purple"][index]}`} key={name}><div className="dest-wallet-card-head"><span className="dest-wallet-icon"><ArrowUpRight/></span><span className="dest-wallet-name"><b>{name}</b><small>Beneficiary</small></span><strong>Access Bank</strong></div><div className="dest-target-line"><span>•••• 4821</span><b>Active</b></div><div className="dest-beneficiary-bar"/><footer><span>Added&nbsp; Dec 23, 2025</span><Link to="/beneficiaries">View details <ChevronRight/></Link></footer></article>)}</div>}
      <section className="dest-activity-card"><div className="dest-activity-heading"><h2>{isWallets?"All Wallet Activity":"All Beneficiary Activity"}</h2><div className="dest-activity-controls"><label className="dest-activity-search"><Search/><input aria-label="Search wallet activity" placeholder="Search" value={search} onChange={(event)=>setSearch(event.target.value)}/></label><div className="dest-activity-filters" role="group" aria-label="Activity filters">{["All","Money in","Money out"].map((value)=><button type="button" key={value} className={filter===value?"active":""} onClick={()=>setFilter(value)}>{value}</button>)}</div></div></div>
        <div className="dest-table-wrap"><table className="dest-activity-table"><colgroup><col className="dest-col-check"/><col className="dest-col-ref"/><col className="dest-col-destination"/><col className="dest-col-category"/><col className="dest-col-date"/><col className="dest-col-status"/><col className="dest-col-amount"/><col className="dest-col-more"/></colgroup><thead><tr><th><input type="checkbox" aria-label="Select all activity"/></th><th>Reference</th><th>Destination</th><th>Category</th><th>Date</th><th>Status</th><th>Amount</th><th/></tr></thead><tbody>{rows.map((row,index)=><tr key={row.ref}><td><input type="checkbox" aria-label={`Select activity ${index+1}`}/></td><td>{row.ref}</td><td><span className={`dest-row-icon is-${row.direction}`}>{row.direction==="in"?<ArrowDownLeft/>:<Wallet/>}</span>{row.destination}</td><td><span className="dest-category-pill">{row.category}</span></td><td>Nov 21, 2025&nbsp; | &nbsp;12:00PM</td><td><span className="dest-success-pill">Success</span></td><td className={row.direction==="in"?"is-in":"is-out"}>{row.amount}</td><td><ChevronRight/></td></tr>)}</tbody></table></div>
        <footer className="dest-activity-footer"><span>Showing 10 of 2,045 activity entries</span><nav aria-label="Activity pages"><button aria-label="Previous page" disabled={page===1} onClick={()=>setPage((value)=>Math.max(1,value-1))}><ChevronLeft/></button>{[1,2,3,4,5].map((value)=><button type="button" key={value} className={page===value?"active":""} onClick={()=>setPage(value)}>{value}</button>)}<span>…</span><button type="button" onClick={()=>setPage(10)}>10</button><button aria-label="Next page" onClick={()=>setPage((value)=>value+1)}><ChevronRight/></button></nav></footer>
      </section>
      {message ? <div className="dest-toast" role="status">{message}</div> : null}
      {createOpen ? <div className={`dest-create-backdrop${isReferencePreview ? " is-reference-preview" : ""}`} onMouseDown={(event)=>{if(event.target===event.currentTarget)setCreateOpen(false)}}><form className={`dest-create-modal${isReferencePreview ? " is-reference-preview" : ""}`} onSubmit={createWallet}>
        <header className="dest-create-head"><h2>Create New Wallet</h2><button type="button" aria-label="Close create wallet" onClick={()=>setCreateOpen(false)}>×</button></header>
        <div className="dest-create-fields"><label>Wallet Name *<input name="walletName" required autoFocus value={walletName} onChange={(event)=>setWalletName(event.target.value)} placeholder="e.g Children school fees"/></label><label>Select Category<select value={walletCategory} onChange={(event)=>setWalletCategory(event.target.value)}>{["Emergency","Education","Travel","Health","General"].map((category)=><option key={category}>{category}</option>)}</select></label><label>Budget Target Amount (₦)<input value={walletBudget} disabled={noTargetAmount} onChange={(event)=>setWalletBudget(event.target.value)} placeholder="e.g ₦1,500,000"/></label><label>Accent Color<select value={walletAccent} onChange={(event)=>setWalletAccent(event.target.value)}><option>Green</option><option>Blue</option><option>Purple</option><option>Orange</option></select><i className={`dest-accent-swatch is-${walletAccent.toLowerCase()}`}/></label><label className="dest-no-target"><input type="checkbox" checked={noTargetAmount} onChange={(event)=>setNoTargetAmount(event.target.checked)}/>No Targeted Amount</label></div>
        <footer className="dest-create-modal-actions"><button type="submit">Save</button><button type="button" onClick={()=>{if(!walletName.trim()){document.querySelector('.dest-create-modal input[name="walletName"]')?.reportValidity();return;}createRule();}}>Create Rule</button></footer>
      </form></div> : null}
    </main>
  </div>;
}

export function WalletsPage() {
  const isReferencePreview = import.meta.env.DEV && new URLSearchParams(window.location.search).get("destinationsPreview") === "1";
  const [items, setItems] = useState(null);
  const [name, setName] = useState("");
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    if (isReferencePreview) { setItems(PREVIEW_WALLETS); return; }
    try {
      const data = await walletsApi.list();
      setItems(data.items);
    } catch (err) {
      setError(err);
    }
  }, [isReferencePreview]);

  useEffect(() => {
    load();
  }, [load]);

  async function onCreate(event) {
    event.preventDefault();
    setError(null);
    try {
      await walletsApi.create({ name });
      setName("");
      await load();
    } catch (err) {
      setError(err);
    }
  }

  async function toggle(wallet) {
    try {
      await walletsApi.update(wallet.id, { status: wallet.status === "active" ? "inactive" : "active" });
      await load();
    } catch (err) {
      setError(err);
    }
  }

  if (isReferencePreview) return <DestinationsReferencePreview key="wallets-reference" initialTab="Wallets" />;

  return (
    <div>
      <PageHeader title="Wallets" subtitle="Savings wallets your rules can allocate to." />
      <ErrorBox error={error} />
      <form onSubmit={onCreate} className="card mb-4 flex max-w-md items-end gap-2">
        <Field label="Wallet name">
          <input className="input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Emergency fund" />
        </Field>
        <button className="btn-primary">Add wallet</button>
      </form>
      {!items ? <Loading /> : items.length === 0 ? <EmptyState message="No wallets yet — create your first savings wallet above." /> : (
        <ul className="space-y-3">
          {items.map((wallet) => (
            <li key={wallet.id} className="card flex items-center justify-between">
              <span>
                <span className="font-medium text-neutral-800">{wallet.name}</span>{" "}
                <span className="text-sm text-neutral-500">{wallet.currency}</span>
              </span>
              <span className="flex items-center gap-2">
                <StatusBadge status={wallet.status} />
                <button type="button" className="btn-secondary" onClick={() => toggle(wallet)}>
                  {wallet.status === "active" ? "Deactivate" : "Reactivate"}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function BeneficiariesPage() {
  const isReferencePreview = import.meta.env.DEV && new URLSearchParams(window.location.search).get("destinationsPreview") === "1";
  const [items, setItems] = useState(null);
  const [banks, setBanks] = useState([]);
  const [resolving, setResolving] = useState(false);
  const [resolvedName, setResolvedName] = useState("");
  const [error, setError] = useState(null);
  const [form, setForm] = useState({
    display_name: "", beneficiary_type: "person", provider: "hepaid", bank_code: "", account_number: "",
  });

  const load = useCallback(async () => {
    setError(null);
    if (isReferencePreview) { setItems([]); return; }
    try {
      const data = await beneficiariesApi.list();
      setItems(data.items);
    } catch (err) {
      setError(err);
    }
  }, [isReferencePreview]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (isReferencePreview) return undefined;
    let active = true;
    paymentsApi
      .banks()
      .then((res) => {
        if (active && Array.isArray(res?.items)) setBanks(res.items);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [isReferencePreview]);

  async function onResolveAccount() {
    if (!form.bank_code.trim() || form.account_number.trim().length !== 10) return;
    setResolving(true);
    setError(null);
    setResolvedName("");
    try {
      const res = await paymentsApi.resolveHePaidAccount({
        bank_code: form.bank_code.trim(),
        account_number: form.account_number.trim(),
      });
      if (res?.account_name) {
        setResolvedName(res.account_name);
        setForm((current) => ({
          ...current,
          display_name: current.display_name.trim() ? current.display_name : res.account_name,
        }));
      }
    } catch (err) {
      setError(err);
    } finally {
      setResolving(false);
    }
  }

  async function onCreate(event) {
    event.preventDefault();
    setError(null);
    try {
      await beneficiariesApi.create({
        display_name: form.display_name,
        beneficiary_type: form.beneficiary_type,
        provider: form.provider,
        payout_details: { bank_code: form.bank_code, account_number: form.account_number },
      });
      setForm({ display_name: "", beneficiary_type: "person", provider: "hepaid", bank_code: "", account_number: "" });
      setResolvedName("");
      await load();
    } catch (err) {
      setError(err);
    }
  }

  async function toggle(person) {
    setError(null);
    try {
      if (person.status === "active") {
        await beneficiariesApi.deactivate(person.id);
      } else {
        await beneficiariesApi.update(person.id, { status: "active" });
      }
      await load();
    } catch (err) {
      setError(err);
    }
  }

  if (isReferencePreview) return <DestinationsReferencePreview key="beneficiary-reference" initialTab="Beneficiary" />;

  return (
    <div>
      <PageHeader title="Beneficiaries" subtitle="People or businesses your rules can pay. Account details are stored encrypted and shown masked." />
      <ErrorBox error={error} />
      <form onSubmit={onCreate} className="card mb-4 grid max-w-2xl gap-3 md:grid-cols-2">
        <Field label="Name">
          <input className="input" required value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
        </Field>
        <Field label="Type">
          <select className="input" value={form.beneficiary_type} onChange={(e) => setForm({ ...form, beneficiary_type: e.target.value })}>
            <option value="person">Person</option>
            <option value="business">Business</option>
          </select>
        </Field>
        <Field label={banks.length ? "Bank" : "Bank code"}>
          {banks.length ? (
            <select
              className="input"
              required
              value={form.bank_code}
              onChange={(e) => {
                setResolvedName("");
                setForm({ ...form, bank_code: e.target.value });
              }}
            >
              <option value="">Select bank…</option>
              {banks.map((bank) => (
                <option key={bank.code} value={bank.code}>
                  {bank.name} ({bank.code})
                </option>
              ))}
            </select>
          ) : (
            <input
              className="input"
              required
              value={form.bank_code}
              onChange={(e) => {
                setResolvedName("");
                setForm({ ...form, bank_code: e.target.value });
              }}
              placeholder="e.g. 058"
            />
          )}
        </Field>
        <Field label="Account number">
          <div className="flex gap-2">
            <input
              className="input flex-1"
              required
              maxLength={10}
              value={form.account_number}
              onChange={(e) => {
                setResolvedName("");
                setForm({ ...form, account_number: e.target.value.replace(/\D/g, "").slice(0, 10) });
              }}
              inputMode="numeric"
              placeholder="10-digit NUBAN"
            />
            <button
              type="button"
              className="btn-secondary whitespace-nowrap"
              disabled={resolving || !form.bank_code.trim() || form.account_number.trim().length !== 10}
              onClick={onResolveAccount}
            >
              {resolving ? "Verifying…" : "Verify"}
            </button>
          </div>
          {resolvedName ? (
            <p className="mt-1 text-xs font-medium text-green-700" role="status">
              Verified account name: {resolvedName}
            </p>
          ) : null}
        </Field>
        <button className="btn-primary md:col-span-2">Add beneficiary</button>
      </form>
      {!items ? <Loading /> : items.length === 0 ? <EmptyState message="No beneficiaries yet — add your first recipient above." /> : (
        <ul className="space-y-3">
          {items.map((person) => (
            <li key={person.id} className="card flex items-center justify-between">
              <span>
                <span className="font-medium text-neutral-800">{person.display_name}</span>{" "}
                <span className="text-sm text-neutral-500">{person.masked_destination} · {person.provider}</span>
              </span>
              <span className="flex items-center gap-2">
                <StatusBadge status={person.status} />
                <button type="button" className="btn-secondary" onClick={() => toggle(person)}>
                  {person.status === "active" ? "Deactivate" : "Reactivate"}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
