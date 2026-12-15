import { useCallback, useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { Bell, Search, Check, FileText, UserRound } from "lucide-react";
import { ErrorBox } from "../components/common";
import BrandLogo from "../components/BrandLogo";
import { opsApi } from "../services/api";
import { useAuth } from "../context/AuthContext";

const STEPS = ["Identity Verification", "Biometrics Liveness", "Verification Result"];
const statusCopy = {
  not_started: "Start the hosted identity and liveness check to verify your account.",
  pending: "Your verification was submitted. We’ll update this page when Dojah sends a result.",
  in_review: "Your verification is under review. We’ll update this page when a decision is available.",
  approved: "Your identity and liveness checks were approved by Dojah.",
  rejected: "Dojah could not approve this verification. You can start a new check.",
  requires_action: "The hosted check was closed before completion. You can resume by starting again.",
};

export default function KycPage() {
  const { refreshKyc } = useOutletContext() || {};
  const { user } = useAuth();
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [verificationRegion, setVerificationRegion] = useState("nigeria");
  const [widgetReady, setWidgetReady] = useState(typeof window !== "undefined" && typeof window.Connect === "function");

  const load = useCallback(async () => {
    try { setStatus(await opsApi.kycStatus()); } catch { /* Keep the onboarding form available while status is offline. */ }
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (status?.status !== "pending" && status?.status !== "in_review") return undefined;
    const timer = window.setInterval(() => { load(); if (refreshKyc) refreshKyc(); }, 5000);
    return () => window.clearInterval(timer);
  }, [status?.status, load, refreshKyc]);
  useEffect(() => {
    if (window.Connect) { setWidgetReady(true); return undefined; }
    let script = document.querySelector('script[data-dojah-widget="true"]');
    const onLoad = () => setWidgetReady(typeof window.Connect === "function");
    if (!script) {
      script = document.createElement("script");
      script.src = "https://widget.dojah.io/widget.js";
      script.async = false;
      script.dataset.dojahWidget = "true";
      script.onload = onLoad;
      script.onerror = () => setError(new Error("Dojah’s hosted verification widget could not be loaded. Check your connection and try again."));
      document.head.appendChild(script);
    } else {
      script.addEventListener("load", onLoad);
    }
    return () => script?.removeEventListener("load", onLoad);
  }, []);

  async function onContinue() {
    if (verificationRegion !== "nigeria") {
      setError(new Error("International identity verification is not available yet. Please select Nigeria."));
      return;
    }
    if (!widgetReady || typeof window.Connect !== "function") {
      setError(new Error("Dojah’s hosted verification widget is still loading. Please try again in a moment."));
      return;
    }
    setBusy(true); setError(null);
    try {
      const started = await opsApi.startKyc();
      setStatus({ status: started.status, provider: started.provider, provider_reference: started.provider_reference });
      const widget = started.widget;
      if (!widget?.app_id || !widget?.public_key || !widget?.widget_id || !started.provider_reference) {
        throw new Error("Dojah widget configuration is incomplete. Please contact support.");
      }
      const connect = new window.Connect({
        app_id: widget.app_id,
        p_key: widget.public_key,
        type: widget.type || "custom",
        config: { widget_id: widget.widget_id },
        reference_id: started.provider_reference,
        onSuccess: () => {
          // Completion callback is not verification. Only the signed webhook updates KYC status.
          setStep(2);
          load();
          if (refreshKyc) refreshKyc();
        },
        onError: () => setError(new Error("Dojah could not complete a verification step. Please try again.")),
        onClose: () => { load(); },
      });
      connect.setup();
      connect.open();
      setStep(1);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const initials = (user?.full_name || user?.email || "P").split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase();
  const currentStatus = status?.status || "not_started";
  const completed = currentStatus === "approved";
  const visibleSteps = currentStatus === "not_started" || currentStatus === "rejected" || currentStatus === "requires_action" ? STEPS.slice(0, 2) : STEPS;
  return (
    <div className="kyc-page">
      <header className="kyc-nav">
        <Link className="kyc-brand" to="/dashboard"><BrandLogo size="tiny" tone="dark"/></Link>
        <nav aria-label="Main navigation"><Link className="selected" to="/dashboard">Dashboard</Link><Link to="/transactions">Transactions</Link><Link to="/wallets">My Wallet</Link><Link to="/rules">Split Rules</Link></nav>
        <div className="kyc-nav-tools"><button aria-label="Notifications"><Bell size={15}/></button><button aria-label="Search"><Search size={15}/></button><button className="kyc-user-chip"><span>{initials}</span>{user?.full_name?.split(" ")[0] || "Account"}</button></div>
      </header>
      <main className="kyc-content">
        <div className="kyc-page-heading"><h1>Complete KYC</h1><div className="kyc-crumb"><Link to="/dashboard">Dashboard</Link><span>/</span><b>Onboarding</b></div></div>
        <ErrorBox error={error} />
        <section className="kyc-panel">
          <aside className="kyc-progress">
            <div className="kyc-document"><FileText size={42} strokeWidth={1.3}/><UserRound size={24} strokeWidth={1.7}/></div>
            <ol>{visibleSteps.map((label, index) => <li key={label} className={(step === index || (currentStatus !== "not_started" && index === 2)) ? "active" : index < step || (completed && index < 3) ? "done" : ""}><span className="kyc-step-icon">{index < step || (completed && index < 3) ? <Check size={11}/> : <Check size={10}/>}</span><span>{label}</span></li>)}</ol>
            <p>Your identity and liveness checks are securely handled by Dojah. PaySplit receives verification outcomes, not your identity number.</p>
          </aside>
          <section className="kyc-form-side">
            <div className="kyc-form-toolbar"><span>Dojah secure verification</span></div>
            <div className="kyc-form-card">
              <div className="kyc-form-content">
                <h2>{currentStatus === "approved" ? "Verification Approved" : currentStatus === "pending" || currentStatus === "in_review" ? "Verification in Progress" : "Select Verification Method"}</h2>
                <p className="kyc-description">{statusCopy[currentStatus] || "Choose BVN or NIN. Dojah’s hosted flow will securely collect your identity details and perform the selfie liveness check."}</p>
                <div className="kyc-identity-fields">
                  <div className="kyc-region-options" role="radiogroup" aria-label="Verification region">
                    <button type="button" role="radio" aria-checked={verificationRegion === "nigeria"} className={`kyc-region-option${verificationRegion === "nigeria" ? " selected" : ""}`} onClick={() => setVerificationRegion("nigeria")}><span><b>Nigeria Identity</b><small>BVN or NIN with selfie liveness</small></span><i/></button>
                    <button type="button" role="radio" aria-checked={verificationRegion === "international"} className={`kyc-region-option${verificationRegion === "international" ? " selected" : ""}`} onClick={() => setVerificationRegion("international")}><span><b>International ID</b><small>Not available yet</small></span><i/></button>
                  </div>
                  <p className="kyc-security-note">Your BVN or NIN is entered directly into Dojah’s secure hosted flow and is not sent to or stored by PaySplit. Dojah’s published sandbox widget must be configured to offer both BVN and NIN and perform selfie liveness; the widget itself controls the checks it presents.</p>
                  {currentStatus !== "not_started" && <div className="kyc-next-step"><span><FileText size={20}/></span><div><b>{completed ? "Provider checks passed" : currentStatus === "rejected" ? "Verification not approved" : currentStatus === "requires_action" ? "Action required" : "Provider confirmation pending"}</b><p>{statusCopy[currentStatus]}</p></div></div>}
                </div>
              </div>
              <div className="kyc-form-footer"><button type="button" className="kyc-continue" onClick={onContinue} disabled={busy || (currentStatus === "pending" || currentStatus === "in_review" || completed)}>{busy ? "Opening secure flow…" : completed ? "Verified" : currentStatus === "pending" || currentStatus === "in_review" ? "Awaiting Dojah result" : widgetReady ? "Start secure BVN or NIN check" : "Loading Dojah…"}</button></div>
            </div>
          </section>
        </section>
      </main>
    </div>
  );
}
