/**
 * Application configuration and constants
 */

import { setBasePath } from '@shoelace-style/shoelace/dist/utilities/base-path.js';
import * as pdfjsLib from 'pdfjs-dist';

// API configuration (proxied through Vite dev server)
export const API_BASE_URL = '';

// Set Shoelace base path for icons
setBasePath('https://cdn.jsdelivr.net/npm/@shoelace-style/shoelace@2.19.1/cdn/');

// Configure PDF.js worker - use locally bundled worker
pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url
).toString();

// PDF rendering configuration
export const PDF_SCALE = 1.5;

// Chat configuration
export const DEFAULT_MAX_CONTEXT_DOCUMENTS = 5;
