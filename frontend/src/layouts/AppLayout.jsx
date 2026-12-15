import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowLeftRight,
  BadgeCheck,
  Bell,
  CircleHelp,
  Copy,
  X,
  House,
  LayoutDashboard,
  LogOut,
  PieChart,
  Settings,
  Wallet,
  UsersRound,
} from "lucide-react";
import { StatusBadge } from "../components/common";
import BrandLogo from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { opsApi } from "../services/api";

const NAV = [
  { to: "/dashboard", label: "Home", end: true, Icon: House },
  { to: "/transactions", label: "History", Icon: ArrowLeftRight },
  { to: "/wallets", label: "Wallets", Icon: Wallet },
  { to: "/beneficiaries", label: "Destinations", Icon: UsersRound },
  { to: "/rules", label: "Split Rules", Icon: PieChart },
];
const SECONDARY = [
  { to: "/verify-identity", label: "Complete onboarding", Icon: BadgeCheck },
  { to: "/settings", label: "Settings", Icon: Settings },
  { to: "/help", label: "Help & support", Icon: CircleHelp },
];

function ProfilePhoto({ user, referencePreview = false }) {
  if (referencePreview) return <img className="ps-profile-photo" src="/profile-avatar-reference.png" alt="" />;
  const photo = user?.avatar_url || user?.profile_photo_url;
  if (photo) return <img className="ps-profile-photo" src={photo} alt="" />;
  return <span className="ps-profile-photo" role="img" aria-label={`${user?.full_name || "User"} profile photo`}><svg viewBox="0 0 64 64" aria-hidden="true"><defs><clipPath id="profile-photo-clip"><circle cx="32" cy="32" r="31"/></clipPath><linearGradient id="profile-photo-bg" x2="0" y2="1"><stop stopColor="#efc7a7"/><stop offset="1" stopColor="#d89c78"/></linearGradient></defs><g clipPath="url(#profile-photo-clip)"><rect width="64" height="64" fill="url(#profile-photo-bg)"/><path d="M8 64c2-13 10-20 24-20s22 7 24 20" fill="#25303a"/><ellipse cx="32" cy="28" rx="14" ry="17" fill="#8b553d"/><path d="M17 29c-2-15 5-23 16-23 12 0 18 9 15 23l-3-4-3-10c-7 4-14 6-23 5l-1 9z" fill="#28201d"/><path d="M23 30c2-2 5-2 7 0m5 0c2-2 5-2 7 0" fill="none" stroke="#38251e" strokeWidth="1.6" strokeLinecap="round"/><path d="M28 37c2 2 6 2 8 0" fill="none" stroke="#60372b" strokeWidth="1.5" strokeLinecap="round"/></g><circle cx="32" cy="32" r="31" fill="none" stroke="#fff" strokeOpacity=".7" strokeWidth="2"/></svg></span>;
}

function Brand() {
  return (
    <div className="ps-brand">
<BrandLogo size="app" tone="dark"/>
    </div>
  );
}

function NavItems({ items, mobile = false }) {
  return items.map(({ to, label, end, Icon }) => (
    <NavLink
      key={to}
      to={to}
      end={end}
      className={({ isActive }) => `ps-nav-link${isActive ? " is-active" : ""}${mobile ? " ps-nav-mobile-link" : ""}`}
      aria-label={label}
    >
      <Icon aria-hidden="true" />
      <span>{label}</span>
    </NavLink>
  ));
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const isKycRoute = location.pathname === "/verify-identity";
  const setupParams = new URLSearchParams(location.search);
  const isSetupRoute = location.pathname === "/dashboard" && (setupParams.get("setup-checklist") === "1" || setupParams.get("setup-dashboard") === "1");
  const isTransactionsReference = import.meta.env.DEV && location.pathname === "/transactions" && setupParams.get("transactionsPreview") === "1";
  const isDestinationsReference = import.meta.env.DEV && ["/wallets", "/beneficiaries"].includes(location.pathname) && setupParams.get("destinationsPreview") === "1";
  const [kycStatus, setKycStatus] = useState(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [copiedAccount, setCopiedAccount] = useState(false);
  useEffect(() => {
    let cancelled = false;
    if (import.meta.env.DEV && new URLSearchParams(window.location.search).get("preview") === "welcome") {
      setKycStatus("approved");
      return () => { cancelled = true; };
    }
    opsApi.kycStatus().then((data) => { if (!cancelled) setKycStatus(data.status); }).catch(() => {});
    return () => { cancelled = true; };
  }, []);
  useEffect(() => { setShowProfileMenu(false); setShowLogoutConfirm(false); }, [location.pathname]);
  useEffect(() => {
    if (!showProfileMenu && !showLogoutConfirm) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") { setShowProfileMenu(false); setShowLogoutConfirm(false); }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [showProfileMenu, showLogoutConfirm]);
  function requestLogout() { setShowProfileMenu(false); setShowLogoutConfirm(true); }
  async function onLogout() {
    setShowLogoutConfirm(false);
    try { await logout(); } catch { /* Clear the local session and return to login even if the server is unavailable. */ }
    navigate("/login");
  }
  const initials = (user?.full_name || user?.email || "?").split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase();
  const isProfileReferencePreview = import.meta.env.DEV && new URLSearchParams(window.location.search).get("preview") === "welcome";
  const accountNumber = user?.account_number || user?.accountNumber || (isProfileReferencePreview ? "1029384756" : "");
  const bankName = user?.bank_name || user?.bankName || (isProfileReferencePreview ? "Previous Bank / PaySplit" : "PaySplit");
  const tierLabel = user?.kyc_tier || (kycStatus === "approved" ? "Tier 1" : kycStatus ? "Tier 0" : "Verification pending");
  async function onCopyAccountNumber() {
    if (!accountNumber || !navigator.clipboard?.writeText) return;
    try { await navigator.clipboard.writeText(String(accountNumber)); setCopiedAccount(true); window.setTimeout(() => setCopiedAccount(false), 1500); } catch { /* Clipboard may be blocked by the browser. */ }
  }

  return (
    <div className="ps-shell">
      {!isKycRoute && !isSetupRoute && !isTransactionsReference && !isDestinationsReference && <aside className="ps-sidebar">
        <Brand />
        <div className="ps-nav-caption">YOUR MONEY</div>
        <nav className="ps-nav" aria-label="Primary"><NavItems items={NAV} /></nav>
        <div className="ps-nav-caption ps-pref-caption">PREFERENCES</div>
        <nav className="ps-nav" aria-label="Preferences"><NavItems items={SECONDARY} /></nav>
        <div className="ps-side-bottom">
          <div className="ps-help-card">
            <div className="ps-help-icon"><CircleHelp aria-hidden="true" /></div>
            <b>Need a hand?</b>
            <p>We’re here to help you feel in control of your money.</p>
            <button type="button" onClick={() => navigate("/help")}>Visit help centre <span>→</span></button>
          </div>
          <div className="ps-profile">
            <span className="ps-avatar">{initials}</span>
            <span className="ps-profile-copy"><b>{user?.full_name || "Your account"}</b><small>Personal account</small></span>
            <button className="ps-logout" type="button" onClick={requestLogout} title="Sign out" aria-label="Sign out"><LogOut /></button>
          </div>
        </div>
      </aside>}

      <div className={`ps-workspace${isKycRoute ? " ps-workspace-kyc" : isSetupRoute ? " ps-workspace-setup" : isTransactionsReference ? " ps-workspace-transactions-reference" : isDestinationsReference ? " ps-workspace-destinations-reference" : ""}`}>
        {!isKycRoute && !isSetupRoute && !isTransactionsReference && !isDestinationsReference && <header className="ps-topbar">
          <button className="ps-mobile-brand" type="button" onClick={() => setMobileOpen((v) => !v)} aria-expanded={mobileOpen} aria-label="Open navigation"><BrandLogo size="app" tone="light"/></button>
          <div className="ps-breadcrumb">My account <span>/</span> <b>Personal</b></div>
          <div className="ps-topbar-actions">
            <span className="ps-current-date">{new Intl.DateTimeFormat("en-NG", { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date())}</span>
            <button className="ps-notification-button" onClick={() => navigate("/settings")} type="button" aria-label="Notifications"><Bell /><i /></button>
            <button className="ps-user-button" onClick={() => setShowProfileMenu((open) => !open)} type="button" aria-label="Open account menu" aria-haspopup="dialog" aria-expanded={showProfileMenu}><span className="ps-avatar">{initials}</span><span>{user?.full_name || "Account"}</span></button>
          </div>
        </header>}
        {showProfileMenu && !isKycRoute && !isSetupRoute ? <>
          <button className={`ps-profile-backdrop${isProfileReferencePreview ? " is-reference-preview" : ""}`} type="button" aria-label="Close account menu" onClick={() => setShowProfileMenu(false)} />
          <section className="ps-profile-popover" role="dialog" aria-modal="true" aria-label="Account details">
            <button className="ps-profile-close" type="button" aria-label="Close account menu" onClick={() => setShowProfileMenu(false)}><X /></button>
            <div className="ps-profile-popover-head"><ProfilePhoto user={user} referencePreview={isProfileReferencePreview}/><span><b>{user?.full_name || "Your account"}</b><small>{tierLabel}</small></span></div>
            <div className="ps-profile-details">
              <div><small>Account Number</small><strong>{accountNumber || "Not assigned"}</strong>{accountNumber ? <button type="button" className="ps-copy-account" onClick={onCopyAccountNumber} aria-label="Copy account number"><Copy />{copiedAccount ? <em>Copied</em> : null}</button> : null}</div>
              <div><small>Account Name</small><strong>{user?.full_name || "—"}</strong></div>
              <div><small>Bank Name</small><strong>{bankName}</strong></div>
            </div>
            <div className="ps-profile-popover-actions"><button type="button" onClick={requestLogout}>Log Out</button><button type="button" onClick={() => navigate("/settings")}>View Profile</button></div>
          </section>
        </> : null}
        {showLogoutConfirm && !isKycRoute && !isSetupRoute ? <>
          <button className={`ps-logout-confirm-backdrop${isProfileReferencePreview ? " is-reference-preview" : ""}`} type="button" aria-label="Cancel sign out" onClick={() => setShowLogoutConfirm(false)} />
          <section className={`ps-logout-confirm${isProfileReferencePreview ? " is-reference-preview" : ""}`} role="dialog" aria-modal="true" aria-labelledby="logout-confirm-title">
            <h2 id="logout-confirm-title">Sign out of PaySplit?</h2>
            <p>If you sign out, you’ll need to sign in again to access your account.</p>
            <div className="ps-logout-confirm-actions"><button type="button" onClick={() => setShowLogoutConfirm(false)}>Cancel</button><button type="button" onClick={onLogout}>Sign out</button></div>
          </section>
        </> : null}
        {mobileOpen && !isKycRoute && !isSetupRoute && !isTransactionsReference && !isDestinationsReference ? <div className="ps-mobile-menu"><nav className="ps-nav" aria-label="Mobile menu"><NavItems items={[...NAV, ...SECONDARY]} /></nav>{kycStatus ? <div className="ps-mobile-kyc">Identity status <StatusBadge status={kycStatus} /></div> : null}</div> : null}
        <main className="ps-main"><Outlet context={{ refreshKyc: () => opsApi.kycStatus().then((d) => setKycStatus(d.status)) }} /></main>
      </div>

      {!isKycRoute && !isSetupRoute && !isTransactionsReference && !isDestinationsReference && <nav className="ps-bottom-nav" aria-label="Primary mobile navigation"><NavItems items={[NAV[0], NAV[1], NAV[3], NAV[4]]} mobile /></nav>}
    </div>
  );
}
