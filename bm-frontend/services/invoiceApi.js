import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiRequest } from './api';
import { getSession } from './storage';

export function getInvoices() {
  return apiRequest('/invoices');
}

// An unfinished invoice, saved on this device until it's submitted. Each user has their own.
async function getDraftKey() {
  const session = await getSession();
  return session ? `bm_agricare_invoice_draft_${session.username}` : null;
}

export async function getInvoiceDraft() {
  const key = await getDraftKey();
  const saved = key ? await AsyncStorage.getItem(key) : null;
  return saved ? JSON.parse(saved) : [];
}

export async function setInvoiceDraft(items = []) {
  const key = await getDraftKey();
  if (key) await AsyncStorage.setItem(key, JSON.stringify(items));
}

export async function clearInvoiceDraft() {
  const key = await getDraftKey();
  if (key) await AsyncStorage.removeItem(key);
}

export function submitInvoice({ items, invoice_photo_url = 'local-demo.pdf' }) {
  return apiRequest('/invoices', 'POST', {
    items: items.map((item) => ({ product_id: item.product_id, quantity: Number(item.quantity || 0), price: Number(item.price || 0) })),
    invoice_photo_url,
    invoice_timestamp: new Date().toISOString(),
  });
}
