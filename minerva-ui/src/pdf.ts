/**
 * PDF rendering functionality using PDF.js
 */

import * as pdfjsLib from 'pdfjs-dist';
import { PDF_SCALE } from './config';

/**
 * Render a PDF blob to canvases in the PDF container
 */
export async function renderPDF(pdfBlob: Blob): Promise<void> {
  try {
    const arrayBuffer = await pdfBlob.arrayBuffer();
    const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;

    // Get the PDF container (Alpine.js ref)
    const pdfContainer = document.querySelector('[x-ref="pdfContainer"]') as HTMLElement;
    if (!pdfContainer) {
      throw new Error('PDF container not found');
    }

    // Clear previous content
    pdfContainer.innerHTML = '';

    // Render all pages
    for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {
      const page = await pdf.getPage(pageNum);
      const viewport = page.getViewport({ scale: PDF_SCALE });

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

      pdfContainer.appendChild(canvas);
    }
  } catch (error) {
    console.error('Error rendering PDF:', error);
    throw error;
  }
}
