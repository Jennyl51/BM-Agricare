import { apiRequest } from './api';

export function getInvoices() {
  return apiRequest('/invoices');
}

// An unfinished invoice, saved in the browser until it's submitted.
const DRAFT_KEY = 'bm_agricare_invoice_draft';

// Phones don't have localStorage, so drafts aren't saved there yet.
const canSaveDraft = () => typeof localStorage !== 'undefined';

export async function getInvoiceDraft() {
  if (!canSaveDraft()) return [];
  const saved = localStorage.getItem(DRAFT_KEY);
  return saved ? JSON.parse(saved) : [];
}

export async function setInvoiceDraft(items = []) {
  if (canSaveDraft()) localStorage.setItem(DRAFT_KEY, JSON.stringify(items));
}

export async function clearInvoiceDraft() {
  if (canSaveDraft()) localStorage.removeItem(DRAFT_KEY);
}

export async function addDraftItem(item) {
  const current = await getInvoiceDraft().catch(() => []);
  const next = Array.isArray(current) ? [...current, item] : [item];
  await setInvoiceDraft(next);
  return next;
}

export function submitInvoice({ items, invoice_photo_url = 'local-demo.pdf' }) {
  return apiRequest('/invoices', 'POST', {
    items: items.map((item) => ({ product_id: item.product_id, quantity: Number(item.quantity || 0), price: Number(item.price || 0) })),
    invoice_photo_url,
    invoice_timestamp: new Date().toISOString(),
  });
}
