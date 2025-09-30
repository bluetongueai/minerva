import './style.css';
import '@shoelace-style/shoelace/dist/components/button/button.js';
import '@shoelace-style/shoelace/dist/components/input/input.js';
import '@shoelace-style/shoelace/dist/components/icon/icon.js';
import '@shoelace-style/shoelace/dist/components/badge/badge.js';
import '@shoelace-style/shoelace/dist/components/divider/divider.js';
import { setBasePath } from '@shoelace-style/shoelace/dist/utilities/base-path.js';
import * as pdfjsLib from 'pdfjs-dist';
import { marked } from 'marked';
import DOMPurify from 'dompurify';

// Set Shoelace base path for icons
setBasePath('https://cdn.jsdelivr.net/npm/@shoelace-style/shoelace@2.19.1/cdn/');

// Configure PDF.js worker - use locally bundled worker
pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url
).toString();

// API configuration (proxied through Vite dev server)
const API_BASE_URL = '';

// Application state
interface AppState {
  currentPaper: {
    id?: string;
    title?: string;
    pdfBlob?: Blob;
    documentId?: string;
  } | null;
  conversationHistory: Array<{ role: 'user' | 'assistant'; content: string }>;
  isLoading: boolean;
  documents: Array<any>;
  sidebarCollapsed: boolean;
}

const state: AppState = {
  currentPaper: null,
  conversationHistory: [],
  isLoading: false,
  documents: [],
  sidebarCollapsed: false,
};

// UI Elements
const elements = {
  arxivSearch: document.getElementById('arxiv-search') as any,
  searchBtn: document.getElementById('search-btn') as any,
  uploadBtn: document.getElementById('upload-btn') as any,
  fileInput: document.getElementById('file-input') as HTMLInputElement,
  statusBadge: document.getElementById('status-badge') as any,
  emptyState: document.getElementById('empty-state') as HTMLElement,
  pdfContainer: document.getElementById('pdf-container') as HTMLElement,
  chatMessages: document.getElementById('chat-messages') as HTMLElement,
  chatForm: document.getElementById('chat-form') as HTMLFormElement,
  chatInput: document.getElementById('chat-input') as any,
  sendBtn: document.getElementById('send-btn') as any,
  documentSidebar: document.getElementById('document-sidebar') as HTMLElement,
  documentList: document.getElementById('document-list') as HTMLElement,
  toggleSidebar: document.getElementById('toggle-sidebar') as HTMLButtonElement,
  refreshDocsBtn: document.getElementById('refresh-docs-btn') as any,
};

// Status management
function setStatus(message: string, variant: 'neutral' | 'primary' | 'success' | 'warning' | 'danger' = 'neutral') {
  elements.statusBadge.textContent = message;
  elements.statusBadge.variant = variant;
}

// PDF Rendering
async function renderPDF(pdfBlob: Blob) {
  try {
    const arrayBuffer = await pdfBlob.arrayBuffer();
    const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;

    // Clear previous content
    elements.pdfContainer.innerHTML = '';

    // Render all pages
    const scale = 1.5;
    for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {
      const page = await pdf.getPage(pageNum);
      const viewport = page.getViewport({ scale });

      // Create canvas for this page
      const canvas = document.createElement('canvas');
      canvas.className = 'pdf-canvas max-w-full mb-8';
      const context = canvas.getContext('2d')!;

      canvas.width = viewport.width;
      canvas.height = viewport.height;

      await page.render({
        canvasContext: context,
        viewport: viewport,
      } as any).promise;

      elements.pdfContainer.appendChild(canvas);
    }

    elements.emptyState.classList.add('hidden');
    elements.pdfContainer.classList.remove('hidden');
    elements.pdfContainer.classList.add('fade-in');
  } catch (error) {
    console.error('Error rendering PDF:', error);
    setStatus('Failed to render PDF', 'danger');
  }
}

// Search arXiv
async function searchArxiv(query: string) {
  try {
    state.isLoading = true;
    setStatus('Fetching arXiv paper...', 'primary');

    // Use the correct endpoint: POST /api/documents/arxiv/{arxiv_id}
    const response = await fetch(`${API_BASE_URL}/api/documents/arxiv/${encodeURIComponent(query)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    });

    if (!response.ok) {
      const error = await response.text();
      console.error('Failed to fetch paper:', error);
      throw new Error('Failed to fetch paper');
    }

    const data = await response.json();
    console.log('ArXiv paper fetched:', data);

    state.currentPaper = {
      id: data.metadata?.arxiv_id,
      title: data.metadata?.title || 'Untitled',
      documentId: data.id,
    };

    // Try to load the PDF if available
    if (data.metadata?.pdf_path) {
      try {
        setStatus('Loading PDF...', 'primary');
        const pdfResponse = await fetch(`${API_BASE_URL}/api/documents/${data.id}/pdf`);
        if (pdfResponse.ok) {
          const pdfBlob = await pdfResponse.blob();
          state.currentPaper.pdfBlob = pdfBlob;
          await renderPDF(pdfBlob);
        } else {
          console.warn('Could not load PDF:', pdfResponse.status);
        }
      } catch (pdfError) {
        console.warn('Error loading PDF:', pdfError);
      }
    }

    enableChat();
    setStatus('Paper loaded', 'success');

    // Only show greeting if no conversation history
    if (state.conversationHistory.length === 0) {
      addChatMessage('assistant', `Paper loaded: ${state.currentPaper.title}. How can I help you understand it?`);
    }

    fetchDocuments(); // Refresh document list
  } catch (error: any) {
    console.error('Error searching arXiv:', error);
    setStatus('Failed to fetch paper', 'danger');
  } finally {
    state.isLoading = false;
  }
}

// Upload PDF
async function uploadPDF(file: File) {
  try {
    state.isLoading = true;
    setStatus('Uploading PDF...', 'primary');

    const formData = new FormData();
    formData.append('file', file);

    // Use the correct endpoint: POST /api/documents/upload
    const response = await fetch(`${API_BASE_URL}/api/documents/upload`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const error = await response.text();
      console.error('Failed to upload PDF:', error);
      throw new Error('Failed to upload PDF');
    }

    const data = await response.json();
    console.log('PDF uploaded:', data);

    state.currentPaper = {
      documentId: data.id,
      title: data.metadata?.title || data.metadata?.original_filename || file.name,
      pdfBlob: file,
    };

    await renderPDF(file);
    enableChat();
    setStatus('PDF uploaded', 'success');

    // Only show greeting if no conversation history
    if (state.conversationHistory.length === 0) {
      addChatMessage('assistant', `PDF uploaded: ${state.currentPaper.title}. Ask me anything about it!`);
    }

    fetchDocuments(); // Refresh document list
  } catch (error) {
    console.error('Error uploading PDF:', error);
    setStatus('Failed to upload PDF', 'danger');
  } finally {
    state.isLoading = false;
  }
}

// Enable chat (without clearing history)
function enableChat() {
  elements.chatInput.disabled = false;
  elements.sendBtn.disabled = false;
}

// Add chat message
function addChatMessage(role: 'user' | 'assistant', content: string) {
  const messageDiv = document.createElement('div');
  messageDiv.className = `fade-in ${role === 'user' ? 'text-right' : ''}`;

  const bubble = document.createElement('div');
  bubble.className = `inline-block px-4 py-2 rounded-2xl max-w-[85%] ${
    role === 'user'
      ? 'bg-blue-500 text-white'
      : 'bg-gray-100 text-gray-900'
  }`;

  // Render markdown for assistant messages, plain text for user
  if (role === 'assistant') {
    const html = marked.parse(content) as string;
    bubble.innerHTML = DOMPurify.sanitize(html);
    bubble.classList.add('prose', 'prose-sm', 'max-w-none');
  } else {
    bubble.textContent = content;
  }

  messageDiv.appendChild(bubble);
  elements.chatMessages.appendChild(messageDiv);
  elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;

  state.conversationHistory.push({ role, content });
}

// Send chat message
async function sendMessage(message: string) {
  if (!message.trim()) return;

  addChatMessage('user', message);
  elements.chatInput.value = '';

  try {
    setStatus('Thinking...', 'primary');

    // Convert conversation history to API format
    const messages = state.conversationHistory.map(msg => ({
      role: msg.role,
      content: msg.content
    }));

    // Use chat with index API - searches across all papers
    // If a paper is currently viewed, boost its relevance in results
    const requestBody: any = {
      messages: messages,
      max_context_documents: 5,
      include_sources: true
    };

    // If viewing a specific paper, boost chunks from that paper in search results
    if (state.currentPaper?.documentId) {
      requestBody.focus_document_id = state.currentPaper.documentId;
    }

    const response = await fetch(`${API_BASE_URL}/api/chat/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(requestBody),
    });

    if (!response.ok) {
      const errorText = await response.text();
      console.error('Chat API error:', response.status, errorText);
      throw new Error('Failed to get response');
    }

    const data = await response.json();
    addChatMessage('assistant', data.response || 'I apologize, but I could not generate a response.');
    setStatus(state.currentPaper?.documentId ? 'Document loaded' : 'Ready', 'success');
  } catch (error) {
    console.error('Error sending message:', error);
    addChatMessage('assistant', 'Sorry, I encountered an error processing your question.');
    setStatus('Error', 'danger');
  }
}

// Fetch document list
async function fetchDocuments() {
  try {
    // API excludes chunks by default - they're only for RAG, not UI
    const response = await fetch(`${API_BASE_URL}/api/documents/?limit=1000`);
    if (!response.ok) throw new Error('Failed to fetch documents');

    const data = await response.json();
    console.log('Fetched documents:', data.total, 'documents');

    state.documents = data.documents;
    renderDocumentList();

    // Enable chat if there are documents in the database
    if (state.documents.length > 0) {
      enableChat();
    }
  } catch (error) {
    console.error('Error fetching documents:', error);
  }
}

// Render document list
function renderDocumentList() {
  if (state.documents.length === 0) {
    elements.documentList.innerHTML = `
      <div class="text-center text-gray-400 text-xs py-8 px-4">
        No documents yet
      </div>
    `;
    return;
  }

  elements.documentList.innerHTML = state.documents.map(doc => {
    const title = doc.metadata?.title || doc.metadata?.original_filename || 'Untitled';
    const truncatedTitle = title.length > 40 ? title.substring(0, 37) + '...' : title;
    const isActive = state.currentPaper?.documentId === doc.id;

    return `
      <div class="document-item ${isActive ? 'bg-blue-50' : 'hover:bg-gray-50'} px-4 py-3 cursor-pointer border-b border-gray-100 transition-colors" data-doc-id="${doc.id}">
        <div class="text-sm font-medium text-gray-900 leading-tight">${truncatedTitle}</div>
        ${doc.metadata?.arxiv_id ? `<div class="text-xs text-gray-500 mt-1">arXiv: ${doc.metadata.arxiv_id}</div>` : ''}
      </div>
    `;
  }).join('');

  // Add click listeners
  elements.documentList.querySelectorAll('.document-item').forEach(item => {
    item.addEventListener('click', () => {
      const docId = item.getAttribute('data-doc-id');
      if (docId) selectDocument(docId);
    });
  });
}

// Select a document
async function selectDocument(docId: string) {
  try {
    setStatus('Loading document...', 'primary');

    const doc = state.documents.find(d => d.id === docId);
    if (!doc) {
      console.error('Document not found:', docId);
      return;
    }

    state.currentPaper = {
      documentId: docId,
      title: doc.metadata?.title || doc.metadata?.original_filename || 'Untitled',
      id: doc.metadata?.arxiv_id,
    };

    // Try to load PDF if available
    let pdfLoaded = false;
    if (doc.metadata?.pdf_path) {
      try {
        console.log('Loading PDF from:', `/api/documents/${docId}/pdf`);
        const pdfResponse = await fetch(`${API_BASE_URL}/api/documents/${docId}/pdf`);
        console.log('PDF response status:', pdfResponse.status);

        if (pdfResponse.ok) {
          const pdfBlob = await pdfResponse.blob();
          console.log('PDF blob size:', pdfBlob.size);
          state.currentPaper.pdfBlob = pdfBlob;
          await renderPDF(pdfBlob);
          pdfLoaded = true;
        } else {
          console.error('Failed to fetch PDF:', pdfResponse.status, pdfResponse.statusText);
        }
      } catch (error) {
        console.error('Error loading PDF:', error);
      }
    } else {
      console.log('No pdf_path in document metadata');
    }

    if (!pdfLoaded) {
      // Show empty state if no PDF available
      elements.pdfContainer.classList.add('hidden');
      elements.emptyState.classList.remove('hidden');
    }

    enableChat();
    setStatus('Document loaded', 'success');

    // Only show greeting if no conversation history
    if (state.conversationHistory.length === 0) {
      addChatMessage('assistant', `Document loaded: ${state.currentPaper.title}. How can I help you understand it?`);
    }

    renderDocumentList(); // Re-render to highlight active document
  } catch (error) {
    console.error('Error selecting document:', error);
    setStatus('Failed to load document', 'danger');
  }
}

// Toggle sidebar
function toggleSidebar() {
  state.sidebarCollapsed = !state.sidebarCollapsed;

  if (state.sidebarCollapsed) {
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

// Event Listeners
elements.searchBtn.addEventListener('click', () => {
  const query = elements.arxivSearch.value;
  if (query) searchArxiv(query);
});

elements.arxivSearch.addEventListener('keypress', (e: KeyboardEvent) => {
  if (e.key === 'Enter') {
    const query = elements.arxivSearch.value;
    if (query) searchArxiv(query);
  }
});

elements.uploadBtn.addEventListener('click', () => {
  elements.fileInput.click();
});

elements.fileInput.addEventListener('change', (e: Event) => {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (file && file.type === 'application/pdf') {
    uploadPDF(file);
  }
});

elements.chatForm.addEventListener('submit', (e: Event) => {
  e.preventDefault();
  const message = elements.chatInput.value;
  if (message) sendMessage(message);
});

elements.toggleSidebar.addEventListener('click', () => {
  toggleSidebar();
});

elements.refreshDocsBtn.addEventListener('click', () => {
  fetchDocuments();
});

// Initialize
console.log('Minerva initialized');
setStatus('Ready', 'success');
fetchDocuments();
