/**
 * Application state management
 */

import type { AppState } from './types';

export const state: AppState = {
  currentPaper: null,
  conversationHistory: [],
  isLoading: false,
  documents: [],
  sidebarCollapsed: false,
};
