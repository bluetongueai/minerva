/**
 * Chat functionality for conversational interactions
 */

import { marked } from 'marked';
import DOMPurify from 'dompurify';
import { state } from './state';
import { elements, setStatus } from './ui';
import { sendChatMessage } from './api';
import { DEFAULT_MAX_CONTEXT_DOCUMENTS } from './config';
import type { ChatMessage } from './types';

/**
 * Add a chat message to the UI
 */
export function addChatMessage(role: 'user' | 'assistant', content: string): void {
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

/**
 * Show thinking indicator
 */
function showThinkingIndicator(): HTMLElement {
  const thinkingDiv = document.createElement('div');
  thinkingDiv.className = 'fade-in thinking-indicator';
  thinkingDiv.id = 'thinking-indicator';

  const bubble = document.createElement('div');
  bubble.className = 'inline-block px-4 py-2 rounded-2xl bg-gray-100 text-gray-500 text-sm italic';
  bubble.innerHTML = `
    <span class="inline-flex items-center gap-2">
      <span class="thinking-dots">Thinking</span>
      <span class="thinking-animation">
        <span>.</span><span>.</span><span>.</span>
      </span>
    </span>
  `;

  thinkingDiv.appendChild(bubble);
  elements.chatMessages.appendChild(thinkingDiv);
  elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;

  return thinkingDiv;
}

/**
 * Remove thinking indicator
 */
function removeThinkingIndicator(): void {
  const thinkingIndicator = document.getElementById('thinking-indicator');
  if (thinkingIndicator) {
    thinkingIndicator.remove();
  }
}

/**
 * Send a message and handle the response
 */
export async function sendMessage(message: string): Promise<void> {
  if (!message.trim()) return;

  addChatMessage('user', message);
  elements.chatInput.value = '';

  showThinkingIndicator();

  try {
    setStatus('Thinking...', 'primary');

    // Convert conversation history to API format
    const messages: ChatMessage[] = state.conversationHistory.map(msg => ({
      role: msg.role,
      content: msg.content
    }));

    // Build request body
    const requestBody: any = {
      messages: messages,
      max_context_documents: DEFAULT_MAX_CONTEXT_DOCUMENTS,
      include_sources: true
    };

    // If viewing a specific paper, boost chunks from that paper in search results
    if (state.currentPaper?.documentId) {
      requestBody.focus_document_id = state.currentPaper.documentId;
    }

    const data = await sendChatMessage(requestBody);

    removeThinkingIndicator();

    addChatMessage('assistant', data.response || 'I apologize, but I could not generate a response.');
    setStatus(state.currentPaper?.documentId ? 'Document loaded' : 'Ready', 'success');
  } catch (error) {
    console.error('Error sending message:', error);

    removeThinkingIndicator();

    addChatMessage('assistant', 'Sorry, I encountered an error processing your question.');
    setStatus('Error', 'danger');
  }
}
