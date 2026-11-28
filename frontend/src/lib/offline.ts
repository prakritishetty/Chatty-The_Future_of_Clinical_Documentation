import Dexie from 'dexie';
import type { Table } from 'dexie';
import { api, formData } from '../api';
import type { Draft } from '../types';

export interface PendingRecording {
  id?: number;
  blob: Blob;
  mime: string;
  patientId: string | null;
  language: string;
  createdAt: number;
}

class OfflineQueue extends Dexie {
  recordings!: Table<PendingRecording, number>;
  constructor() {
    super('chatty-offline');
    this.version(1).stores({ recordings: '++id, createdAt' });
  }
}

// Only recordings made without a connection live on the phone, and only until they upload.
export const offline = new OfflineQueue();

export async function uploadRecording(blob: Blob, mime: string, patientId: string | null, language: string): Promise<Draft> {
  const ext = mime.includes('mp4') ? 'm4a' : mime.includes('ogg') ? 'ogg' : 'webm';
  const file = new File([blob], `dictation.${ext}`, { type: mime });
  return api.post<Draft>('/voice', formData({ audio: file, patient_id: patientId, language }));
}

export async function flushQueue(): Promise<number> {
  const items = await offline.recordings.orderBy('createdAt').toArray();
  let sent = 0;
  for (const item of items) {
    try {
      await uploadRecording(item.blob, item.mime, item.patientId, item.language);
      if (item.id !== undefined) await offline.recordings.delete(item.id);
      sent += 1;
    } catch {
      break;
    }
  }
  return sent;
}
