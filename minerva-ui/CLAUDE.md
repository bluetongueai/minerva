# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a minimal, Apple-inspired frontend for the Minerva research intelligence API. It provides a clean interface for uploading PDFs, searching arXiv papers, viewing documents, and having conversational interactions with academic papers using RAG-powered chat.

The application is a **single-page Alpine.js app** built with Vite. It uses Alpine.js for reactive state management, Shoelace web components for UI elements, Tailwind CSS for styling, and PDF.js for document rendering. The codebase is modular with functionality split across focused TypeScript modules.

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
- **Alpine.js** (^3.15.0): Lightweight reactive framework for state and DOM management
- **Tailwind CSS** (^3.4.17): Utility-first CSS framework
- **Shoelace** (^2.20.1): Web component library for UI elements
- **PDF.js** (^5.4.149): Mozilla's PDF rendering library
- **PixiJS** (^8.8.2): WebGL rendering engine for PDF annotation layer (not yet implemented)
- **Marked** (^16.3.0): Markdown parser for chat messages
- **DOMPurify** (^3.2.7): XSS sanitization for rendered markdown

### Application Structure

```
minerva-ui/
├── index.html          # Main HTML shell with Alpine.js directives
├── src/
│   ├── main.ts         # Alpine.js component initialization (~304 lines)
│   ├── api.ts          # API client functions
│   ├── types.ts        # TypeScript type definitions
│   ├── config.ts       # Configuration and library setup
│   ├── pdf.ts          # PDF rendering functionality
│   ├── style.css       # Global styles + Tailwind imports
│   ├── chat.ts         # Chat utilities (if exists)
│   ├── documents.ts    # Document utilities (if exists)
│   ├── state.ts        # State utilities (if exists)
│   └── ui.ts           # UI utilities (if exists)
├── vite.config.ts      # Vite configuration with proxy
├── tailwind.config.js  # Tailwind customization
├── tsconfig.json       # TypeScript strict configuration
└── package.json        # Dependencies and scripts
```

### Alpine.js Architecture
The application uses **Alpine.js** for reactive state management and declarative UI binding:

- **Reactive State**: Alpine component data defined in `main.ts` with automatic DOM updates
- **Declarative Directives**: HTML uses `x-data`, `x-init`, `x-model`, `x-show`, `x-ref` for binding
- **Event Handling**: `@click`, `@keyup`, `@submit` directives for user interactions
- **Modular Code**: Logic split across focused modules:
  - **main.ts**: Alpine component with state and methods
  - **api.ts**: Backend API client functions
  - **types.ts**: TypeScript interfaces and types
  - **config.ts**: Configuration constants and library initialization
  - **pdf.ts**: PDF rendering with PDF.js
- **Component-Based**: Single Alpine component (`minervaApp`) manages entire application
- **No Virtual DOM**: Alpine manipulates DOM directly for lightweight performance

## Application State

The Alpine.js component (`minervaApp`) maintains reactive state in `src/main.ts:38-58`:

```typescript
// Alpine.js component data (reactive)
{
  // Input fields
  arxivQuery: string;          // ArXiv search input
  chatInput: string;           // Chat message input

  // UI state
  chatEnabled: boolean;        // Whether chat is enabled
  isThinking: boolean;         // AI is processing
  sidebarCollapsed: boolean;   // Sidebar visibility
  chatPanelWidth: number;      // Resizable chat panel width (px)
  isResizingChat: boolean;     // Chat panel resize in progress

  // Status display
  status: {
    message: string;           // Status text
    variant: StatusVariant;    // Badge color variant
  };

  // Current document
  currentPaper: {
    id?: string;               // ArXiv ID (if from arXiv)
    title?: string;            // Paper title
    pdfBlob?: Blob;            // PDF binary data
    documentId?: string;       // Backend document ID
  } | null;

  // Chat history
  conversationHistory: Array<ChatMessage & { renderedContent?: string }>;

  // Document list
  documents: Array<Document>;
}
```

**State Management Features**:
- **Reactive**: Alpine.js automatically updates DOM when state changes
- **Two-Way Binding**: `x-model` directive for form inputs
- **Computed Values**: Template expressions like `:disabled="!chatEnabled"`
- **Stateless Chat**: Client manages full conversation history - API is stateless
- **Rendered Content**: Assistant messages pre-rendered as HTML for performance

## API Integration

### Base URL Configuration
API client functions in `src/api.ts` use the configured base URL:

```typescript
// src/config.ts
export const API_BASE_URL = '';  // Empty string - proxied by Vite dev server
```

In development, Vite proxies `/api/*` requests to `http://localhost:8000` (configured in `vite.config.ts:18-23`).

### API Endpoints Used

All API functions are in `src/api.ts`:

#### Document Management
- `fetchArxivPaper(arxivId)` → `POST /api/documents/arxiv/{arxiv_id}`
- `uploadPDF(file)` → `POST /api/documents/upload`
- `fetchDocuments(limit)` → `GET /api/documents/?limit={limit}`
- `fetchDocumentPDF(documentId)` → `GET /api/documents/{id}/pdf`

#### Chat
- `sendChatMessage(request)` → `POST /api/chat/`

**Chat Request Structure** (`src/api.ts:76-81`, `src/types.ts:43-49`):
```typescript
interface ChatRequest {
  messages: ChatMessage[];           // Full conversation history
  max_context_documents?: number;    // Max documents to retrieve
  include_sources?: boolean;         // Return source citations
  focus_document_id?: string;        // Boost chunks from specific document
}

// Example usage (src/main.ts:271-283)
{
  messages: conversationHistory.map(msg => ({
    role: msg.role,
    content: msg.content
  })),
  max_context_documents: DEFAULT_MAX_CONTEXT_DOCUMENTS, // 5
  include_sources: true,
  focus_document_id: currentPaper?.documentId  // Boost current paper
}
```

**Focus Document Feature**: Chat is **multi-document by default**, retrieving context from all documents in the library. When viewing a specific paper, the `focus_document_id` parameter tells the backend to boost (prioritize) chunks from that document in the context, providing more relevant answers about the focused paper while still maintaining awareness of all documents.

## UI Components

### Layout (3-Column Design)
The UI is defined in `index.html` with Alpine.js directives:

1. **Top Navigation** (`<nav>`):
   - ArXiv search input with Enter key support
   - Upload PDF button triggering file picker
   - Status badge showing current state

2. **Left Sidebar** (collapsible):
   - Document list with click-to-select
   - Refresh button
   - Collapse/expand toggle button
   - Active document highlighting

3. **Center Panel** (`<main>`):
   - PDF viewer with multi-page rendering
   - Empty state when no document loaded

4. **Right Panel** (resizable):
   - Chat message history
   - Chat input with send button
   - Resizable width via drag handle (320px - 800px)
   - "Thinking..." animation during AI processing

### Alpine.js Directives Used

**Binding Directives**:
- `x-data="minervaApp()"`: Root component initialization
- `x-init="init()"`: Component initialization hook
- `x-model="arxivQuery"`: Two-way data binding for inputs
- `x-ref="pdfContainer"`: Element reference for imperative access
- `:style="..."`: Dynamic inline styles (e.g., chat panel width)
- `:class="..."`: Conditional CSS classes
- `x-text="..."`: Text content binding
- `x-html="..."`: HTML content binding (for markdown)

**Control Flow Directives**:
- `x-show="condition"`: Conditional visibility (keeps element in DOM)
- `x-if="condition"`: Conditional rendering (removes from DOM)
- `x-for="item in items"`: List rendering with `:key`

**Event Directives**:
- `@click="methodName"`: Click handlers
- `@keyup.enter="search"`: Keyboard shortcuts
- `@submit.prevent="send"`: Form submission
- `@change="upload"`: File input changes
- `@mousedown/@mousemove/@mouseup`: Resize drag handling

### Key UI Features

**Resizable Chat Panel** (`src/main.ts:72-93`):
- Drag handle on left edge of chat panel
- Visual feedback during resize (blue highlight)
- Min width: 320px, Max width: 800px
- Smooth cursor change on hover
- Body class toggle to prevent text selection during drag

### Shoelace Web Components
Used components from Shoelace library:
- `<sl-input>`: Text inputs with icons
- `<sl-button>`: Buttons with variants (default, primary, text)
- `<sl-icon>`: Icons from Bootstrap Icons
- `<sl-badge>`: Status badge (neutral, primary, success, warning, danger)
- `<sl-divider>`: Visual separators

Icons are loaded from CDN: `https://cdn.jsdelivr.net/npm/@shoelace-style/shoelace@2.19.1/cdn/`

## Core Functionality

### Component Initialization
**Method**: `init()` in `src/main.ts:61-69`

Called when Alpine component initializes (`x-init` directive):
1. Loads document list from API
2. Sets up mousemove/mouseup event listeners for chat panel resizing
3. Console logs initialization status

### PDF Rendering
**Module**: `src/pdf.ts` | **Method**: `renderPDF(pdfBlob)` in `src/main.ts:198-205`

- **PDF.js Worker**: Configured in `src/config.ts:15-18` (bundled via vite-plugin-static-copy)
- **Rendering Logic** (`src/pdf.ts:11-49`):
  1. Converts Blob to ArrayBuffer
  2. Loads PDF document with PDF.js
  3. Finds PDF container via Alpine `x-ref="pdfContainer"`
  4. Clears previous content
  5. Renders each page to canvas element (scale: 1.5x)
  6. Appends canvases to container
- **Worker Path**: `pdfjs-dist/build/pdf.worker.min.mjs`
- **Canvas Styling**: `.pdf-canvas.max-w-full.mb-8` (Tailwind classes)

### ArXiv Integration
**Method**: `searchArxiv()` in `src/main.ts:122-162`

Uses `fetchArxivPaper()` from `src/api.ts:11-24`:
1. Updates status to "Fetching arXiv paper..."
2. POSTs to `/api/documents/arxiv/{arxiv_id}`
3. Stores document metadata in `currentPaper` state
4. Fetches PDF blob via `fetchDocumentPDF()` if `pdf_path` exists
5. Renders PDF using `renderPDF()`
6. Enables chat (`chatEnabled = true`)
7. Adds greeting message if no conversation history
8. Refreshes document list
9. Updates status to "Paper loaded"

### PDF Upload
**Method**: `handleFileUpload(event)` in `src/main.ts:165-195`

Uses `uploadPDF()` from `src/api.ts:29-45`:
1. Validates file type (PDF only)
2. Updates status to "Uploading PDF..."
3. Creates FormData and POSTs to `/api/documents/upload`
4. Stores document metadata in `currentPaper` state
5. Renders uploaded PDF (file is already a Blob)
6. Enables chat
7. Adds greeting message if no conversation history
8. Refreshes document list
9. Updates status to "PDF uploaded"

### Chat System
**Method**: `sendChatMessage()` in `src/main.ts:259-296`

Uses `sendChatMessage()` from `src/api.ts:76-90`:
1. **Input Handling**: Validates `chatInput` not empty
2. **Add User Message**: Calls `addChatMessage('user', userMessage)`
3. **Clear Input**: Resets `chatInput` to empty string
4. **Set Thinking State**: `isThinking = true` (shows animation)
5. **Build Request**:
   - Maps `conversationHistory` to API format
   - Sets `max_context_documents` from config (5)
   - Includes `focus_document_id` if viewing specific paper
   - Sets `include_sources: true`
6. **API Call**: POSTs to `/api/chat/`
7. **Add Assistant Message**: Calls `addChatMessage('assistant', response)`
8. **Reset State**: `isThinking = false`

**Message Rendering** (`addChatMessage()` in `src/main.ts:238-256`):
- **User messages**: Plain text display
- **Assistant messages**:
  1. Parse markdown with `marked.parse()`
  2. Sanitize HTML with `DOMPurify.sanitize()`
  3. Store in `renderedContent` property
- **Auto-scroll**: Uses `setTimeout()` to scroll chat container to bottom after DOM update

### Document Management
**Method**: `loadDocuments()` in `src/main.ts:107-119`

Uses `fetchDocuments()` from `src/api.ts:63-71`:
- Fetches list of documents (limit: 1000)
- Updates `documents` array (triggers Alpine reactivity)
- Enables chat if documents exist
- Called on init and after ArXiv/upload operations

**Method**: `selectDocument(doc)` in `src/main.ts:208-235`
- Updates `currentPaper` with document metadata
- Fetches PDF blob if `pdf_path` exists
- Renders PDF
- Enables chat
- Updates status

## Design Patterns

### 1. Reactive Component Pattern (Alpine.js)
- **Single Component**: One `minervaApp` component manages entire application
- **Reactive State**: Data changes automatically trigger DOM updates
- **Declarative Binding**: HTML templates use directives (no imperative DOM manipulation)
- **Method Definitions**: Component methods called directly from HTML via Alpine directives
- **No Virtual DOM**: Alpine manipulates DOM directly for lightweight performance

### 2. Module Separation Pattern
- **API Module** (`src/api.ts`): All backend communication functions
- **Types Module** (`src/types.ts`): TypeScript interfaces and type definitions
- **Config Module** (`src/config.ts`): Constants and library initialization
- **PDF Module** (`src/pdf.ts`): PDF rendering logic with PDF.js
- **Main Module** (`src/main.ts`): Alpine component definition and initialization

### 3. Status Management Pattern
Centralized `setStatus(message, variant)` method (`src/main.ts:96-98`):
- Updates reactive `status` object
- Alpine reactivity automatically updates badge UI
- Variants: neutral, primary, success, warning, danger

### 4. Focus Document Pattern (Multi-Document Chat with Boosting)
- **Multi-document by default**: Chat retrieves context from ALL documents in the library
- When viewing a specific paper, `currentPaper.documentId` is set
- Chat requests include `focus_document_id` parameter
- Backend **boosts** (prioritizes) chunks from the focused document in context
- Still retrieves context from other documents, but gives more weight to the current paper
- Provides more relevant answers about the focused paper while maintaining awareness of the full library

### 5. Progressive Enhancement
- Empty states for missing data (Alpine `x-if` directives)
- Graceful fallbacks for missing PDFs
- Loading indicators (`isThinking` state with animation)
- Disabled states for inputs when chat unavailable

### 6. Pre-rendered Content Pattern
- Assistant messages rendered once with `marked` + `DOMPurify`
- Stored in `renderedContent` property
- Alpine `x-html` directive displays cached HTML
- Improves performance by avoiding re-rendering on updates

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
- **Framework**: Alpine.js for reactive state management
- **Modular Architecture**: Code split across focused modules (api, types, config, pdf, main)
- **ArXiv Integration**: Search and fetch papers by ID
- **PDF Management**: Upload and view PDFs with PDF.js
- **Multi-Page Rendering**: Full PDF documents rendered as canvas elements
- **Document Library**: Sidebar list with click-to-select
- **Active Document Highlighting**: Visual indicator for selected document
- **Collapsible Sidebar**: Smooth animation with toggle button
- **Refresh Documents**: Manual reload button
- **Resizable Chat Panel**: Drag handle with 320-800px width range
- **Stateless Chat**: Client-side conversation history management
- **Multi-Document Chat**: Retrieves context from all documents by default
- **Focus Document Boosting**: Optional prioritization of chunks from current paper
- **Markdown Rendering**: Assistant responses with `marked` parser
- **XSS Protection**: `DOMPurify` sanitization for all HTML content
- **Status Badge**: Color-coded states (neutral, primary, success, warning, danger)
- **Empty States**: Helpful messages when no documents/PDFs loaded
- **Loading Indicators**: "Thinking..." animation during AI processing
- **Keyboard Shortcuts**: Enter key for search and chat
- **Custom Scrollbars**: Styled for chat and document list
- **Fade-In Animations**: Smooth transitions for new elements
- **TypeScript**: Strict type checking throughout

### New Features Since Vanilla Version 🆕
- ✅ Alpine.js reactive framework (replaces manual DOM manipulation)
- ✅ Modular code structure (5+ separate modules)
- ✅ Resizable chat panel with drag handle
- ✅ Focus document boosting for context-aware multi-document chat
- ✅ Pre-rendered message content for performance
- ✅ Improved status management with reactive updates
- ✅ PixiJS library added for future annotation layer

### Not Yet Implemented ⚠️
- PixiJS annotation layer (library added but not yet implemented)
- Mobile responsive design
- Document search/filtering in sidebar
- Citation highlighting in PDF viewer
- Document deletion from UI
- Export chat history to markdown
- Dark mode toggle
- Additional keyboard shortcuts (beyond Enter)
- Chat message editing
- Conversation branching
- Source citation display in chat

## Important Implementation Notes

### Architecture
- **Alpine.js Framework**: Application uses Alpine.js for reactive state management
- **Modular Structure**: Code organized into 5+ focused modules (api, types, config, pdf, main)
- **Single Component**: One Alpine component (`minervaApp`) manages entire application
- **Declarative UI**: HTML uses Alpine directives (`x-data`, `x-model`, `x-show`, etc.) instead of imperative DOM manipulation
- **No Virtual DOM**: Alpine manipulates DOM directly for lightweight performance

### State Management
- **Reactive State**: All component data is reactive - changes automatically update DOM
- **Client-Side History**: Chat conversation state managed in browser, not API (stateless backend)
- **Multi-Document Chat**: Chat retrieves context from ALL documents in library by default
- **Focus Document Boosting**: `currentPaper.documentId` drives optional context boosting for better relevance to viewed paper

### API & Build
- **Proxy Required**: API calls only work through Vite dev proxy (`/api` → `localhost:8000`) or production reverse proxy
- **PDF.js Worker**: Must be copied to `dist/assets` during build (via `vite-plugin-static-copy`)
- **Chat Endpoint**: Changed from `/api/chat/filtered` to `/api/chat/` with `focus_document_id` parameter

### UI Components
- **Shoelace Web Components**: Used throughout for buttons, inputs, icons, badges
- **Alpine Directives**: Prefer declarative directives over imperative JavaScript
- **Element References**: Use `x-ref` for elements that need imperative access (e.g., `pdfContainer`)

### Type Safety & Security
- **Strict TypeScript**: All type errors must be resolved - avoid `any` without justification
- **Type Definitions**: Comprehensive interfaces in `src/types.ts`
- **XSS Protection**: Always use `DOMPurify.sanitize()` when rendering user-controlled HTML
- **Input Validation**: File upload validates PDF MIME type

### Performance
- **Pre-rendered Content**: Assistant messages rendered once and cached in `renderedContent`
- **PDF Rendering**: Blocks UI during rendering - consider web workers for large PDFs (future enhancement)
- **Auto-scroll**: Uses `setTimeout()` to wait for DOM update before scrolling

### Development Workflow
- **Don't Break Modularity**: Keep modules focused - API in `api.ts`, types in `types.ts`, etc.
- **Alpine Component**: All UI methods belong in the `minervaApp` component definition
- **Test Reactivity**: Changes to component data should automatically update UI

## Development Workflow

### Adding a New Feature
1. **Update Type Definitions** (`src/types.ts`):
   - Add new interfaces if needed
   - Extend existing types (e.g., `ChatRequest`, `Document`)

2. **Add API Functions** (`src/api.ts`):
   - Create new API client functions if backend endpoints added
   - Follow existing pattern: async functions with error handling

3. **Update Alpine Component** (`src/main.ts`):
   - Add new reactive data properties to component
   - Write method for new feature
   - Follow naming convention: camelCase for methods

4. **Update HTML Template** (`index.html`):
   - Add UI elements with Alpine directives
   - Use `x-model` for form inputs
   - Use `@click` for event handlers
   - Use `x-show`/`x-if` for conditional rendering
   - Use `x-ref` if imperative access needed

5. **Update Styles** (`src/style.css`):
   - Add custom CSS if Tailwind utilities insufficient
   - Follow existing patterns (custom scrollbars, animations)

6. **Test Reactivity**:
   - Run `npm run dev`
   - Verify state changes update UI automatically
   - Test error cases and edge conditions

### Debugging Tips
- **Browser Console**: Check for JavaScript errors and Alpine warnings
- **Alpine DevTools**: Use browser extension for inspecting Alpine component state
- **Network Tab**: Inspect API calls and responses in DevTools
- **Vite Logs**: Check terminal for proxy errors and build warnings
- **Reactivity Issues**: Add `console.log()` in component methods to trace state changes
- **PDF.js Errors**: Usually relate to worker path configuration (`src/config.ts:15-18`)
- **API Connection**: Verify backend running on `localhost:8000`

### Common Issues

1. **PDF not rendering**:
   - Check worker path in `src/config.ts:15-18`
   - Verify PDF.js worker copied to `dist/assets` (check `vite.config.ts:7-14`)
   - Check browser console for PDF.js errors

2. **API calls failing**:
   - Ensure backend running on port 8000
   - Check Vite proxy configuration (`vite.config.ts:18-23`)
   - Inspect Network tab for 404/500 errors

3. **Alpine reactivity not working**:
   - Verify property exists in component data (`src/main.ts:38-58`)
   - Check for typos in Alpine directives (e.g., `x-model` vs `x-models`)
   - Ensure `x-data="minervaApp()"` on root element

4. **Shoelace components not showing**:
   - Check imports in `src/main.ts:8-12`
   - Verify basePath set correctly (`src/config.ts:12`)
   - Ensure CDN accessible (network issues)

5. **TypeScript errors**:
   - Run `npm run build` to see all type errors
   - Check `src/types.ts` for interface definitions
   - Verify imports are correct

6. **Styles not updating**:
   - Clear browser cache (Cmd+Shift+R / Ctrl+Shift+R)
   - Restart Vite dev server
   - Check Tailwind content paths (`tailwind.config.js:3-6`)

7. **Chat not responding**:
   - Verify `chatEnabled` is `true`
   - Check `isThinking` state (might be stuck)
   - Inspect API response in Network tab

## Code Style Guidelines

### TypeScript
- Use `const` for immutable values, avoid `var` and `let` unless reassignment needed
- Prefer `async/await` over `.then()` chains for promises
- Always use type annotations for function parameters and return types
- Destructure objects where it improves readability
- Use interfaces from `src/types.ts` instead of inline types
- Avoid `any` type - use `unknown` or specific types

### Alpine.js
- Define all component data properties upfront (no dynamic property addition)
- Use camelCase for method names (e.g., `loadDocuments`, `sendMessage`)
- Keep component methods focused and under 50 lines when possible
- Access component data via `this.propertyName` in methods
- Use `x-ref` for DOM elements that need imperative access
- Prefer declarative Alpine directives over imperative DOM manipulation

### Code Organization
- **API functions**: Keep in `src/api.ts` (async functions with error handling)
- **Type definitions**: Keep in `src/types.ts` (interfaces, types, enums)
- **Configuration**: Keep in `src/config.ts` (constants, library setup)
- **Component methods**: Keep in `src/main.ts` Alpine component
- **Utilities**: Create new modules if needed (e.g., `src/utils.ts`)

### Naming Conventions
- **Files**: kebab-case (e.g., `api.ts`, `config.ts`)
- **Functions/Methods**: camelCase (e.g., `fetchArxivPaper`, `renderPDF`)
- **Types/Interfaces**: PascalCase (e.g., `Document`, `ChatRequest`)
- **Constants**: UPPER_SNAKE_CASE (e.g., `API_BASE_URL`, `PDF_SCALE`)

### Comments
- Add JSDoc comments for public API functions
- Add inline comments for complex logic only
- Avoid obvious comments (e.g., "// increment counter")
- Document "why" not "what" when adding comments

## Future Enhancements

### High Priority
1. **Mobile Responsive Design**: Adapt layout for phones/tablets
2. **Document Search**: Filter document list by title/author/keyword
3. **Source Citations**: Display which document chunks informed each answer
4. **Export Chat History**: Save conversations as markdown or PDF

### Medium Priority
5. **Dark Mode**: Toggle between light/dark themes with persistence
6. **Advanced Keyboard Shortcuts**: Navigate UI without mouse
7. **Document Annotations**: Highlight and note-take on PDFs using PixiJS overlay layer
8. **Citation Highlighting**: Link references in PDF to bibliography
9. **Chat Streaming**: Stream responses token-by-token (requires backend support)

### Low Priority / Future Ideas
10. **PixiJS Annotation Layer**: Add interactive annotation layer over PDF canvas
11. **Conversation Branching**: Fork conversations at any point
12. **Message Editing**: Edit and re-send previous messages
13. **Semantic Highlighting**: Highlight PDF sections relevant to chat answers
14. **Collaboration Features**: Share documents and chats with other users
15. **OCR Support**: Extract text from scanned PDFs
16. **Multi-Language Support**: Internationalization (i18n)
17. **Offline Mode**: PWA with service worker for offline access
18. **Voice Input**: Speak questions instead of typing

---

## Summary

The Minerva frontend is a modern, Alpine.js-powered single-page application for academic research. It provides a clean, Apple-inspired interface for interacting with research papers through PDF viewing and conversational AI.

### Key Technologies
- **Alpine.js** for reactive state management
- **TypeScript** for type safety
- **Vite** for fast development and building
- **Tailwind CSS** for utility-first styling
- **Shoelace** for web components
- **PDF.js** for document rendering
- **PixiJS** for future annotation layer
- **Marked + DOMPurify** for safe markdown rendering

### Architecture Highlights
- Modular code split across focused TypeScript modules
- Single Alpine component managing entire application state
- Declarative UI with Alpine directives in HTML
- Stateless chat with client-side conversation management
- Focus document feature for context-aware chat
- Resizable chat panel for flexible workspace

### Core Features
- ArXiv paper search and import
- PDF upload and multi-page rendering
- Document library with active selection
- Multi-document conversational AI chat with markdown support
- Optional context boosting for focused document discussion
- Responsive status indicators and loading states

### Development Philosophy
- **Simplicity**: Lightweight Alpine.js instead of heavy frameworks
- **Modularity**: Focused modules with clear responsibilities
- **Type Safety**: Comprehensive TypeScript types throughout
- **Security**: XSS protection with DOMPurify sanitization
- **User Experience**: Smooth animations, empty states, helpful feedback
- **Performance**: Pre-rendered content, reactive updates

When working with this codebase, always respect the modular architecture, use Alpine's reactive patterns, and maintain strict type safety. The goal is a fast, intuitive interface for academic research that feels native and polished.