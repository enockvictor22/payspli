import { useCallback, useEffect, useState } from "react";

import { AllocationDonut, EmptyState, ErrorBox, Field, Loading, PageHeader, StatusBadge } from "../components/common";
import { beneficiariesApi, rulesApi, walletsApi } from "../services/api";
import { formatMoney, toMinor } from "../utils/format";

export default function RulesPage() {
  const [rules, setRules] = useState(null);
  const [wallets, setWallets] = useState([]);
  const [beneficiaries, setBeneficiaries] = useState([]);
  const [error, setError] = useState(null);
  const [form, setForm] = useState({
    name: "", destination_type: "wallet", destination_id: "",
    allocation_type: "percentage", amount: "", priority: 1,
  });
  const [previewIncome, setPreviewIncome] = useState("");
  const [preview, setPreview] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [r, w, b] = await Promise.all([rulesApi.list(), walletsApi.list(), beneficiariesApi.list()]);
      setRules(r.items);
      setWallets(w.items);
      setBeneficiaries(b.items);
    } catch (err) {
      setError(err);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const destinations = form.destination_type === "wallet" ? wallets : beneficiaries;

  async function onCreate(event) {
    event.preventDefault();
    setError(null);
    try {
      const payload = {
        name: form.name,
        destination_type: form.destination_type,
        destination_id: form.destination_id || destinations[0]?.id,
        allocation_type: form.allocation_type,
        priority: Number(form.priority),
      };
      if (!payload.destination_id) throw new Error("Create a wallet or beneficiary first, then add a rule to it.");
      if (form.allocation_type === "percentage") {
        payload.percentage_basis_points = Math.round(Number(form.amount) * 100);
      } else {
        payload.fixed_amount_minor = toMinor(form.amount);
      }
      await rulesApi.create(payload);
      setForm({ ...form, name: "", amount: "" });
      await load();
    } catch (err) {
      setError(err);
    }
  }

  async function toggle(rule) {
    setError(null);
    try {
      await rulesApi.update(rule.id, { is_active: !rule.is_active });
      await load();
    } catch (err) {
      setError(err);
    }
  }

  async function onPreview(event) {
    event.preventDefault();
    setError(null);
    setPreview(null);
    try {
      setPreview(await rulesApi.preview({ income_amount_minor: toMinor(previewIncome) }));
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <PageHeader title="Split rules" subtitle="Fixed amounts and percentages, executed in priority order each pay cycle." />
      <ErrorBox error={error} />

      <form onSubmit={onCreate} className="card mb-4 grid max-w-3xl gap-3 md:grid-cols-2">
        <Field label="Rule name">
          <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Tithe" />
        </Field>
        <Field label="Priority (lower runs first)">
          <input className="input" type="number" min="0" required value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} />
        </Field>
        <Field label="Destination type">
          <select className="input" value={form.destination_type} onChange={(e) => setForm({ ...form, destination_type: e.target.value, destination_id: "" })}>
            <option value="wallet">Wallet</option>
            <option value="beneficiary">Beneficiary</option>
          </select>
        </Field>
        <Field label="Destination">
          <select className="input" required value={form.destination_id} onChange={(e) => setForm({ ...form, destination_id: e.target.value })}>
            <option value="">Select…</option>
            {destinations.map((d) => (
              <option key={d.id} value={d.id}>{d.name || d.display_name}</option>
            ))}
          </select>
        </Field>
        <fieldset>
          <legend className="text-sm font-medium text-neutral-700">Allocation type</legend>
          <div className="mt-2 flex gap-4 text-sm">
            <label className="flex items-center gap-1">
              <input type="radio" name="atype" checked={form.allocation_type === "percentage"} onChange={() => setForm({ ...form, allocation_type: "percentage" })} /> Percentage
            </label>
            <label className="flex items-center gap-1">
              <input type="radio" name="atype" checked={form.allocation_type === "fixed"} onChange={() => setForm({ ...form, allocation_type: "fixed" })} /> Fixed amount
            </label>
          </div>
        </fieldset>
        <Field label={form.allocation_type === "percentage" ? "Percentage (%)" : "Amount (₦)"}>
          <input className="input" type="number" min="0.01" step="0.01" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
        </Field>
        <button className="btn-primary md:col-span-2">Add rule</button>
      </form>

      {!rules ? <Loading /> : rules.length === 0 ? <EmptyState message="No rules yet. Add your first rule above — percentages are calculated on gross income, rounded down." /> : (
        <ul className="space-y-3">
          {rules.map((rule) => (
            <li key={rule.id} className="card flex items-center justify-between">
              <span>
                <span className="font-medium text-neutral-800">{rule.name}</span>{" "}
                <span className="text-sm text-neutral-500">
                  {rule.allocation_type === "percentage"
                    ? `${(rule.percentage_basis_points / 100).toFixed(2)}%`
                    : formatMoney(rule.fixed_amount_minor)}
                  {" · priority "}
                  {rule.priority}
                </span>
              </span>
              <span className="flex items-center gap-2">
                <StatusBadge status={rule.is_active ? "active" : "inactive"} />
                <button type="button" className="btn-secondary" onClick={() => toggle(rule)}>
                  {rule.is_active ? "Deactivate" : "Reactivate"}
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      <section className="card mt-4">
        <h2 className="font-medium text-neutral-800">Preview a split</h2>
        <form onSubmit={onPreview} className="mt-3 flex max-w-md items-end gap-2">
          <Field label="Income amount (₦)">
            <input className="input" type="number" min="0" step="0.01" required value={previewIncome} onChange={(e) => setPreviewIncome(e.target.value)} />
          </Field>
          <button className="btn-primary">Preview</button>
        </form>
        {preview ? (
          <>
          <div className="mt-4">
            <AllocationDonut
              allocations={preview.allocations}
              remainingMinor={preview.remaining_minor}
              totalMinor={preview.income_amount_minor}
            />
          </div>
          <table className="mt-5 w-full text-sm">
            <tbody>
              {preview.allocations.map((a) => (
                <tr key={a.rule_id} className="border-b border-neutral-100">
                  <td className="py-2">{a.label}</td>
                  <td className="py-2 text-right tabular-nums">{formatMoney(a.amount_minor)}</td>
                </tr>
              ))}
              <tr className="font-medium">
                <td className="py-2">Remaining</td>
                <td className="py-2 text-right tabular-nums">{formatMoney(preview.remaining_minor)}</td>
              </tr>
            </tbody>
          </table>
          </>
        ) : null}
      </section>
    </div>
  );
}
