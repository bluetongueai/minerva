/**
 * Type definitions for the Minerva application
 */

export interface AppState {
  currentPaper: {
    id?: string;
    title?: string;
    pdfBlob?: Blob;
    documentId?: string;
  } | null;
  conversationHistory: Array<ChatMessage>;
  isLoading: boolean;
  documents: Array<Document>;
  sidebarCollapsed: boolean;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface Document {
  id: string;
  content: string;
  metadata?: DocumentMetadata;
  embedding?: number[];
}

export interface DocumentMetadata {
  title?: string;
  arxiv_id?: string;
  authors?: string[];
  abstract?: string;
  categories?: string[];
  pdf_path?: string;
  original_filename?: string;
  code_links?: string[];
  dataset_links?: string[];
  references?: string[];
}

export interface ChatRequest {
  messages: ChatMessage[];
  metadata_filter?: Record<string, any>;
  max_context_documents?: number;
  include_sources?: boolean;
  focus_document_id?: string;
}

export interface ChatResponse {
  response: string;
  sources?: Array<{
    document_id: string;
    content: string;
    metadata?: DocumentMetadata;
  }>;
}

export type StatusVariant = 'neutral' | 'primary' | 'success' | 'warning' | 'danger';
