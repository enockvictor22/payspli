import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { Loading } from "./components/common";
import { AuthProvider, useAuth } from "./context/AuthContext";
import AppLayout from "./layouts/AppLayout";
import { ForgotPasswordPage, ResetPasswordPage, VerifyEmailPage } from "./pages/AuthPages";
import DashboardPage from "./pages/DashboardPage";
import LandingPage from "./pages/LandingPage";
import HelpPage from "./pages/HelpPage";
import { BeneficiariesPage, WalletsPage } from "./pages/DestinationsPages";
import KycPage from "./pages/KycPage";
import RulesPage from "./pages/RulesPage";
import SettingsPage from "./pages/SettingsPage";
import TransactionsPage from "./pages/TransactionsPage";
import ReferencePreviewRoute from "./pages/ReferencePreviews";
import { AboutPage, BlogPage, ContactPage } from "./pages/MarketingPages";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading message="Restoring your session…" />;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/reference/:screen?/:sub?" element={<ReferencePreviewRoute />} />
          <Route path="/" element={<LandingPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/blog" element={<BlogPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/login" element={<LandingPage />} />
          <Route path="/register" element={<LandingPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/wallets" element={<WalletsPage />} />
            <Route path="/beneficiaries" element={<BeneficiariesPage />} />
            <Route path="/rules" element={<RulesPage />} />
            <Route path="/transactions" element={<TransactionsPage />} />
            <Route path="/verify-identity" element={<KycPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/help" element={<HelpPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
