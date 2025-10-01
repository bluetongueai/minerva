/**
 * API client functions for interacting with the Minerva backend
 */

import { API_BASE_URL } from './config';
import type { ChatRequest, ChatResponse, Document } from './types';

/**
 * Fetch a paper from arXiv by ID
 */
export async function fetchArxivPaper(arxivId: string): Promise<Document> {
  const response = await fetch(`${API_BASE_URL}/api/documents/arxiv/${encodeURIComponent(arxivId)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
  });

  if (!response.ok) {
    const error = await response.text();
    console.error('Failed to fetch paper:', error);
    throw new Error('Failed to fetch paper');
  }

  return await response.json();
}

/**
 * Upload a PDF file
 */
export async function uploadPDF(file: File): Promise<Document> {
  const formData = new FormData();
  formData.append('file', file);

  const response = await fetch(`${API_BASE_URL}/api/documents/upload`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    const error = await response.text();
    console.error('Failed to upload PDF:', error);
    throw new Error('Failed to upload PDF');
  }

  return await response.json();
}

/**
 * Fetch PDF binary for a document
 */
export async function fetchDocumentPDF(documentId: string): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}/api/documents/${documentId}/pdf`);

  if (!response.ok) {
    throw new Error(`Failed to fetch PDF: ${response.status} ${response.statusText}`);
  }

  return await response.blob();
}

/**
 * Fetch list of all documents
 */
export async function fetchDocuments(limit: number = 1000): Promise<{ documents: Document[]; total: number }> {
  const response = await fetch(`${API_BASE_URL}/api/documents/?limit=${limit}`);

  if (!response.ok) {
    throw new Error('Failed to fetch documents');
  }

  return await response.json();
}

/**
 * Send a chat message
 */
export async function sendChatMessage(request: ChatRequest): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE_URL}/api/chat/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const errorText = await response.text();
    console.error('Chat API error:', response.status, errorText);
    throw new Error('Failed to get response');
  }

  return await response.json();
}
