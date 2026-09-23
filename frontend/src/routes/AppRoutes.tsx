import { Navigate, Route, Routes } from "react-router";

import { AppLayout } from "@/components/layout/AppLayout";
import DashboardPage from "@/pages/DashboardPage";
import ExpensesPage from "@/pages/ExpensesPage";
import InventoryPage from "@/pages/InventoryPage";
import ItemDetailPage from "@/pages/ItemDetailPage";
import ItemEditPage from "@/pages/ItemEditPage";
import ItemNewPage from "@/pages/ItemNewPage";
import ItemsPage from "@/pages/ItemsPage";
import LoginPage from "@/pages/LoginPage";
import NotFoundPage from "@/pages/NotFoundPage";
import PartiesPage from "@/pages/PartiesPage";
import PartyDetailPage from "@/pages/PartyDetailPage";
import PartyEditPage from "@/pages/PartyEditPage";
import PartyNewPage from "@/pages/PartyNewPage";
import PaymentInDetailPage from "@/pages/PaymentInDetailPage";
import PaymentInEditPage from "@/pages/PaymentInEditPage";
import PaymentInNewPage from "@/pages/PaymentInNewPage";
import PaymentInPage from "@/pages/PaymentInPage";
import PaymentInPrintPage from "@/pages/PaymentInPrintPage";
import PaymentOutPage from "@/pages/PaymentOutPage";
import PaymentTermsSettingsPage from "@/pages/PaymentTermsSettingsPage";
import PurchaseBillDetailPage from "@/pages/PurchaseBillDetailPage";
import PurchaseBillEditPage from "@/pages/PurchaseBillEditPage";
import PurchaseBillNewPage from "@/pages/PurchaseBillNewPage";
import PurchaseBillPrintPage from "@/pages/PurchaseBillPrintPage";
import PurchaseBillsPage from "@/pages/PurchaseBillsPage";
import ReportsPage from "@/pages/ReportsPage";
import SalesInvoiceDetailPage from "@/pages/SalesInvoiceDetailPage";
import SalesInvoiceEditPage from "@/pages/SalesInvoiceEditPage";
import SalesInvoiceNewPage from "@/pages/SalesInvoiceNewPage";
import SalesInvoicePrintPage from "@/pages/SalesInvoicePrintPage";
import SalesInvoicesPage from "@/pages/SalesInvoicesPage";
import SettingsPage from "@/pages/SettingsPage";

import { ProtectedRoute } from "./ProtectedRoute";
import { PublicRoute } from "./PublicRoute";

/**
 * All application routes.
 *
 * To add a future module: create its page in src/pages, add one <Route>
 * below inside the protected block, and add its entry to
 * src/lib/navigation.ts if it should appear in the sidebar.
 */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<PublicRoute />}>
        <Route path="/login" element={<LoginPage />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/parties" element={<PartiesPage />} />
          <Route path="/parties/new" element={<PartyNewPage />} />
          <Route path="/parties/:id" element={<PartyDetailPage />} />
          <Route path="/parties/:id/edit" element={<PartyEditPage />} />
          <Route path="/items" element={<ItemsPage />} />
          <Route path="/items/new" element={<ItemNewPage />} />
          <Route path="/items/:id" element={<ItemDetailPage />} />
          <Route path="/items/:id/edit" element={<ItemEditPage />} />
          <Route path="/sales/invoices" element={<SalesInvoicesPage />} />
          <Route path="/sales/invoices/new" element={<SalesInvoiceNewPage />} />
          <Route path="/sales/invoices/:id" element={<SalesInvoiceDetailPage />} />
          <Route path="/sales/invoices/:id/edit" element={<SalesInvoiceEditPage />} />
          <Route path="/purchases/bills" element={<PurchaseBillsPage />} />
          <Route path="/purchases/bills/new" element={<PurchaseBillNewPage />} />
          <Route path="/purchases/bills/:id" element={<PurchaseBillDetailPage />} />
          <Route path="/purchases/bills/:id/edit" element={<PurchaseBillEditPage />} />
          <Route path="/payments/in" element={<PaymentInPage />} />
          <Route path="/payments/in/new" element={<PaymentInNewPage />} />
          <Route path="/payments/in/:id" element={<PaymentInDetailPage />} />
          <Route path="/payments/in/:id/edit" element={<PaymentInEditPage />} />
          <Route path="/payments/out" element={<PaymentOutPage />} />
          <Route path="/expenses" element={<ExpensesPage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/settings/payment-terms" element={<PaymentTermsSettingsPage />} />
        </Route>

        {/* Chrome-free print views — deliberately outside AppLayout (no sidebar/header). */}
        <Route path="/sales/invoices/:id/print" element={<SalesInvoicePrintPage />} />
        <Route path="/purchases/bills/:id/print" element={<PurchaseBillPrintPage />} />
        <Route path="/payments/in/:id/print" element={<PaymentInPrintPage />} />
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
