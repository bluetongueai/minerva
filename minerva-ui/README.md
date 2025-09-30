# Minerva UI

A clean, minimal frontend for the Minerva research intelligence API.

## Tech Stack

- **Vite** - Build system
- **TypeScript** - Type-safe JavaScript
- **Tailwind CSS** - Utility-first styling
- **Shoelace** - Web components
- **HTMX** - Dynamic interactivity
- **PDF.js** - PDF rendering

## Development

```bash
# Install dependencies
npm install

# Start dev server (proxies API requests to localhost:8000)
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview
```

## Usage

1. Make sure the Minerva API is running on `localhost:8000`
2. Start the dev server with `npm run dev`
3. Open http://localhost:5173
4. Upload a PDF or search for a paper by arXiv ID
5. Chat with the paper using natural language

## Features

- **ArXiv Integration** - Search and fetch papers directly from arXiv
- **PDF Upload** - Upload your own PDF documents
- **PDF Viewer** - View papers in a clean, distraction-free interface
- **Conversational Chat** - Ask questions about the paper and get AI-powered answers
- **Conversation History** - Maintains context across multiple questions
- **Reactive UI** - Real-time status updates and smooth transitions

## Design Philosophy

Following Apple's design principles:
- Minimal, focused interface
- Generous white space
- Clear typography
- Subtle animations
- Content-first approach