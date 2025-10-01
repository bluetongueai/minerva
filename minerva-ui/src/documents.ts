/**
 * Document management functionality
 */

import { state } from './state';
import { elements, setStatus, enableChat, hidePDFContainer } from './ui';
import { fetchArxivPaper, uploadPDF as apiUploadPDF, fetchDocumentPDF, fetchDocuments as apiFetchDocuments } from './api';
import { renderPDF } from './pdf';
import { addChatMessage } from './chat';

/**
 * Search and fetch a paper from arXiv
 */
export async function searchArxiv(query: string): Promise<void> {
  try {
    state.isLoading = true;
    setStatus('Fetching arXiv paper...', 'primary');

    const data = await fetchArxivPaper(query);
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
        const pdfBlob = await fetchDocumentPDF(data.id);
        state.currentPaper.pdfBlob = pdfBlob;
        await renderPDF(pdfBlob);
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

/**
 * Upload a PDF file
 */
export async function uploadPDF(file: File): Promise<void> {
  try {
    state.isLoading = true;
    setStatus('Uploading PDF...', 'primary');

    const data = await apiUploadPDF(file);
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

/**
 * Fetch and update the document list
 */
export async function fetchDocuments(): Promise<void> {
  try {
    const data = await apiFetchDocuments();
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

/**
 * Render the document list in the sidebar
 */
export function renderDocumentList(): void {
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

/**
 * Select and display a document
 */
export async function selectDocument(docId: string): Promise<void> {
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
        const pdfBlob = await fetchDocumentPDF(docId);
        console.log('PDF blob size:', pdfBlob.size);
        state.currentPaper.pdfBlob = pdfBlob;
        await renderPDF(pdfBlob);
        pdfLoaded = true;
      } catch (error) {
        console.error('Error loading PDF:', error);
      }
    } else {
      console.log('No pdf_path in document metadata');
    }

    if (!pdfLoaded) {
      // Show empty state if no PDF available
      hidePDFContainer();
    }

    enableChat();
    setStatus('Document loaded', 'success');

    renderDocumentList(); // Re-render to highlight active document
  } catch (error) {
    console.error('Error selecting document:', error);
    setStatus('Failed to load document', 'danger');
  }
}
