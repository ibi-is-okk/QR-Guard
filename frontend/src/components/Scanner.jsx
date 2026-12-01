import { useEffect, useRef, useState } from 'react';
import { Html5Qrcode, Html5QrcodeSupportedFormats } from 'html5-qrcode';
import { Camera, CameraOff, ImagePlus, RefreshCw, ScanLine, UploadCloud } from 'lucide-react';
import SegmentedControl from './SegmentedControl.jsx';

const MODES = [
  { value: 'camera', label: 'Camera', icon: Camera },
  { value: 'upload', label: 'Upload image', icon: ImagePlus },
];

const FILE_REGION_ID = 'qr-file-region';

const canvasToFile = canvas => new Promise((resolve, reject) => {
  canvas.toBlob(blob => {
    if (!blob) {
      reject(new Error('Canvas export failed.'));
      return;
    }
    resolve(new File([blob], 'qr.png', { type: 'image/png' }));
  }, 'image/png');
});

async function loadBitmap(file) {
  if (typeof createImageBitmap === 'function') {
    try {
      return await createImageBitmap(file);
    } catch {
      // Fall through to the HTML Image fallback.
    }
  }

  const url = URL.createObjectURL(file);
  try {
    return await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('The file could not be opened as an image.'));
      img.src = url;
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

function renderVariant(bitmap, maxSide) {
  const width = bitmap.width;
  const height = bitmap.height;
  const scale = Math.min(1, maxSide / Math.max(width, height));
  const drawnWidth = Math.max(1, Math.round(width * scale));
  const drawnHeight = Math.max(1, Math.round(height * scale));
  const margin = Math.round(Math.max(drawnWidth, drawnHeight) * 0.12);
  const canvas = document.createElement('canvas');
  canvas.width = drawnWidth + margin * 2;
  canvas.height = drawnHeight + margin * 2;
  const context = canvas.getContext('2d');
  context.fillStyle = '#ffffff';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.imageSmoothingEnabled = true;
  context.imageSmoothingQuality = 'high';
  context.drawImage(bitmap, margin, margin, drawnWidth, drawnHeight);
  return canvas;
}

async function decodeImageFile(file) {
  const bitmap = await loadBitmap(file);

  try {
    const canvases = [1600, 1000, 700, 450].map(size => renderVariant(bitmap, size));

    if ('BarcodeDetector' in window) {
      try {
        const detector = new window.BarcodeDetector({ formats: ['qr_code'] });
        for (const source of [bitmap, ...canvases]) {
          const found = await detector.detect(source);
          if (found.length && found[0].rawValue) return found[0].rawValue;
        }
      } catch {
        // Fall through to html5-qrcode.
      }
    }

    const reader = new Html5Qrcode(FILE_REGION_ID, {
      verbose: false,
      formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
      useBarCodeDetectorIfSupported: true,
    });

    try {
      const attempts = [file];
      for (const canvas of canvases) {
        try {
          attempts.push(await canvasToFile(canvas));
        } catch {
          // Continue with the remaining canvas variants.
        }
      }

      for (const attempt of attempts) {
        try {
          const text = await reader.scanFile(attempt, false);
          if (text) return text;
        } catch {
          // Try the next original or prepared variant.
        }
      }
    } finally {
      try { reader.clear(); } catch { /* no-op */ }
    }

    throw new Error('No QR code could be read from that image.');
  } finally {
    if (typeof bitmap.close === 'function') bitmap.close();
  }
}

export default function Scanner({ onDecoded, busy }) {
  const scannerRef = useRef(null);
  const fileRef = useRef(null);
  const [mode, setMode] = useState('camera');
  const [active, setActive] = useState(false);
  const [cameras, setCameras] = useState([]);
  const [cameraId, setCameraId] = useState('');
  const [message, setMessage] = useState('Start your camera or upload a QR image to begin.');
  const [dragging, setDragging] = useState(false);

  async function stopCamera() {
    if (scannerRef.current?.isScanning) {
      try { await scannerRef.current.stop(); } catch { /* scanner may already have stopped */ }
    }
    if (scannerRef.current) { try { await scannerRef.current.clear(); } catch { /* safe cleanup */ } }
    scannerRef.current = null;
    setActive(false);
  }

  async function startCamera(id = cameraId) {
    setMessage('Requesting camera access…');
    try {
      await stopCamera();
      const devices = await Html5Qrcode.getCameras();
      setCameras(devices);
      if (!devices.length) throw new Error('No camera was found. Try image upload instead.');
      const selected = id || devices[0].id;
      setCameraId(selected);
      const scanner = new Html5Qrcode('qr-camera-region', {
        verbose: false,
        formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
      });
      scannerRef.current = scanner;
      await scanner.start(selected, { fps: 10, qrbox: (w, h) => ({ width: Math.min(w, 260), height: Math.min(h, 260) }), aspectRatio: 1.0 }, (decoded) => { stopCamera(); onDecoded(decoded); }, () => {});
      setActive(true);
      setMessage('Camera is live. Hold a QR code inside the frame.');
    } catch (error) {
      setActive(false);
      setMessage(error?.message || 'Could not start the camera. Check browser permissions or upload an image.');
    }
  }

  async function processFile(file) {
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      setMessage('Please choose an image file.');
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setMessage('Image is too large. Maximum size is 10 MB.');
      return;
    }

    await stopCamera();

    try {
      setMessage('Reading QR code from image…');
      const decoded = await decodeImageFile(file);
      setMessage('QR code decoded. Sending it for security analysis…');
      onDecoded(decoded);
    } catch {
      setMessage('No QR code could be read from that image. Try a sharper image where the whole QR code is visible with a white border.');
    }
  }

  function changeMode(next) {
    if (next === mode) return;
    if (next === 'camera') { setMode('camera'); setMessage('Start your camera to scan a QR code.'); }
    else { stopCamera(); setMode('upload'); setMessage('Choose or drop an image containing a QR code.'); }
  }

  useEffect(() => () => { if (scannerRef.current?.isScanning) scannerRef.current.stop().catch(() => {}); }, []);

  return <section className="card scanner" id="scanner" aria-label="QR scanner">
    <SegmentedControl label="Scan method" options={MODES} value={mode} onChange={changeMode}/>

    <div
      className={`viewfinder ${dragging ? 'dragging' : ''} ${active ? 'live' : ''}`}
      onDragOver={e => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={e => { e.preventDefault(); setDragging(false); processFile(e.dataTransfer.files?.[0]); }}
    >
      <div id="qr-camera-region" className="camera-region"/>
      <div
        id={FILE_REGION_ID}
        aria-hidden="true"
        style={{
          position: 'absolute',
          width: 1,
          height: 1,
          overflow: 'hidden',
          opacity: 0,
          pointerEvents: 'none',
        }}
      />
      {active && <span className="viewfinder-badge"><i aria-hidden="true"/>Live</span>}
      {!active && <div className="viewfinder-placeholder">
        <div className="viewfinder-frame" aria-hidden="true">
          <span className="corner tl"/><span className="corner tr"/><span className="corner bl"/><span className="corner br"/>
          {mode === 'camera' ? <ScanLine size={40} strokeWidth={1.5}/> : <ImagePlus size={40} strokeWidth={1.5}/>}
        </div>
        <strong>{mode === 'camera' ? 'Your scanner is ready' : 'Drop your QR image here'}</strong>
        <span>{mode === 'camera' ? 'Start the camera to activate live scanning' : 'PNG, JPG, WEBP · Up to 10 MB'}</span>
      </div>}
      {mode === 'upload' && <div className="drop-overlay" aria-hidden="true"><UploadCloud size={22}/><span>Drop image to scan</span></div>}
    </div>

    <div className="scanner-actions">
      {mode === 'camera' ? <>
        <button className="button-primary scanner-primary" disabled={busy} onClick={() => active ? stopCamera() : startCamera()}>{active ? <><CameraOff size={18}/> Stop camera</> : <><Camera size={18}/> Start camera</>}</button>
        {cameras.length > 1 && <select className="select" aria-label="Choose camera" value={cameraId} onChange={e => startCamera(e.target.value)}>{cameras.map(c => <option key={c.id} value={c.id}>{c.label || `Camera ${cameras.indexOf(c)+1}`}</option>)}</select>}
        <button className="icon-button" title="Retry camera" aria-label="Retry camera" onClick={() => startCamera()}><RefreshCw size={18}/></button>
      </> : <>
        <button className="button-primary scanner-primary" disabled={busy} onClick={() => fileRef.current?.click()}><ImagePlus size={18}/> Choose image</button>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={e => { processFile(e.target.files?.[0]); e.target.value = ''; }}/>
      </>}
    </div>

    <p className="scanner-message" role="status">{message}</p>
  </section>;
}
