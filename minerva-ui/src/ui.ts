/**
 * UI element references and status management
 */

import type { StatusVariant } from './types';

export interface UIElements {
  arxivSearch: any;
  searchBtn: any;
  uploadBtn: any;
  fileInput: HTMLInputElement;
  statusBadge: any;
  emptyState: HTMLElement;
  pdfContainer: HTMLElement;
  chatMessages: HTMLElement;
  chatForm: HTMLFormElement;
  chatInput: any;
  sendBtn: any;
  documentSidebar: HTMLElement;
  documentList: HTMLElement;
  toggleSidebar: HTMLButtonElement;
  refreshDocsBtn: any;
}

export const elements: UIElements = {
  arxivSearch: document.getElementById('arxiv-search'),
  searchBtn: document.getElementById('search-btn'),
  uploadBtn: document.getElementById('upload-btn'),
  fileInput: document.getElementById('file-input') as HTMLInputElement,
  statusBadge: document.getElementById('status-badge'),
  emptyState: document.getElementById('empty-state') as HTMLElement,
  pdfContainer: document.getElementById('pdf-container') as HTMLElement,
  chatMessages: document.getElementById('chat-messages') as HTMLElement,
  chatForm: document.getElementById('chat-form') as HTMLFormElement,
  chatInput: document.getElementById('chat-input'),
  sendBtn: document.getElementById('send-btn'),
  documentSidebar: document.getElementById('document-sidebar') as HTMLElement,
  documentList: document.getElementById('document-list') as HTMLElement,
  toggleSidebar: document.getElementById('toggle-sidebar') as HTMLButtonElement,
  refreshDocsBtn: document.getElementById('refresh-docs-btn'),
};

/**
 * Update the status badge
 */
export function setStatus(message: string, variant: StatusVariant = 'neutral'): void {
  elements.statusBadge.textContent = message;
  elements.statusBadge.variant = variant;
}

/**
 * Enable chat inputs
 */
export function enableChat(): void {
  elements.chatInput.disabled = false;
  elements.sendBtn.disabled = false;
}

/**
 * Disable chat inputs
 */
export function disableChat(): void {
  elements.chatInput.disabled = true;
  elements.sendBtn.disabled = true;
}

/**
 * Show PDF container and hide empty state
 */
export function showPDFContainer(): void {
  elements.emptyState.classList.add('hidden');
  elements.pdfContainer.classList.remove('hidden');
  elements.pdfContainer.classList.add('fade-in');
}

/**
 * Hide PDF container and show empty state
 */
export function hidePDFContainer(): void {
  elements.pdfContainer.classList.add('hidden');
  elements.emptyState.classList.remove('hidden');
}

/**
 * Toggle sidebar collapsed state
 */
export function toggleSidebar(collapsed: boolean): void {
  if (collapsed) {
    elements.documentSidebar.style.marginLeft = '-16rem'; // -w-64
    elements.toggleSidebar.style.left = '0';
    const icon = elements.toggleSidebar.querySelector('sl-icon');
    if (icon) icon.setAttribute('name', 'chevron-right');
  } else {
    elements.documentSidebar.style.marginLeft = '0';
    elements.toggleSidebar.style.left = '16rem'; // w-64
    const icon = elements.toggleSidebar.querySelector('sl-icon');
    if (icon) icon.setAttribute('name', 'chevron-left');
  }
}
