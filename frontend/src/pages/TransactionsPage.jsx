import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownLeft, ArrowDownToLine, ArrowUpRight, Bell, ChevronLeft, ChevronRight, Search, Wallet } from "lucide-react";

import { EmptyState, ErrorBox, Field, Loading, PageHeader, StatusBadge } from "../components/common";
import BrandLogo from "../components/BrandLogo";
import { opsApi } from "../services/api";
import { formatDateTime, formatMoney } from "../utils/format";

const PAGE_SIZE = 20;

const REFERENCE_ROWS = [
  { reference: "PAY-20251025-9901", destination: "Dec Trip Fund Wallet", category: "Savings", kind: "wallet", amount: "-₦850,000", tone: "blue" },
  { reference: "PAY-20251025-9901", destination: "Transfer to Funke Adebayo", category: "Food & Drinks", kind: "beneficiary", amount: "-₦650,000", tone: "red" },
  { reference: "PAY-20251025-9901", destination: "Transfer to Glory Adebayo", category: "Family Support", kind: "beneficiary", amount: "-₦550,000", tone: "red" },
  { reference: "PAY-20251025-9901", destination: "Emergency Buffer Wallet", category: "Emergency", kind: "wallet", amount: "-₦850,000", tone: "blue" },
  { reference: "PAY-20251025-9901", destination: "Transfer from Talent Nation", category: "Salary", kind: "income", amount: "+₦850,000", tone: "green" },
  { reference: "PAY-20251025-9901", destination: "Dec Trip Fund Wallet", category: "Savings", kind: "wallet", amount: "-₦650,000", tone: "blue" },
  { reference: "PAY-20251025-9901", destination: "Transfer to Funke Adebayo", category: "Food & Drinks", kind: "beneficiary", amount: "-₦550,000", tone: "red" },
  { reference: "PAY-20251025-9901", destination: "Transfer to Glory Adebayo", category: "Family Support", kind: "beneficiary", amount: "-₦550,000", tone: "red" },
  { reference: "PAY-20251025-9901", destination: "Emergency Buffer Wallet", category: "Emergency", kind: "wallet", amount: "-₦850,000", tone: "blue" },
  { reference: "PAY-20251025-9901", destination: "Transfer from Talent Nation", category: "Salary", kind: "income", amount: "+₦850,000", tone: "green" },
];

function TransactionsReferencePreview() {
  const isReferencePreview = import.meta.env.DEV;
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(new Set());
  const [activeRow, setActiveRow] = useState(null);
  useEffect(() => {
    if (activeRow === null) return undefined;
    const onKeyDown = (event) => { if (event.key === "Escape") setActiveRow(null); };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeRow]);
  const rows = REFERENCE_ROWS.filter((row) => (filter === "All" || row.kind === filter.toLowerCase()) && `${row.reference} ${row.destination} ${row.category}`.toLowerCase().includes(search.toLowerCase()));
  function exportRows() {
    const content = [["Reference", "Destination", "Category", "Date", "Status", "Amount"], ...rows.map((row) => [row.reference, row.destination, row.category, "Nov 21, 2025 12:00PM", "Success", row.amount])].map((line) => line.map((cell) => `"${cell.replaceAll('"', '""')}"`).join(",")).join("\n");
    const anchor = document.createElement("a"); anchor.href = URL.createObjectURL(new Blob([content], { type: "text/csv" })); anchor.download = "paysplit-transactions.csv"; anchor.click(); URL.revokeObjectURL(anchor.href);
  }
  function exportReceipt() {
    const content = "Field,Value\\nTotal Disbursed Amount,150000 NGN\\nRecipient / Destination,Emergency Buffer\\nDestination Type,Wallet\\nTimestamp,Oct 25 2025 06:00 AM\\nSettlement Reference,PAY-20251025-0000";
    const anchor = document.createElement("a"); anchor.href = URL.createObjectURL(new Blob([content], { type: "text/csv" })); anchor.download = "paysplit-transaction-receipt.csv"; anchor.click(); URL.revokeObjectURL(anchor.href);
  }
  return <div className="tx-reference-screen">
    <div className="tx-reference-caption">Transactions</div>
    <header className="tx-reference-nav"><Link className="tx-reference-brand" to="/dashboard?setup-dashboard=1"><BrandLogo size="compact" tone="dark"/></Link><nav aria-label="Main navigation"><Link to="/dashboard?setup-dashboard=1">Dashboard</Link><Link className="active" to="/transactions?transactionsPreview=1">Transactions</Link><Link to="/beneficiaries">Destination</Link><Link to="/rules">Split Rules</Link></nav><div className="tx-reference-tools"><button aria-label="Search" onClick={() => document.querySelector(".tx-table-search input")?.focus()}><Search/></button><button aria-label="Notifications"><Bell/></button><button className="tx-reference-user" aria-label="Paul Clarke profile"><img src="/profile-avatar-reference.png" alt=""/><span>Paul</span></button></div></header>
    <main className="tx-reference-main">
      <div className="tx-reference-page-heading"><div><h1>Transactions</h1><div><Link to="/dashboard?setup-dashboard=1">Dashboard</Link><span>›</span><b>Transactions</b></div></div><button className="tx-export-button" type="button" onClick={exportRows}><ArrowDownToLine/>Export Statement CSV</button></div>
      <section className="tx-history-card">
        <div className="tx-history-heading"><h2>Transaction &amp; Splits History</h2><div className="tx-history-controls"><label className="tx-table-search"><Search/><input aria-label="Search transactions" placeholder="Search" value={search} onChange={(event) => setSearch(event.target.value)}/></label><div className="tx-filter-pills" role="group" aria-label="Filter transactions">{["All","Wallet","Beneficiary"].map((value) => <button type="button" className={filter === value ? "active" : ""} key={value} onClick={() => setFilter(value)}>{value}</button>)}</div></div></div>
        <div className="tx-table-scroll"><table className="tx-reference-table"><colgroup><col className="tx-col-check"/><col className="tx-col-reference"/><col className="tx-col-destination"/><col className="tx-col-category"/><col className="tx-col-date"/><col className="tx-col-status"/><col className="tx-col-amount"/><col className="tx-col-arrow"/></colgroup><thead><tr><th><input aria-label="Select all transactions" type="checkbox" checked={selected.size === rows.length && rows.length > 0} onChange={(event) => setSelected(event.target.checked ? new Set(rows.map((_, index) => index)) : new Set())}/></th><th>Reference</th><th>Destination</th><th>Category</th><th>Date</th><th>Status</th><th>Amount</th><th/></tr></thead><tbody>{rows.map((row,index) => <tr key={`${row.reference}-${index}`} onClick={() => setActiveRow(activeRow === index ? null : index)}><td><input aria-label={`Select transaction ${index + 1}`} type="checkbox" checked={selected.has(index)} onClick={(event) => event.stopPropagation()} onChange={(event) => setSelected((current) => { const next = new Set(current); event.target.checked ? next.add(index) : next.delete(index); return next; })}/></td><td className="tx-ref-number">{row.reference}</td><td><span className={`tx-destination-icon is-${row.kind}`}>{row.kind === "wallet" ? <Wallet/> : row.kind === "income" ? <ArrowDownLeft/> : <ArrowUpRight/>}</span>{row.destination}</td><td><span className="tx-category-pill">{row.category}</span></td><td>Nov 21, 2025&nbsp; | &nbsp;12:00PM</td><td><span className="tx-success-pill">Success</span></td><td className={`tx-amount is-${row.tone}`}>{row.amount}</td><td><ChevronRight className="tx-row-chevron"/></td></tr>)}</tbody></table></div>
        <footer className="tx-history-footer"><span>Showing {rows.length} of 2,045 activity entries</span><nav aria-label="Transaction pages"><button aria-label="Previous page" disabled={page===1} onClick={()=>setPage((p)=>Math.max(1,p-1))}><ChevronLeft/></button>{[1,2,3,4,5].map((n)=><button type="button" className={page===n?"active":""} key={n} onClick={()=>setPage(n)}>{n}</button>)}<span>…</span><button type="button" onClick={()=>setPage(10)}>10</button><button aria-label="Next page" onClick={()=>setPage((p)=>p+1)}><ChevronRight/></button></nav></footer>
      </section>
      {activeRow !== null ? <>
        <button className={`tx-detail-backdrop${isReferencePreview ? " is-reference-preview" : ""}`} type="button" aria-label="Close transaction details" onClick={() => setActiveRow(null)} />
        <aside className="tx-detail-modal" role="dialog" aria-modal="true" aria-labelledby="tx-detail-title">
          <header><h2 id="tx-detail-title">Transaction Details</h2><button type="button" aria-label="Close transaction details" onClick={() => setActiveRow(null)}>×</button></header>
          <div className="tx-detail-body"><section className="tx-detail-amount"><small>Total Disbursed Amount</small><strong>₦150,000</strong><span>Success</span></section><section className="tx-detail-fields"><div><span>Recipient / Destination</span><b>Emergency Buffer</b></div><div><span>Destination Type</span><b>Wallet</b></div><div><span>Timestamp</span><b>Oct 25, 2025 at 06:00 AM</b></div><div><span>Settlement Reference</span><b>Ref: PAY-20251025-0000</b></div></section></div>
          <footer><button type="button" onClick={exportReceipt}><ArrowDownToLine/>Export</button></footer>
        </aside>
      </> : null}
    </main>
  </div>;
}

export default function TransactionsPage() {
  const isReferencePreview = import.meta.env.DEV && new URLSearchParams(window.location.search).get("transactionsPreview") === "1";
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setOffset(0);
  }, [status, debouncedSearch]);

  useEffect(() => {
    if (isReferencePreview) {
      setData({ items: REFERENCE_ROWS, total: 2045, limit: 10, offset: 0 });
      return undefined;
    }
    const controller = new AbortController();
    setError(null);
    const params = new URLSearchParams();
    params.set("offset", String(offset));
    if (status) params.set("status", status);
    if (debouncedSearch) params.set("search", debouncedSearch);
    opsApi
      .transactions(`&${params.toString()}`, { signal: controller.signal })
      .then((result) => setData(result))
      .catch((err) => {
        if (err?.name !== "AbortError") setError(err);
      });
    return () => controller.abort();
  }, [status, debouncedSearch, offset, isReferencePreview]);

  async function onSelect(id) {
    setError(null);
    try {
      setSelected(await opsApi.transaction(id));
    } catch (err) {
      setError(err);
    }
  }

  if (isReferencePreview) return <TransactionsReferencePreview />;

  return (
    <div>
      <PageHeader
        title="Transactions"
        subtitle="Every split allocation and money movement, with status."
        action={
          <span className="flex gap-2">
            <button type="button" className="btn-secondary" onClick={() => opsApi.statement("csv").catch(setError)}>Statement CSV</button>
            <button type="button" className="btn-secondary" onClick={() => opsApi.statement("pdf").catch(setError)}>Statement PDF</button>
          </span>
        }
      />
      <ErrorBox error={error} />
      <div className="mb-4 grid max-w-2xl gap-3 md:grid-cols-2">
        <Field label="Status">
          <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any</option>
            <option value="success">Successful</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
            <option value="retrying">Retrying</option>
          </select>
        </Field>
        <Field label="Search description">
          <input className="input" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="e.g. Mother" />
        </Field>
      </div>

      {!data ? <Loading /> : data.items.length === 0 ? <EmptyState message="No transactions match. Run a split from the dashboard to see activity here." /> : (
        <>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-neutral-200 text-left text-neutral-500">
                  <th className="py-2 pr-4">Date</th>
                  <th className="py-2 pr-4">Description</th>
                  <th className="py-2 pr-4 text-right">Amount</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((t) => (
                  <tr key={t.id} className="cursor-pointer border-b border-neutral-100 hover:bg-neutral-50" onClick={() => onSelect(t.id)}>
                    <td className="whitespace-nowrap py-2 pr-4">{formatDateTime(t.created_at)}</td>
                    <td className="py-2 pr-4">{t.description || t.type}</td>
                    <td className="py-2 pr-4 text-right tabular-nums">{formatMoney(t.amount_minor, t.currency)}</td>
                    <td className="py-2"><StatusBadge status={t.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center justify-between text-sm text-neutral-600">
            <button type="button" className="btn-secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button>
            <span>{data.total} transactions</span>
            <button type="button" className="btn-secondary" disabled={offset + PAGE_SIZE >= data.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>
          </div>
        </>
      )}

      {selected ? (
        <section className="card mt-4">
          <h2 className="font-medium text-neutral-800">Transaction detail</h2>
          <dl className="mt-3 grid gap-1 text-sm md:grid-cols-2">
            <div><dt className="text-neutral-500">Description</dt><dd>{selected.description || selected.type}</dd></div>
            <div><dt className="text-neutral-500">Amount</dt><dd>{formatMoney(selected.amount_minor, selected.currency)}</dd></div>
            <div><dt className="text-neutral-500">Status</dt><dd><StatusBadge status={selected.status} /></dd></div>
            <div><dt className="text-neutral-500">Date</dt><dd>{formatDateTime(selected.created_at)}</dd></div>
          </dl>
          <div className="mt-3 flex gap-2">
            <button type="button" className="btn-secondary" onClick={() => opsApi.receipt(selected.id, "csv").catch(setError)}>Receipt CSV</button>
            <button type="button" className="btn-secondary" onClick={() => opsApi.receipt(selected.id, "pdf").catch(setError)}>Receipt PDF</button>
          </div>
        </section>
      ) : null}
    </div>
  );
}
