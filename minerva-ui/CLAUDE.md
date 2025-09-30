# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a minimal, Apple-inspired frontend for the Minerva research intelligence API. It provides a clean interface for uploading PDFs, searching arXiv papers, viewing documents, and having conversational interactions with academic papers using RAG-powered chat.

The application is a **single-page vanilla TypeScript app** built with Vite - no framework dependencies (React, Vue, etc.). It uses web components (Shoelace), Tailwind CSS for styling, and PDF.js for document rendering.

## Development Commands

```bash
# Install dependencies
npm install

# Run the dev server (proxies /api to localhost:8000)
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview
```

## Architecture

### Tech Stack
- **Vite** (^7.1.7): Modern build tool and dev server with HMR
- **TypeScript** (~5.8.3): Type-safe JavaScript with strict mode enabled
- **Tailwind CSS** (^3.4.17): Utility-first CSS framework
- **Shoelace** (^2.20.1): Web component library for UI elements
- **PDF.js** (^5.4.149): Mozilla's PDF rendering library
- **Marked** (^16.3.0): Markdown parser for chat messages
- **DOMPurify** (^3.2.7): XSS sanitization for rendered markdown
- **HTMX** (^2.0.7): Included but not currently used (future enhancement)

### Application Structure

```
minerva-ui/
├── index.html          # Main HTML shell with 3-column layout
├── src/
│   ├── main.ts        # Application logic (all in one file)
│   └── style.css      # Global styles + Tailwind imports
├── vite.config.ts     # Vite configuration with proxy
├── tailwind.config.js # Tailwind customization
├── tsconfig.json      # TypeScript strict configuration
└── package.json       # Dependencies and scripts
```

### Single-File Architecture
The entire application logic lives in `src/main.ts` (~456 lines). It follows a functional programming style with:
- **State management**: Single global `state` object
- **UI references**: `elements` object with DOM element references
- **Pure functions**: Rendering and state updates
- **Event-driven**: Event listeners for user interactions
- **Async/await**: For API calls and PDF rendering

## Application State

Located in `src/main.ts:24-44`, the app maintains a simple in-memory state:

```typescript
interface AppState {
  currentPaper: {
    id?: string;           // ArXiv ID (if from arXiv)
    title?: string;        // Paper title
    pdfBlob?: Blob;        // PDF binary data
    documentId?: string;   // Backend document ID
  } | null;
  conversationHistory: Array<{
    role: 'user' | 'assistant';
    content: string
  }>;
  isLoading: boolean;
  documents: Array<any>;   // List of all documents from API
  sidebarCollapsed: boolean;
}
```

**Important**: The client manages conversation history for chat - the API is stateless.

## API Integration

### Base URL Configuration
```typescript
const API_BASE_URL = '';  // Empty string - proxied by Vite dev server
```

In development, Vite proxies `/api/*` requests to `http://localhost:8000` (configured in `vite.config.ts:18-23`).

### API Endpoints Used

#### Document Management
- `POST /api/documents/arxiv/{arxiv_id}` - Fetch paper from arXiv
- `POST /api/documents/upload` - Upload PDF file
- `GET /api/documents/` - List all documents (excludes chunks)
- `GET /api/documents/{id}/pdf` - Download PDF binary

#### Chat
- `POST /api/chat/filtered` - Conversational chat with document context

```typescript
// Example chat request
{
  messages: [
    { role: 'user', content: 'What is this paper about?' },
    { role: 'assistant', content: '...' },
    { role: 'user', content: 'Tell me more about the methodology' }
  ],
  metadata_filter: { id: documentId },
  max_context_documents: 5,
  include_sources: true
}
```

## UI Components

### Layout (3-Column Design)
1. **Left Sidebar** (`#document-sidebar`): Document list with search/upload controls
2. **Center Panel** (`#paper-viewer`): PDF viewer or empty state
3. **Right Panel** (`#chat-panel`): Conversational chat interface

### Key UI Elements
All UI elements are referenced in `src/main.ts:46-63` via the `elements` object:

- `arxivSearch`: Shoelace input for arXiv search
- `searchBtn`: Trigger arXiv fetch
- `uploadBtn`: Opens file picker
- `fileInput`: Hidden file input (PDF only)
- `statusBadge`: Top-right status indicator
- `pdfContainer`: Container for rendered PDF canvases
- `chatMessages`: Chat message container
- `chatInput`: Message input field
- `documentList`: Scrollable document list

### Shoelace Web Components
Used components from Shoelace library:
- `<sl-input>`: Text inputs with icons
- `<sl-button>`: Buttons with variants (default, primary, text)
- `<sl-icon>`: Icons from Bootstrap Icons
- `<sl-badge>`: Status badge (neutral, primary, success, warning, danger)
- `<sl-divider>`: Visual separators

Icons are loaded from CDN: `https://cdn.jsdelivr.net/npm/@shoelace-style/shoelace@2.19.1/cdn/`

## Core Functionality

### PDF Rendering
Function: `renderPDF()` in `src/main.ts:72-109`

- Uses PDF.js worker (bundled via vite-plugin-static-copy)
- Renders all pages as canvas elements
- Scale: 1.5x for readability
- Worker path: `pdfjs-dist/build/pdf.worker.min.mjs`

### ArXiv Integration
Function: `searchArxiv()` in `src/main.ts:112-165`

1. Sends POST to `/api/documents/arxiv/{arxiv_id}`
2. Stores document metadata in state
3. Fetches PDF via `/api/documents/{id}/pdf`
4. Renders PDF and enables chat
5. Refreshes document list

### PDF Upload
Function: `uploadPDF()` in `src/main.ts:168-208`

1. Creates FormData with file
2. POSTs to `/api/documents/upload`
3. Renders uploaded PDF
4. Enables chat with document
5. Refreshes document list

### Chat System
Function: `sendMessage()` in `src/main.ts:246-288`

- **Stateless API**: Client sends full conversation history
- **Markdown rendering**: Assistant messages rendered with `marked` + `DOMPurify`
- **Plain text user messages**: User messages displayed as plain text
- **Auto-scroll**: Messages container scrolls to bottom
- **Metadata filtering**: Only retrieves context from current document

### Document Management
- `fetchDocuments()` (src/main.ts:291-305): Loads document list from API
- `renderDocumentList()` (src/main.ts:308-338): Renders sidebar document list
- `selectDocument()` (src/main.ts:341-395): Loads document and PDF on click

## Design Patterns

### 1. Global State Pattern
Single source of truth in `state` object, updated via functions.

### 2. Element Reference Cache
DOM elements queried once at initialization and stored in `elements`.

### 3. Status Management
Centralized `setStatus()` function (src/main.ts:66-69) for UI feedback.

### 4. Separation of Concerns
- API calls in dedicated functions
- Rendering logic separated from business logic
- Event handlers delegate to specialized functions

### 5. Progressive Enhancement
- Empty states for missing data
- Graceful fallbacks for missing PDFs
- Loading indicators for async operations

## Styling

### Tailwind CSS
- Utility-first approach for rapid development
- Custom color palette (primary: blue shades)
- Responsive utilities (hidden, flex, grid)
- Configuration in `tailwind.config.js`

### Custom CSS (src/style.css)
- Shoelace theme import
- Fade-in animation for new elements
- Custom scrollbar styles for chat/document list
- Markdown prose styling for chat messages
- Sidebar collapse transitions

### Design Philosophy
Following Apple's design principles:
- Minimal, focused interface
- Generous white space (padding, margins)
- Clear typography (SF Pro Display fallback)
- Subtle animations (0.3s ease-in transitions)
- Content-first approach

## Configuration Files

### vite.config.ts
- **Dev server**: Port 5173
- **Proxy**: `/api` → `http://localhost:8000`
- **Static copy**: PDF.js worker bundled to `dist/assets/`
- **Build**: Output to `dist/` with sourcemaps

### tsconfig.json
- **Strict mode**: All type checking enabled
- **Target**: ES2022
- **Module**: ESNext with bundler resolution
- **No emit**: Vite handles compilation

### tailwind.config.js
- **Content**: Scans `index.html` and `src/**/*.{js,ts,jsx,tsx}`
- **Theme extension**: Custom primary color palette

### postcss.config.js
- **Plugins**: Tailwind CSS + Autoprefixer

## Current State

### Implemented Features ✅
- ArXiv paper search and fetch
- PDF upload with drag-and-drop UI
- Full PDF rendering with PDF.js
- Multi-page PDF support
- Document list sidebar with active state
- Click-to-load documents from list
- Stateless conversational chat
- Markdown rendering for assistant responses
- XSS protection with DOMPurify
- Conversation history (client-side)
- Status badge with color-coded states
- Collapsible sidebar (animation)
- Refresh documents button
- Empty states for no documents/no PDF
- Responsive 3-column layout
- Custom scrollbars
- Fade-in animations

### Not Yet Implemented ⚠️
- HTMX integration (library included but unused)
- Paper.js integration (library included but unused)
- Mobile responsive design
- Document search/filtering in sidebar
- Multiple document chat (currently one at a time)
- Citation highlighting in PDF
- Document deletion from UI
- Export chat history
- Dark mode
- Keyboard shortcuts

## Important Implementation Notes

- **No framework**: Pure TypeScript with DOM APIs - keep it simple
- **Single file**: All logic in `main.ts` - don't break into modules unless truly necessary
- **Client-side history**: Chat conversation state managed in browser, not API
- **Proxy required**: API calls only work through Vite dev proxy or production reverse proxy
- **PDF.js worker**: Must be copied to dist/assets during build (vite-plugin-static-copy)
- **Web components**: Shoelace components require slash syntax (`<sl-button />`) in HTML
- **Strict TypeScript**: All type errors must be resolved - no `any` without reason
- **XSS safety**: Always use DOMPurify when rendering user-controlled HTML
- **Async rendering**: PDF rendering blocks UI - consider web workers for large PDFs

## Development Workflow

### Adding a New Feature
1. Update `AppState` interface if new state needed
2. Add UI elements to `index.html` if needed
3. Add element references to `elements` object
4. Write function for new feature in `main.ts`
5. Add event listeners in event listener section
6. Update styles in `style.css` if needed
7. Test in dev mode with `npm run dev`

### Debugging Tips
- Check browser console for errors
- Verify API is running on port 8000
- Check Vite proxy logs for API call failures
- Use browser DevTools Network tab for request inspection
- PDF.js errors often relate to worker path misconfiguration

### Common Issues
1. **PDF not rendering**: Check worker path in `main.ts:16-19`
2. **API calls fail**: Ensure backend is running on port 8000
3. **Icons not showing**: Check Shoelace CDN path in `main.ts:13`
4. **Styles not updating**: Clear browser cache or restart Vite dev server
5. **TypeScript errors**: Run `npm run build` to see all type errors

## Code Style Guidelines

- Use `const` for immutable values, avoid `var`
- Prefer `async/await` over `.then()` chains
- Use type annotations for function parameters
- Destructure objects where appropriate
- Keep functions under 50 lines when possible
- Add comments for complex logic only
- Use meaningful variable names (no single letters except loop counters)
- Group related functions together in `main.ts`

## Future Enhancements

Potential improvements (in order of priority):
1. Mobile responsive layout
2. Document search/filter in sidebar
3. Multi-document chat context
4. Citation/reference linking in PDF
5. Export chat to markdown
6. Dark mode toggle
7. Keyboard shortcuts
8. Document annotations
9. Highlight relevant sections in PDF during chat
10. HTMX-powered live updates (document list, chat streaming)