import './style.css';
import '@shoelace-style/shoelace/dist/components/button/button.js';
import '@shoelace-style/shoelace/dist/components/input/input.js';
import '@shoelace-style/shoelace/dist/components/icon/icon.js';
import '@shoelace-style/shoelace/dist/components/badge/badge.js';
import '@shoelace-style/shoelace/dist/components/divider/divider.js';
import { setBasePath } from '@shoelace-style/shoelace/dist/utilities/base-path.js';
import * as pdfjsLib from 'pdfjs-dist';

// Set Shoelace base path for icons
setBasePath('https://cdn.jsdelivr.net/npm/@shoelace-style/shoelace@2.19.1/cdn/');

// Configure PDF.js worker
pdfjsLib.GlobalWorkerOptions.workerSrc = `//cdnjs.cloudflare.com/ajax/libs/pdf.js/${pdfjsLib.version}/pdf.worker.min.js`;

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
}

const state: AppState = {
  currentPaper: null,
  conversationHistory: [],
  isLoading: false,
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
  pdfCanvas: document.getElementById('pdf-canvas') as HTMLCanvasElement,
  chatMessages: document.getElementById('chat-messages') as HTMLElement,
  chatForm: document.getElementById('chat-form') as HTMLFormElement,
  chatInput: document.getElementById('chat-input') as any,
  sendBtn: document.getElementById('send-btn') as any,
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
    const page = await pdf.getPage(1);

    const viewport = page.getViewport({ scale: 1.5 });
    const canvas = elements.pdfCanvas;
    const context = canvas.getContext('2d')!;

    canvas.width = viewport.width;
    canvas.height = viewport.height;

    await page.render({
      canvasContext: context,
      viewport: viewport,
    } as any).promise;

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
    setStatus('Searching arXiv...', 'primary');

    const response = await fetch(`${API_BASE_URL}/arxiv/fetch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ arxiv_id: query }),
    });

    if (!response.ok) throw new Error('Failed to fetch paper');

    const data = await response.json();
    state.currentPaper = {
      id: data.arxiv_id,
      title: data.title,
      documentId: data.id,
    };

    setStatus('Fetching PDF...', 'primary');

    // Fetch the PDF
    const pdfResponse = await fetch(`${API_BASE_URL}/documents/${data.id}`);
    if (!pdfResponse.ok) throw new Error('Failed to fetch PDF');

    const pdfData = await pdfResponse.json();
    if (pdfData.pdf_path) {
      // Try to load the PDF from the server
      const pdfFileResponse = await fetch(`${API_BASE_URL}/pdfs/${pdfData.pdf_path}`);
      if (pdfFileResponse.ok) {
        const pdfBlob = await pdfFileResponse.blob();
        state.currentPaper.pdfBlob = pdfBlob;
        await renderPDF(pdfBlob);
      }
    }

    enableChat();
    setStatus('Paper loaded', 'success');
    addChatMessage('assistant', `Paper loaded: ${data.title}. How can I help you understand it?`);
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

    const response = await fetch(`${API_BASE_URL}/documents/upload`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) throw new Error('Failed to upload PDF');

    const data = await response.json();
    state.currentPaper = {
      documentId: data.id,
      title: file.name,
      pdfBlob: file,
    };

    await renderPDF(file);
    enableChat();
    setStatus('PDF uploaded', 'success');
    addChatMessage('assistant', `PDF uploaded: ${file.name}. Ask me anything about it!`);
  } catch (error) {
    console.error('Error uploading PDF:', error);
    setStatus('Failed to upload PDF', 'danger');
  } finally {
    state.isLoading = false;
  }
}

// Enable chat
function enableChat() {
  elements.chatInput.disabled = false;
  elements.sendBtn.disabled = false;
  elements.chatMessages.innerHTML = '';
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
  bubble.textContent = content;

  messageDiv.appendChild(bubble);
  elements.chatMessages.appendChild(messageDiv);
  elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;

  state.conversationHistory.push({ role, content });
}

// Send chat message
async function sendMessage(message: string) {
  if (!message.trim() || !state.currentPaper?.documentId) return;

  addChatMessage('user', message);
  elements.chatInput.value = '';

  try {
    setStatus('Thinking...', 'primary');

    const response = await fetch(`${API_BASE_URL}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query: message,
        conversation_history: state.conversationHistory.slice(0, -1), // Exclude the message we just added
        document_ids: [state.currentPaper.documentId],
      }),
    });

    if (!response.ok) throw new Error('Failed to get response');

    const data = await response.json();
    addChatMessage('assistant', data.response || data.answer || 'I apologize, but I could not generate a response.');
    setStatus('Paper loaded', 'success');
  } catch (error) {
    console.error('Error sending message:', error);
    addChatMessage('assistant', 'Sorry, I encountered an error processing your question.');
    setStatus('Error', 'danger');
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

// Initialize
console.log('Minerva initialized');
setStatus('Ready', 'success');
