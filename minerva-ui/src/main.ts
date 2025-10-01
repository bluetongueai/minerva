/**
 * Minerva UI - Main Entry Point with Alpine.js
 *
 * This is the application entry point that creates the Alpine.js component.
 */

import './style.css';
import '@shoelace-style/shoelace/dist/components/button/button.js';
import '@shoelace-style/shoelace/dist/components/input/input.js';
import '@shoelace-style/shoelace/dist/components/icon/icon.js';
import '@shoelace-style/shoelace/dist/components/badge/badge.js';
import '@shoelace-style/shoelace/dist/components/divider/divider.js';

// Initialize configuration (sets up Shoelace and PDF.js)
import './config';

// Import Alpine
import Alpine from 'alpinejs';

// Extend Window interface for Alpine
declare global {
  interface Window {
    Alpine: typeof Alpine;
  }
}

// Import API and utility modules
import { fetchArxivPaper, uploadPDF as apiUploadPDF, fetchDocumentPDF, fetchDocuments as apiFetchDocuments, sendChatMessage } from './api';
import { renderPDF as pdfRenderPDF } from './pdf';
import { DEFAULT_MAX_CONTEXT_DOCUMENTS } from './config';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import type { Document, ChatMessage } from './types';

/**
 * Alpine.js Component
 */
Alpine.data('minervaApp', () => ({
  // State
  arxivQuery: '',
  chatInput: '',
  chatEnabled: false,
  isThinking: false,
  sidebarCollapsed: false,
  chatPanelWidth: 384, // 24rem = 384px (w-96)
  isResizingChat: false,
  status: {
    message: 'Ready',
    variant: 'success'
  },
  currentPaper: null as {
    id?: string;
    title?: string;
    pdfBlob?: Blob;
    documentId?: string;
  } | null,
  conversationHistory: [] as Array<ChatMessage & { renderedContent?: string }>,
  documents: [] as Document[],

  // Initialize
  async init() {
    console.log('Minerva Alpine component init() called');
    await this.loadDocuments();
    console.log('Documents loaded:', this.documents.length);

    // Setup resize listeners
    document.addEventListener('mousemove', (e) => this.handleChatResize(e));
    document.addEventListener('mouseup', () => this.stopChatResize());
  },

  // Chat panel resize
  startChatResize(e: MouseEvent) {
    this.isResizingChat = true;
    document.body.classList.add('resizing-chat');
    e.preventDefault();
  },

  handleChatResize(e: MouseEvent) {
    if (!this.isResizingChat) return;

    const windowWidth = window.innerWidth;
    const newWidth = windowWidth - e.clientX;

    // Min width: 320px (20rem), Max width: 800px (50rem)
    if (newWidth >= 320 && newWidth <= 800) {
      this.chatPanelWidth = newWidth;
    }
  },

  stopChatResize() {
    this.isResizingChat = false;
    document.body.classList.remove('resizing-chat');
  },

  // Status management
  setStatus(message: string, variant: 'neutral' | 'primary' | 'success' | 'warning' | 'danger' = 'neutral') {
    this.status = { message, variant };
  },

  // Document utilities
  getDocTitle(doc: Document): string {
    const title = doc.metadata?.title || doc.metadata?.original_filename || 'Untitled';
    return title.length > 40 ? title.substring(0, 37) + '...' : title;
  },

  // Load documents from API
  async loadDocuments() {
    try {
      const data = await apiFetchDocuments();
      console.log('Fetched documents:', data.total, 'documents');
      this.documents = data.documents;

      if (this.documents.length > 0) {
        this.chatEnabled = true;
      }
    } catch (error) {
      console.error('Error fetching documents:', error);
    }
  },

  // Search arXiv
  async searchArxiv() {
    if (!this.arxivQuery.trim()) return;

    try {
      this.setStatus('Fetching arXiv paper...', 'primary');

      const data = await fetchArxivPaper(this.arxivQuery);
      console.log('ArXiv paper fetched:', data);

      this.currentPaper = {
        id: data.metadata?.arxiv_id,
        title: data.metadata?.title || 'Untitled',
        documentId: data.id,
      };

      // Try to load the PDF if available
      if (data.metadata?.pdf_path) {
        try {
          this.setStatus('Loading PDF...', 'primary');
          const pdfBlob = await fetchDocumentPDF(data.id);
          this.currentPaper.pdfBlob = pdfBlob;
          await this.renderPDF(pdfBlob);
        } catch (pdfError) {
          console.warn('Error loading PDF:', pdfError);
        }
      }

      this.chatEnabled = true;
      this.setStatus('Paper loaded', 'success');

      // Only show greeting if no conversation history
      if (this.conversationHistory.length === 0) {
        this.addChatMessage('assistant', `Paper loaded: ${this.currentPaper.title}. How can I help you understand it?`);
      }

      await this.loadDocuments();
    } catch (error: any) {
      console.error('Error searching arXiv:', error);
      this.setStatus('Failed to fetch paper', 'danger');
    }
  },

  // Handle file upload
  async handleFileUpload(event: Event) {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file || file.type !== 'application/pdf') return;

    try {
      this.setStatus('Uploading PDF...', 'primary');

      const data = await apiUploadPDF(file);
      console.log('PDF uploaded:', data);

      this.currentPaper = {
        documentId: data.id,
        title: data.metadata?.title || data.metadata?.original_filename || file.name,
        pdfBlob: file,
      };

      await this.renderPDF(file);
      this.chatEnabled = true;
      this.setStatus('PDF uploaded', 'success');

      // Only show greeting if no conversation history
      if (this.conversationHistory.length === 0) {
        this.addChatMessage('assistant', `PDF uploaded: ${this.currentPaper.title}. Ask me anything about it!`);
      }

      await this.loadDocuments();
    } catch (error) {
      console.error('Error uploading PDF:', error);
      this.setStatus('Failed to upload PDF', 'danger');
    }
  },

  // Render PDF
  async renderPDF(pdfBlob: Blob) {
    try {
      await pdfRenderPDF(pdfBlob);
    } catch (error) {
      console.error('Error rendering PDF:', error);
      this.setStatus('Failed to render PDF', 'danger');
    }
  },

  // Select document
  async selectDocument(doc: Document) {
    try {
      this.setStatus('Loading document...', 'primary');

      this.currentPaper = {
        documentId: doc.id,
        title: doc.metadata?.title || doc.metadata?.original_filename || 'Untitled',
        id: doc.metadata?.arxiv_id,
      };

      // Try to load PDF if available
      if (doc.metadata?.pdf_path) {
        try {
          const pdfBlob = await fetchDocumentPDF(doc.id);
          this.currentPaper.pdfBlob = pdfBlob;
          await this.renderPDF(pdfBlob);
        } catch (error) {
          console.error('Error loading PDF:', error);
        }
      }

      this.chatEnabled = true;
      this.setStatus('Document loaded', 'success');
    } catch (error) {
      console.error('Error selecting document:', error);
      this.setStatus('Failed to load document', 'danger');
    }
  },

  // Add chat message
  addChatMessage(role: 'user' | 'assistant', content: string) {
    const message: ChatMessage & { renderedContent?: string } = { role, content };

    // Render markdown for assistant messages
    if (role === 'assistant') {
      const html = marked.parse(content) as string;
      message.renderedContent = DOMPurify.sanitize(html);
    }

    this.conversationHistory.push(message);

    // Auto-scroll to bottom after DOM update
    setTimeout(() => {
      const container = document.querySelector('[x-ref="chatMessages"]') as HTMLElement;
      if (container) {
        container.scrollTop = container.scrollHeight;
      }
    }, 0);
  },

  // Send chat message
  async sendChatMessage() {
    if (!this.chatInput.trim()) return;

    const userMessage = this.chatInput;
    this.addChatMessage('user', userMessage);
    this.chatInput = '';
    this.isThinking = true;

    try {
      this.setStatus('Thinking...', 'primary');

      // Build request body
      const requestBody: any = {
        messages: this.conversationHistory.map((msg: ChatMessage) => ({
          role: msg.role,
          content: msg.content
        })),
        max_context_documents: DEFAULT_MAX_CONTEXT_DOCUMENTS,
        include_sources: true
      };

      // If viewing a specific paper, boost chunks from that paper
      if (this.currentPaper?.documentId) {
        requestBody.focus_document_id = this.currentPaper.documentId;
      }

      const data = await sendChatMessage(requestBody);

      this.isThinking = false;
      this.addChatMessage('assistant', data.response || 'I apologize, but I could not generate a response.');
      this.setStatus(this.currentPaper?.documentId ? 'Document loaded' : 'Ready', 'success');
    } catch (error) {
      console.error('Error sending message:', error);
      this.isThinking = false;
      this.addChatMessage('assistant', 'Sorry, I encountered an error processing your question.');
      this.setStatus('Error', 'danger');
    }
  }
}));

// Start Alpine
window.Alpine = Alpine;
Alpine.start();

console.log('Minerva initialized with Alpine.js');
