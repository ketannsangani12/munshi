import { Navigate, Route, Routes } from "react-router";

import { AppLayout } from "@/components/layout/AppLayout";
import BankAccountDetailPage from "@/pages/BankAccountDetailPage";
import BankAccountEditPage from "@/pages/BankAccountEditPage";
import BankAccountNewPage from "@/pages/BankAccountNewPage";
import BankAccountsPage from "@/pages/BankAccountsPage";
import BankLedgerPage from "@/pages/BankLedgerPage";
import CreditNoteDetailPage from "@/pages/CreditNoteDetailPage";
import CreditNoteEditPage from "@/pages/CreditNoteEditPage";
import CreditNoteNewPage from "@/pages/CreditNoteNewPage";
import CreditNotePrintPage from "@/pages/CreditNotePrintPage";
import CreditNotesPage from "@/pages/CreditNotesPage";
import DashboardPage from "@/pages/DashboardPage";
import DebitNoteDetailPage from "@/pages/DebitNoteDetailPage";
import DebitNoteEditPage from "@/pages/DebitNoteEditPage";
import DebitNoteNewPage from "@/pages/DebitNoteNewPage";
import DebitNotePrintPage from "@/pages/DebitNotePrintPage";
import DebitNotesPage from "@/pages/DebitNotesPage";
import ExpenseDetailPage from "@/pages/ExpenseDetailPage";
import ExpenseEditPage from "@/pages/ExpenseEditPage";
import ExpenseNewPage from "@/pages/ExpenseNewPage";
import ExpensePrintPage from "@/pages/ExpensePrintPage";
import ExpensesPage from "@/pages/ExpensesPage";
import InventoryPage from "@/pages/InventoryPage";
import ItemDetailPage from "@/pages/ItemDetailPage";
import ItemEditPage from "@/pages/ItemEditPage";
import ItemNewPage from "@/pages/ItemNewPage";
import ItemsPage from "@/pages/ItemsPage";
import JobWorkEntriesPage from "@/pages/JobWorkEntriesPage";
import JobWorkDashboardPage from "@/pages/JobWorkDashboardPage";
import JobWorkAssignmentFormPage from "@/pages/JobWorkAssignmentFormPage";
import JobWorkEntryDetailPage from "@/pages/JobWorkEntryDetailPage";
import JobWorkEntryFormPage from "@/pages/JobWorkEntryFormPage";
import KarigarDetailPage from "@/pages/KarigarDetailPage";
import KarigarFormPage from "@/pages/KarigarFormPage";
import KarigarsPage from "@/pages/KarigarsPage";
import LoginPage from "@/pages/LoginPage";
import MachineDetailPage from "@/pages/MachineDetailPage";
import MachineFormPage from "@/pages/MachineFormPage";
import MachinesPage from "@/pages/MachinesPage";
import NotFoundPage from "@/pages/NotFoundPage";
import PartiesPage from "@/pages/PartiesPage";
import PartyDetailPage from "@/pages/PartyDetailPage";
import PartyEditPage from "@/pages/PartyEditPage";
import PartyLedgerPage from "@/pages/PartyLedgerPage";
import PartyNewPage from "@/pages/PartyNewPage";
import PayableSupplierDetailPage from "@/pages/PayableSupplierDetailPage";
import PayablesPage from "@/pages/PayablesPage";
import PaymentInDetailPage from "@/pages/PaymentInDetailPage";
import PaymentInEditPage from "@/pages/PaymentInEditPage";
import PaymentInNewPage from "@/pages/PaymentInNewPage";
import PaymentInPage from "@/pages/PaymentInPage";
import PaymentInPrintPage from "@/pages/PaymentInPrintPage";
import PaymentOutDetailPage from "@/pages/PaymentOutDetailPage";
import PaymentOutEditPage from "@/pages/PaymentOutEditPage";
import PaymentOutNewPage from "@/pages/PaymentOutNewPage";
import PaymentOutPage from "@/pages/PaymentOutPage";
import PaymentOutPrintPage from "@/pages/PaymentOutPrintPage";
import PaymentTermsSettingsPage from "@/pages/PaymentTermsSettingsPage";
import PurchaseBillDetailPage from "@/pages/PurchaseBillDetailPage";
import PurchaseBillEditPage from "@/pages/PurchaseBillEditPage";
import PurchaseBillNewPage from "@/pages/PurchaseBillNewPage";
import PurchaseBillPrintPage from "@/pages/PurchaseBillPrintPage";
import PurchaseBillsPage from "@/pages/PurchaseBillsPage";
import ReceivableCustomerDetailPage from "@/pages/ReceivableCustomerDetailPage";
import ReceivablesPage from "@/pages/ReceivablesPage";
import ReportPage from "@/pages/ReportPage";
import ReportsPage from "@/pages/ReportsPage";
import SalesInvoiceDetailPage from "@/pages/SalesInvoiceDetailPage";
import SalesInvoiceEditPage from "@/pages/SalesInvoiceEditPage";
import SalesInvoiceNewPage from "@/pages/SalesInvoiceNewPage";
import SalesInvoicePrintPage from "@/pages/SalesInvoicePrintPage";
import SalesInvoicesPage from "@/pages/SalesInvoicesPage";
import SettingsPage from "@/pages/SettingsPage";
import StockAdjustmentDetailPage from "@/pages/StockAdjustmentDetailPage";
import StockAdjustmentEditPage from "@/pages/StockAdjustmentEditPage";
import StockAdjustmentNewPage from "@/pages/StockAdjustmentNewPage";
import StockAdjustmentsPage from "@/pages/StockAdjustmentsPage";
import StockDetailPage from "@/pages/StockDetailPage";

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
          <Route path="/party-ledger" element={<PartyLedgerPage />} />
          <Route path="/items" element={<ItemsPage />} />
          <Route path="/items/new" element={<ItemNewPage />} />
          <Route path="/items/:id" element={<ItemDetailPage />} />
          <Route path="/items/:id/edit" element={<ItemEditPage />} />
          <Route path="/job-work/entries" element={<JobWorkEntriesPage />} />
          <Route path="/job-work/dashboard" element={<JobWorkDashboardPage />} />
          <Route path="/job-work/entries/new" element={<JobWorkEntryFormPage />} />
          <Route path="/job-work/entries/:id" element={<JobWorkEntryDetailPage />} />
          <Route path="/job-work/entries/:id/edit" element={<JobWorkEntryFormPage />} />
          <Route path="/job-work/entries/:id/assign" element={<JobWorkAssignmentFormPage />} />
          <Route
            path="/job-work/entries/:id/assignments/:assignmentId/edit"
            element={<JobWorkAssignmentFormPage />}
          />
          <Route path="/job-work/machines" element={<MachinesPage />} />
          <Route path="/job-work/machines/new" element={<MachineFormPage />} />
          <Route path="/job-work/machines/:id" element={<MachineDetailPage />} />
          <Route path="/job-work/machines/:id/edit" element={<MachineFormPage />} />
          <Route path="/job-work/karigars" element={<KarigarsPage />} />
          <Route path="/job-work/karigars/new" element={<KarigarFormPage />} />
          <Route path="/job-work/karigars/:id" element={<KarigarDetailPage />} />
          <Route path="/job-work/karigars/:id/edit" element={<KarigarFormPage />} />
          <Route path="/sales/invoices" element={<SalesInvoicesPage />} />
          <Route path="/sales/invoices/new" element={<SalesInvoiceNewPage />} />
          <Route path="/sales/invoices/:id" element={<SalesInvoiceDetailPage />} />
          <Route path="/sales/invoices/:id/edit" element={<SalesInvoiceEditPage />} />
          <Route path="/credit-notes" element={<CreditNotesPage />} />
          <Route path="/credit-notes/new" element={<CreditNoteNewPage />} />
          <Route path="/credit-notes/:id" element={<CreditNoteDetailPage />} />
          <Route path="/credit-notes/:id/edit" element={<CreditNoteEditPage />} />
          <Route path="/purchases/bills" element={<PurchaseBillsPage />} />
          <Route path="/purchases/bills/new" element={<PurchaseBillNewPage />} />
          <Route path="/purchases/bills/:id" element={<PurchaseBillDetailPage />} />
          <Route path="/purchases/bills/:id/edit" element={<PurchaseBillEditPage />} />
          <Route path="/debit-notes" element={<DebitNotesPage />} />
          <Route path="/debit-notes/new" element={<DebitNoteNewPage />} />
          <Route path="/debit-notes/:id" element={<DebitNoteDetailPage />} />
          <Route path="/debit-notes/:id/edit" element={<DebitNoteEditPage />} />
          <Route path="/payments/in" element={<PaymentInPage />} />
          <Route path="/payments/in/new" element={<PaymentInNewPage />} />
          <Route path="/payments/in/:id" element={<PaymentInDetailPage />} />
          <Route path="/payments/in/:id/edit" element={<PaymentInEditPage />} />
          <Route path="/payments/out" element={<PaymentOutPage />} />
          <Route path="/payments/out/new" element={<PaymentOutNewPage />} />
          <Route path="/payments/out/:id" element={<PaymentOutDetailPage />} />
          <Route path="/payments/out/:id/edit" element={<PaymentOutEditPage />} />
          <Route path="/expenses" element={<ExpensesPage />} />
          <Route path="/expenses/new" element={<ExpenseNewPage />} />
          <Route path="/expenses/:id" element={<ExpenseDetailPage />} />
          <Route path="/expenses/:id/edit" element={<ExpenseEditPage />} />
          <Route path="/banking/accounts" element={<BankAccountsPage />} />
          <Route path="/banking/accounts/new" element={<BankAccountNewPage />} />
          <Route path="/banking/accounts/:id" element={<BankAccountDetailPage />} />
          <Route path="/banking/accounts/:id/edit" element={<BankAccountEditPage />} />
          <Route path="/banking/ledger" element={<BankLedgerPage />} />
          <Route path="/inventory" element={<InventoryPage />} />
          <Route path="/inventory/:itemId" element={<StockDetailPage />} />
          <Route path="/stock-adjustments" element={<StockAdjustmentsPage />} />
          <Route path="/stock-adjustments/new" element={<StockAdjustmentNewPage />} />
          <Route path="/stock-adjustments/:id" element={<StockAdjustmentDetailPage />} />
          <Route path="/stock-adjustments/:id/edit" element={<StockAdjustmentEditPage />} />
          <Route path="/receivables" element={<ReceivablesPage />} />
          <Route path="/receivables/:partyId" element={<ReceivableCustomerDetailPage />} />
          <Route path="/payables" element={<PayablesPage />} />
          <Route path="/payables/:partyId" element={<PayableSupplierDetailPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/reports/:slug" element={<ReportPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/settings/payment-terms" element={<PaymentTermsSettingsPage />} />
        </Route>

        {/* Chrome-free print views — deliberately outside AppLayout (no sidebar/header). */}
        <Route path="/sales/invoices/:id/print" element={<SalesInvoicePrintPage />} />
        <Route path="/purchases/bills/:id/print" element={<PurchaseBillPrintPage />} />
        <Route path="/payments/in/:id/print" element={<PaymentInPrintPage />} />
        <Route path="/payments/out/:id/print" element={<PaymentOutPrintPage />} />
        <Route path="/expenses/:id/print" element={<ExpensePrintPage />} />
        <Route path="/credit-notes/:id/print" element={<CreditNotePrintPage />} />
        <Route path="/debit-notes/:id/print" element={<DebitNotePrintPage />} />
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
