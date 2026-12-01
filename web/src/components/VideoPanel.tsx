import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import type { DetectionRecord, VideoStatus } from '../types/api';

interface VideoPanelProps {
  detections: DetectionRecord[];
  selectedDetection: DetectionRecord | null;
  videoStatus: VideoStatus | null;
  onSelectDetection: (det: DetectionRecord) => void;
  onUploadVideo: (file: File) => Promise<void>;
  stepDelta: number;
  compact?: boolean;
}

export function VideoPanel({
  detections,
  selectedDetection,
  videoStatus,
  onSelectDetection,
  onUploadVideo,
  stepDelta,
  compact = false,
}: VideoPanelProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [classFilter, setClassFilter] = useState<'all' | 'person' | 'vehicle' | 'building'>('all');
  const [showOverlay, setShowOverlay] = useState(true);
  const [rate, setRate] = useState(1);

  const filtered = detections.filter((d) => classFilter === 'all' || d.class_name === classFilter);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid || !selectedDetection) return;
    try {
      vid.currentTime = selectedDetection.timestamp;
      vid.pause();
    } catch {
      // Ignore seek before metadata ready
    }
  }, [selectedDetection]);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid || stepDelta === 0) return;
    try {
      vid.pause();
      vid.currentTime = Math.max(0, vid.currentTime + stepDelta / 30);
    } catch {
      // Ignore step error
    }
  }, [stepDelta]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!showOverlay || !selectedDetection) return;
    const sx = canvas.width / 1920;
    const sy = canvas.height / 1080;
    const { x1, y1, x2, y2 } = selectedDetection.bbox;
    ctx.strokeStyle = '#E3A008';
    ctx.lineWidth = 2.5;
    ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
    ctx.fillStyle = '#E3A008';
    ctx.font = '12px monospace';
    ctx.fillText(
      `${selectedDetection.class_name} #${selectedDetection.track_id} ${(selectedDetection.confidence * 100).toFixed(0)}%`,
      Math.max(4, x1 * sx),
      Math.max(14, y1 * sy - 4),
    );
  }, [selectedDetection, showOverlay]);

  function togglePlay() {
    const vid = videoRef.current;
    if (!vid) return;
    if (vid.paused) void vid.play();
    else vid.pause();
  }

  function stepFrame(delta: number) {
    const vid = videoRef.current;
    if (!vid) return;
    vid.pause();
    vid.currentTime = Math.max(0, vid.currentTime + delta / 30);
  }

  function changeRate(nextRate: number) {
    setRate(nextRate);
    if (videoRef.current) videoRef.current.playbackRate = nextRate;
  }

  async function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) await onUploadVideo(f);
    e.target.value = '';
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0 }}>
      <div className="sec-hdr">
        <span>UAV VIDEO &amp; OBJECT DETECTION</span>
        <div className="topbar-group">
          <input ref={fileRef} type="file" accept="video/mp4,video/quicktime,video/x-msvideo" style={{ display: 'none' }} onChange={handleFileChange} />
          <button type="button" className="btn-primary" onClick={() => fileRef.current?.click()}>
            UPLOAD UAV MP4
          </button>
        </div>
      </div>

      <div className="video-stage">
        <video ref={videoRef} className="video-el" controls preload="auto" playsInline>
          <source src="/api/video" type="video/mp4" />
          <source src="/media/annotated.mp4" type="video/mp4" />
        </video>
        <canvas ref={canvasRef} className="video-overlay" width={640} height={360} />
      </div>

      <div className="video-controls">
        <div className="topbar-group">
          <button type="button" onClick={togglePlay}>PLAY / PAUSE</button>
          <button type="button" onClick={() => stepFrame(-1)}>-1 FRM</button>
          <button type="button" onClick={() => stepFrame(1)}>+1 FRM</button>
          {[0.5, 1, 2].map((r) => (
            <button key={r} type="button" className={rate === r ? 'btn-primary' : ''} onClick={() => changeRate(r)}>
              {r}x
            </button>
          ))}
          <button type="button" className={showOverlay ? 'btn-primary' : ''} onClick={() => setShowOverlay((s) => !s)}>
            BBOX {showOverlay ? 'ON' : 'OFF'}
          </button>
        </div>
        <div className="topbar-group">
          <span>STATUS: <strong className={videoStatus?.status === 'FAILED' ? 'critical' : 'ok'}>{videoStatus?.status ?? 'READY'}</strong></span>
          <span>FPS: {videoStatus?.processing_fps?.toFixed(1) ?? '30.0'}</span>
          <span className="amber">{filtered.length}/{detections.length} DETS</span>
        </div>
      </div>

      {videoStatus?.error ? (
        <div className="mono critical" style={{ padding: '6px 10px', borderBottom: '1px solid #232B36' }}>
          {videoStatus.error}
        </div>
      ) : null}

      <div className="video-controls" style={{ background: '#0B0E12' }}>
        <div className="topbar-group">
          <span className="dim">FILTER:</span>
          {(['all', 'person', 'vehicle', 'building'] as const).map((c) => (
            <button key={c} type="button" className={`toggle-btn ${classFilter === c ? 'active' : ''}`} aria-pressed={classFilter === c} onClick={() => setClassFilter(c)}>
              {c.toUpperCase()}
            </button>
          ))}
        </div>
        <span className="dim">Click any row to seek video &amp; locate on map</span>
      </div>

      <div className="scroll" style={{ maxHeight: compact ? 180 : undefined }}>
        <table className="ops-tbl" data-testid="detection-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>CLASS</th>
              <th className="num">FRM</th>
              <th className="num">TIME</th>
              <th className="num">CONF</th>
              <th>COORDINATES</th>
              <th>VERIFIED</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((d) => (
              <tr
                key={d.id}
                className={selectedDetection?.id === d.id ? 'selected' : ''}
                tabIndex={0} onClick={() => onSelectDetection(d)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelectDetection(d); } }}
              >
                <td>{d.id}</td>
                <td className={d.class_name === 'person' ? 'ok' : d.class_name === 'vehicle' ? 'warn' : 'critical'}>
                  {d.class_name}
                </td>
                <td className="num">{d.frame}</td>
                <td className="num">{d.timestamp.toFixed(1)}s</td>
                <td className="num">{(d.confidence * 100).toFixed(0)}%</td>
                <td className={d.lat === null || d.lon === null ? 'warn' : ''}>
                  {d.lat !== null && d.lon !== null ? `${d.lat.toFixed(4)}, ${d.lon.toFixed(4)}` : 'LOCATION UNAVAILABLE'}
                </td>
                <td className="ok">{d.verification_status ?? 'VERIFIED'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
