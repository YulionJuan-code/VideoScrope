/**
 * API client — connects to the FastAPI backend.
 * Falls back to mock data when backend is unreachable.
 */
import { Video, CharacterLibrary, Task, AnalysisResult } from './types';
import { mockVideos, mockLibraries, mockTasks, mockResults } from './mockData';

const API_BASE = 'http://localhost:8000/api';

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    ...init,
    headers: {
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    throw new Error(`API ${res.status}: ${await res.text()}`);
  }
  return res.json();
}

let _backendAvailable: boolean | null = null;

async function isBackendAvailable(): Promise<boolean> {
  if (_backendAvailable !== null) return _backendAvailable;
  try {
    await fetch(`${API_BASE}/health`, { signal: AbortSignal.timeout(2000) });
    _backendAvailable = true;
  } catch {
    _backendAvailable = false;
    console.warn('Backend unavailable, using mock data');
  }
  return _backendAvailable;
}

// Reset backend availability check (call when user changes settings)
export function resetBackendCheck() {
  _backendAvailable = null;
}

// ── Videos ──

export async function getVideos(): Promise<Video[]> {
  if (!(await isBackendAvailable())) return mockVideos;
  return fetchJSON<Video[]>('/videos');
}

export async function uploadVideo(file: File): Promise<Video> {
  const form = new FormData();
  form.append('file', file);
  return fetchJSON<Video>('/videos', { method: 'POST', body: form });
}

export async function registerVideo(path: string): Promise<Video> {
  const form = new FormData();
  form.append('path', path);
  return fetchJSON<Video>('/videos/register', { method: 'POST', body: form });
}

export async function deleteVideo(id: string): Promise<void> {
  if (!(await isBackendAvailable())) return;
  await fetchJSON(`/videos/${id}`, { method: 'DELETE' });
}

// ── Libraries ──

export async function getLibraries(): Promise<CharacterLibrary[]> {
  if (!(await isBackendAvailable())) return mockLibraries;
  return fetchJSON<CharacterLibrary[]>('/libraries');
}

export async function getLibrary(id: string): Promise<CharacterLibrary> {
  if (!(await isBackendAvailable())) {
    const lib = mockLibraries.find(l => l.id === id);
    if (!lib) throw new Error('Library not found');
    return lib;
  }
  return fetchJSON<CharacterLibrary>(`/libraries/${id}`);
}

export async function createLibrary(name: string): Promise<CharacterLibrary> {
  return fetchJSON<CharacterLibrary>('/libraries', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  });
}

// ── Tasks ──

export async function getTasks(): Promise<Task[]> {
  if (!(await isBackendAvailable())) return mockTasks;
  return fetchJSON<Task[]>('/tasks');
}

export async function getTask(id: string): Promise<Task> {
  if (!(await isBackendAvailable())) {
    const t = mockTasks.find(t => t.id === id);
    if (!t) throw new Error('Task not found');
    return t;
  }
  return fetchJSON<Task>(`/tasks/${id}`);
}

export async function createTask(videoId: string, libraryId: string): Promise<Task> {
  return fetchJSON<Task>('/tasks', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ videoId, libraryId }),
  });
}

// ── Results ──

export async function getResults(taskId: string): Promise<AnalysisResult> {
  if (!(await isBackendAvailable())) {
    const r = mockResults.find(r => r.taskId === taskId);
    if (!r) throw new Error('Result not found');
    return r;
  }
  return fetchJSON<AnalysisResult>(`/results/${taskId}`);
}

// ── Video streaming URL ──

export function getVideoStreamUrl(videoId: string): string {
  return `${API_BASE}/video-stream/${videoId}`;
}

// ── Settings ──

export async function getSettings() {
  if (!(await isBackendAvailable())) {
    return { frameInterval: 5, confidenceThreshold: 0.5, llmTimeout: 120 };
  }
  return fetchJSON('/settings');
}

export async function updateSettings(settings: Record<string, any>) {
  return fetchJSON('/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(settings),
  });
}
