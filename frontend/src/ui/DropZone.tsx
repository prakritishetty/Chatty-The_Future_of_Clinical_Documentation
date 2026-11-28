import { useRef, useState } from 'react';
import type { DragEvent, ReactNode } from 'react';
import { Camera, Upload } from 'lucide-react';

export function DropZone({
  onFiles,
  accept = 'image/*,application/pdf',
  multiple,
  capture,
  title = 'Drop files here',
  hint,
  icon,
}: {
  onFiles: (files: File[]) => void;
  accept?: string;
  multiple?: boolean;
  capture?: boolean;
  title?: string;
  hint?: ReactNode;
  icon?: ReactNode;
}) {
  const input = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    const files = [...e.dataTransfer.files];
    if (files.length) onFiles(multiple ? files : files.slice(0, 1));
  };

  return (
    <div
      className="dropzone"
      data-over={over}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <div className="dropzone-icon">{icon ?? <Upload size={22} />}</div>
      <p className="dropzone-title">{title}</p>
      {hint && <p className="dropzone-hint">{hint}</p>}
      <div className="dropzone-actions">
        <button type="button" className="btn btn-blue btn-sm" onClick={() => input.current?.click()}>
          <Upload size={15} /> Choose {multiple ? 'files' : 'a file'}
        </button>
        {capture && (
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => cameraInput.current?.click()}>
            <Camera size={15} /> Use camera
          </button>
        )}
      </div>
      <input
        ref={input}
        type="file"
        hidden
        accept={accept}
        multiple={multiple}
        onChange={(e) => {
          if (e.target.files?.length) onFiles([...e.target.files]);
          e.target.value = '';
        }}
      />
      {capture && (
        <input
          ref={cameraInput}
          type="file"
          hidden
          accept="image/*"
          capture="environment"
          onChange={(e) => {
            if (e.target.files?.length) onFiles([...e.target.files]);
            e.target.value = '';
          }}
        />
      )}
    </div>
  );
}
