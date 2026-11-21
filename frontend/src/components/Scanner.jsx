import { useEffect, useRef, useState } from 'react';
import { Html5Qrcode } from 'html5-qrcode';
import { Camera, CameraOff, ImagePlus, RefreshCw, ScanLine, UploadCloud } from 'lucide-react';
import SegmentedControl from './SegmentedControl.jsx';

const MODES = [
  { value: 'camera', label: 'Camera', icon: Camera },
  { value: 'upload', label: 'Upload image', icon: ImagePlus },
];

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
