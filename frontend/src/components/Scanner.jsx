import { useEffect, useRef, useState } from 'react';
import { Html5Qrcode } from 'html5-qrcode';
import { Camera, CameraOff, ImagePlus, RefreshCw, ScanLine, UploadCloud, X } from 'lucide-react';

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
      const scanner = new Html5Qrcode('qr-camera-region', { verbose: false });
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
    if (!file.type.startsWith('image/')) { setMessage('Please choose an image file.'); return; }
    if (file.size > 10 * 1024 * 1024) { setMessage('Image is too large. Maximum size is 10 MB.'); return; }
    await stopCamera();
    const reader = new Html5Qrcode('qr-camera-region');
    try {
      setMessage('Reading QR code from image…');
      const decoded = await reader.scanFile(file, true);
      setMessage('QR code decoded. Sending it for security analysis…');
      onDecoded(decoded);
    } catch {
      setMessage('No readable QR code was found in that image. Try a clearer image.');
    } finally { try { reader.clear(); } catch { /* no-op */ } }
  }

  useEffect(() => () => { if (scannerRef.current?.isScanning) scannerRef.current.stop().catch(() => {}); }, []);
  return <section className="card scanner-card" id="scanner">
    <div className="card-heading"><div><div className="eyebrow">SCAN A CODE</div><h2>Inspect before you connect.</h2><p>Point your camera at a QR code or upload an image.</p></div><span className={`live-pill ${active ? 'live' : ''}`}><i />{active ? 'LIVE SCAN' : 'STANDBY'}</span></div>
    <div className="scanner-tabs" role="tablist" aria-label="Scan method">
      <button className={mode === 'camera' ? 'selected' : ''} onClick={() => { setMode('camera'); setMessage('Start your camera to scan a QR code.'); }}><Camera size={15}/> Camera</button>
      <button className={mode === 'upload' ? 'selected' : ''} onClick={() => { stopCamera(); setMode('upload'); setMessage('Choose or drop an image containing a QR code.'); }}><ImagePlus size={15}/> Upload image</button>
    </div>
    <div className={`scan-stage ${dragging ? 'dragging' : ''}`} onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={e => { e.preventDefault(); setDragging(false); processFile(e.dataTransfer.files?.[0]); }}>
      <div id="qr-camera-region" className="camera-region" />
      {!active && <div className="scan-placeholder"><div className="scan-graphic"><span className="corner tl"/><span className="corner tr"/><span className="corner bl"/><span className="corner br"/><ScanLine size={42}/></div><strong>{mode === 'camera' ? 'Your scanner is ready' : 'Drop your QR image here'}</strong><span>{mode === 'camera' ? 'Start the camera to activate live scanning' : 'PNG, JPG, WEBP · Up to 10 MB'}</span></div>}
      {mode === 'upload' && <div className="drop-overlay"><UploadCloud size={18}/><span>Drop image to scan</span></div>}
    </div>
    <div className="scanner-actions">
      {mode === 'camera' ? <>
        <button className="button-primary" disabled={busy} onClick={() => active ? stopCamera() : startCamera()}>{active ? <><CameraOff size={16}/> Stop camera</> : <><Camera size={16}/> Start camera</>}</button>
        {cameras.length > 1 && <select aria-label="Choose camera" value={cameraId} onChange={e => startCamera(e.target.value)}>{cameras.map(c => <option key={c.id} value={c.id}>{c.label || `Camera ${cameras.indexOf(c)+1}`}</option>)}</select>}
        <button className="icon-button" title="Retry camera" aria-label="Retry camera" onClick={() => startCamera()}><RefreshCw size={16}/></button>
      </> : <>
        <button className="button-primary" disabled={busy} onClick={() => fileRef.current?.click()}><ImagePlus size={16}/> Choose image</button>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={e => processFile(e.target.files?.[0])}/>
      </>}
    </div>
    <div className="scanner-message" role="status"><span className="message-dot"/>{message}</div>
  </section>;
}
