# Minerva UI

A clean, minimal Alpine.js frontend for the Minerva research intelligence API. Provides an Apple-inspired interface for exploring academic papers through semantic search, PDF viewing, and conversational AI.

## Tech Stack

- **Alpine.js** (^3.15.0) - Lightweight reactive framework for state management
- **Vite** (^7.1.7) - Modern build tool with fast HMR
- **TypeScript** (~5.8.3) - Type-safe JavaScript with strict mode
- **Tailwind CSS** (^3.4.17) - Utility-first styling
- **Shoelace** (^2.20.1) - Web component library
- **PDF.js** (^5.4.149) - Mozilla's PDF rendering library
- **PixiJS** (^8.8.2) - WebGL rendering engine (for future annotation layer)
- **Marked** (^16.3.0) - Markdown parser
- **DOMPurify** (^3.2.7) - XSS sanitization

## Quick Start

```bash
# Install dependencies
npm install

# Start dev server (proxies /api to localhost:8000)
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview
```

## Prerequisites

- **Node.js** (v18+)
- **Minerva API** running on `localhost:8000` (see `../minerva-api/`)

## Project Structure

```
minerva-ui/
├── index.html          # Main HTML shell with Alpine.js directives
├── src/
│   ├── main.ts         # Alpine.js component initialization (~304 lines)
│   ├── api.ts          # API client functions
│   ├── types.ts        # TypeScript type definitions
│   ├── config.ts       # Configuration and library setup
│   ├── pdf.ts          # PDF rendering functionality
│   └── style.css       # Global styles + Tailwind imports
├── vite.config.ts      # Vite configuration with proxy
├── tailwind.config.js  # Tailwind customization
└── tsconfig.json       # TypeScript strict configuration
```

## Architecture

### Alpine.js Reactive Framework

The application uses **Alpine.js** for declarative, reactive state management:

- **Single Component**: One `minervaApp` component manages entire application
- **Reactive State**: Data changes automatically trigger DOM updates
- **Declarative Directives**: HTML uses `x-data`, `x-model`, `x-show`, `x-if`, `@click` for binding
- **No Virtual DOM**: Alpine manipulates DOM directly for lightweight performance
- **Modular Code**: Logic split across focused TypeScript modules

### Key Features

#### Document Management
- **ArXiv Integration**: Search and fetch papers by ArXiv ID with automatic processing
- **PDF Upload**: Upload and store PDFs with backend persistence
- **Document Library**: Sidebar list with click-to-select and active highlighting
- **Multi-Page Rendering**: Full PDF documents rendered as canvas elements with PDF.js

#### Conversational AI
- **Multi-Document Chat**: Retrieves context from ALL documents in library by default
- **Focus Document Boosting**: Optional prioritization of chunks from currently viewed paper
- **Stateless Design**: Client manages full conversation history (API is stateless)
- **Markdown Rendering**: Rich formatting for assistant responses with code highlighting
- **XSS Protection**: All content sanitized with DOMPurify
- **Source Attribution**: Optional citation tracking for retrieved context

#### User Interface
- **3-Column Layout**: Collapsible sidebar, center PDF viewer, resizable chat panel
- **Resizable Chat**: Drag handle with 320-800px width range
- **Status Badge**: Color-coded states (neutral, primary, success, warning, danger)
- **Loading Indicators**: "Thinking..." animation during AI processing
- **Empty States**: Helpful messages when no documents loaded
- **Keyboard Shortcuts**: Enter key for search and chat submission

## Usage

### Basic Workflow

1. **Start the Backend**:
   ```bash
   cd ../minerva-api
   uv run api
   ```

2. **Start the Frontend**:
   ```bash
   npm run dev
   ```

3. **Open Browser**: Navigate to `http://localhost:5173`

4. **Load a Paper**:
   - **Option A**: Enter ArXiv ID (e.g., `2301.07041`) and press Enter
   - **Option B**: Click "Upload PDF" and select a local PDF file

5. **Chat**: Ask questions about the paper in natural language

### Multi-Document Chat

By default, chat retrieves context from **all documents** in your library:

- **Global Knowledge**: Ask questions spanning multiple papers
- **Comparison Queries**: "How does paper X compare to paper Y?"
- **Literature Review**: "What papers discuss topic Z?"

When viewing a specific paper, the `focus_document_id` parameter **boosts** chunks from that paper in the context, providing more relevant answers while maintaining awareness of other documents.

### Keyboard Shortcuts

- **Enter**: Submit ArXiv search (when in search input)
- **Enter**: Send chat message (when in chat input)
- **Shift+Enter**: Add newline in chat (future enhancement)

## API Integration

The frontend communicates with the Minerva API via these endpoints:

### Document Management
- `POST /api/documents/arxiv/{arxiv_id}` - Fetch ArXiv paper
- `POST /api/documents/upload` - Upload PDF file
- `GET /api/documents/` - List documents (paginated)
- `GET /api/documents/{id}/pdf` - Retrieve PDF blob

### Chat
- `POST /api/chat/` - Stateless chat with optional document focus

**Chat Request Structure**:
```typescript
{
  messages: ChatMessage[];           // Full conversation history
  max_context_documents?: number;    // Max documents to retrieve (default: 5)
  include_sources?: boolean;         // Return source citations (default: true)
  focus_document_id?: string;        // Boost chunks from specific document
}
```

## Configuration

### Development Proxy

Vite dev server automatically proxies `/api/*` requests to `http://localhost:8000` (configured in `vite.config.ts`).

### Environment Variables

Currently, all configuration is hardcoded. Future versions will support:

- `VITE_API_BASE_URL` - Override API endpoint
- `VITE_MAX_CONTEXT_DOCS` - Default context document limit
- `VITE_ENABLE_DEBUG` - Enable debug logging

### PDF.js Worker

The PDF.js worker is bundled via `vite-plugin-static-copy` and copied to `dist/assets/` during build. Worker path is configured in `src/config.ts`.

## Development

### Code Structure

#### Alpine.js Component (`src/main.ts`)

The `minervaApp` component contains:
- **Reactive State**: `arxivQuery`, `chatInput`, `currentPaper`, `conversationHistory`, etc.
- **Methods**: `init()`, `searchArxiv()`, `handleFileUpload()`, `sendChatMessage()`, etc.
- **Event Handlers**: Called directly from HTML via Alpine directives

#### API Client (`src/api.ts`)

All backend communication functions:
- `fetchArxivPaper(arxivId)` - Fetch paper from ArXiv
- `uploadPDF(file)` - Upload PDF file
- `fetchDocuments(limit)` - List documents
- `sendChatMessage(request)` - Send chat message
- `fetchDocumentPDF(documentId)` - Get PDF blob

#### Type Definitions (`src/types.ts`)

TypeScript interfaces for:
- `Document`, `Paper`, `PaperOverview`
- `ChatMessage`, `ChatRequest`, `ChatResponse`
- `ApiResponse<T>`, `StatusVariant`

#### PDF Rendering (`src/pdf.ts`)

PDF.js integration:
- `renderPDF(blob, container)` - Render all pages to canvas elements
- Multi-page support with configurable scale (1.5x default)

### Adding a Feature

1. **Update Types** (`src/types.ts`): Add new interfaces
2. **Add API Function** (`src/api.ts`): Create backend client function
3. **Update Component** (`src/main.ts`): Add state and methods
4. **Update HTML** (`index.html`): Add UI with Alpine directives
5. **Update Styles** (`src/style.css`): Add custom CSS if needed

### Debugging

- **Console**: Check for JavaScript errors and Alpine warnings
- **Network Tab**: Inspect API calls and responses
- **Alpine DevTools**: Browser extension for state inspection
- **Vite Logs**: Terminal shows proxy errors and build warnings

## Design Philosophy

Following Apple's design principles:

- **Minimal Interface**: Clean, focused UI without clutter
- **Generous White Space**: Comfortable padding and margins
- **Clear Typography**: SF Pro Display font with readable sizes
- **Subtle Animations**: 0.3s transitions for smooth interactions
- **Content-First**: Document and chat take center stage
- **Progressive Enhancement**: Graceful fallbacks for missing data
- **Responsive Feedback**: Status indicators and loading states

## Current State

### Implemented ✅
- Alpine.js reactive framework
- Modular code architecture (5+ focused modules)
- ArXiv search and import
- PDF upload with backend persistence
- Multi-page PDF rendering with PDF.js
- Document library with active selection
- Collapsible sidebar with smooth animation
- Resizable chat panel (320-800px)
- Multi-document chat with context retrieval
- Focus document boosting for current paper
- Markdown rendering with XSS protection
- Pre-rendered message content for performance
- Status badge with color-coded states
- Loading indicators and empty states
- Keyboard shortcuts (Enter)

### Not Yet Implemented ⚠️
- PixiJS annotation layer (library added but not implemented)
- Mobile responsive design
- Document search/filtering in sidebar
- Citation highlighting in PDF viewer
- Source citation display in chat
- Document deletion from UI
- Export chat history
- Dark mode toggle
- Advanced keyboard shortcuts
- Message editing
- Conversation branching

## Performance Considerations

- **Pre-rendered Content**: Assistant messages rendered once with `marked` + `DOMPurify`, cached in `renderedContent`
- **Alpine Reactivity**: Minimal DOM updates via Alpine's reactive system
- **PDF Rendering**: Blocks UI during render - consider web workers for large PDFs (future enhancement)
- **Auto-scroll**: Uses `setTimeout()` to wait for DOM update before scrolling

## Security

- **XSS Protection**: All HTML content sanitized with DOMPurify
- **Input Validation**: File uploads validate PDF MIME type
- **Markdown Parsing**: Safe rendering with `marked` + DOMPurify
- **Type Safety**: Strict TypeScript prevents many runtime errors

## Browser Support

- **Modern Browsers**: Chrome 90+, Firefox 88+, Safari 14+, Edge 90+
- **ES2022**: Requires native async/await, optional chaining, nullish coalescing
- **Web Components**: Shoelace requires Custom Elements support
- **Canvas API**: PDF.js requires HTML5 canvas

## Troubleshooting

### PDF not rendering
- Check worker path in `src/config.ts`
- Verify worker copied to `dist/assets/` during build
- Check browser console for PDF.js errors

### API calls failing
- Ensure backend running on `localhost:8000`
- Check Vite proxy configuration in `vite.config.ts`
- Inspect Network tab for 404/500 errors

### Alpine reactivity not working
- Verify property exists in component data
- Check for typos in Alpine directives
- Ensure `x-data="minervaApp()"` on root element

### Shoelace components not showing
- Check imports in `src/main.ts`
- Verify basePath set correctly in `src/config.ts`
- Ensure CDN accessible

## Contributing

1. Follow existing code style and patterns
2. Use TypeScript with strict mode (no `any` types)
3. Add types to `src/types.ts` for new data structures
4. Keep modules focused (API in `api.ts`, types in `types.ts`, etc.)
5. Use Alpine directives for UI interactions (avoid imperative DOM manipulation)
6. Test reactivity: state changes should automatically update UI
7. Run `npm run build` to check for type errors before committing

## License

See repository root for license information.

## Related Documentation

- **Project Overview**: `../CLAUDE.md` - Root documentation
- **Backend API**: `../minerva-api/CLAUDE.md` - API architecture
- **Frontend Details**: `./CLAUDE.md` - Detailed frontend documentation