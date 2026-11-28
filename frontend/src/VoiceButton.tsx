import { useState, useRef } from 'react';
import { Mic, Square, Loader2 } from 'lucide-react';
import { clinic } from './config/specialty';
import { useToast } from './ui/Toast';

export default function VoiceButton({
  onTranscript
}: {
  onTranscript: (text: string, intent: string, patientId: string | null, patientName: string | null, reason?: string | null, calculatedDate?: string | null) => void
}) {
  const notify = useToast();
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [typedCommand, setTypedCommand] = useState("");

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) audioChunksRef.current.push(event.data);
      };

      mediaRecorder.onstop = async () => {
        setIsProcessing(true);
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });

        const reader = new FileReader();
        reader.readAsDataURL(audioBlob);
        reader.onloadend = async () => {
          const base64AudioMessage = reader.result?.toString().split(',')[1];
          if (base64AudioMessage) {
            try {
              const response = await fetch(`${clinic.apiBase}/api/stt`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ audio_base64: base64AudioMessage })
              });
              const data = await response.json();

              if (!response.ok) {
                onTranscript(`Server Error: ${data.detail || 'Failed to connect'}`, "update", null, null);
                return;
              }

              onTranscript(data.transcript, data.intent, data.patient_id, data.patient_name, data.reason, data.calculated_date);
            } catch {
              onTranscript("Error", "update", null, null);
            }
          }
          setIsProcessing(false);
        };
      };

      mediaRecorder.start();
      setIsRecording(true);
    } catch {
      notify('Microphone access is blocked. Enable it in your browser settings.', 'error');
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
      mediaRecorderRef.current.stream.getTracks().forEach(track => track.stop());
    }
  };

  const submitTyped = async () => {
    if (!typedCommand.trim()) return;
    setIsProcessing(true);
    const text = typedCommand;
    setTypedCommand("");

    try {
      const response = await fetch(`${clinic.apiBase}/api/stt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text_fallback: text })
      });
      const data = await response.json();
      onTranscript(data.transcript, data.intent, data.patient_id, data.patient_name, data.reason, data.calculated_date);
    } catch {
      onTranscript("Network Error", "update", null, null, null, null);
    }
    setIsProcessing(false);
  };

  return (
    <>
      {(isRecording || isProcessing) && (
        <div className="status-strip">
          {isRecording ? (
            <>
              <div className="waveform"><span /><span /><span /><span /><span /></div>
              <span className="gold-text">Listening…</span>
            </>
          ) : (
            <>
              <Loader2 size={14} color="var(--blue)" className="spin" />
              <span>Routing clinical command…</span>
            </>
          )}
        </div>
      )}

      <div className={`command-bar ${isRecording ? 'is-recording' : ''}`}>
        <input
          type="text"
          value={typedCommand}
          onChange={(e) => setTypedCommand(e.target.value)}
          placeholder="Speak, or type a clinical command…"
          onKeyDown={(e) => { if (e.key === 'Enter') submitTyped(); }}
        />

        <button
          className={`mic-button ${isRecording ? 'is-recording' : ''}`}
          onClick={isRecording ? stopRecording : startRecording}
          disabled={isProcessing}
          aria-label={isRecording ? 'Stop recording' : 'Start recording'}
        >
          {isRecording ? <Square size={16} fill="currentColor" /> : <Mic size={19} />}
        </button>
      </div>
    </>
  );
}

