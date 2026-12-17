/* Audio recorder: capture mic, draw waveform, encode WAV, auto-save 10-minute parts, start pipeline. */

// ---------- Config ----------
//const CLIP_DURATION_MS = 10 * 60 * 1000; // 10 minutes
const CLIP_DURATION_MS = 20 * 1000; // testing only 20 seconds

const MIN_WAV_SIZE = 100;

// ---------- State ----------
let isRecording = false;
let audioContext = null;
let audioStream = null;
let scriptProcessor = null;
let analyser = null;
let animationId = null;
let clipTimerId = null;

let segmentBuffers = []; // audio for the current part
let partCounter = 0;

// ---------- Elements ----------
const recordBtn = document.getElementById('recordBtn');
const statusMessage = document.getElementById('statusMessage');
const canvas = document.getElementById('waveformCanvas');
const ctx = canvas.getContext('2d');

drawBaseline();


function toggleSidebar() {
    document.getElementById('sidebar')?.classList.toggle('collapsed');
}

// ---------- Helpers ----------
function setStatus(message) {
    statusMessage.innerText = message;
}

function getCutTimeHHMM(date = new Date()) {
    return date.toTimeString().slice(0, 5); // "HH:MM"
}

function partFilename(partNum) {
    return `part_${String(partNum).padStart(2, '0')}.wav`;
}

// ---------- Waveform drawing ----------
function drawBaseline() {
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.3)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, canvas.height / 2);
    ctx.lineTo(canvas.width, canvas.height / 2);
    ctx.stroke();
}

function renderWave() {
    if (!isRecording || !analyser) return;
    animationId = requestAnimationFrame(renderWave);

    const bufferLength = analyser.frequencyBinCount;
    const timeData = new Uint8Array(bufferLength);
    analyser.getByteTimeDomainData(timeData);

    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const gradient = ctx.createLinearGradient(0, 0, canvas.width, 0);
    gradient.addColorStop(0, '#38bdf8');
    gradient.addColorStop(0.5, '#818cf8');
    gradient.addColorStop(1, '#c084fc');

    ctx.lineWidth = 2.5;
    ctx.strokeStyle = gradient;
    ctx.shadowBlur = 8;
    ctx.shadowColor = '#38bdf8';
    ctx.beginPath();

    const sliceWidth = canvas.width / bufferLength;
    let x = 0;
    for (let i = 0; i < bufferLength; i++) {
        const y = ((timeData[i] / 128.0) * canvas.height) / 2;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        x += sliceWidth;
    }

    ctx.lineTo(canvas.width, canvas.height / 2);
    ctx.stroke();
    ctx.shadowBlur = 0;
}

// ---------- Upload & pipeline ----------
async function uploadWav(blob, filename, partNum, cutTime) {
    const fd = new FormData();
    fd.append('audio_file', blob, filename);
    fd.append('part', String(partNum));
    fd.append('cut_time', cutTime);

    const res = await fetch('/save_recording', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.status !== 'success') {
        throw new Error(data.message || `Upload failed (${res.status})`);
    }
    return data.filename || filename;
}

async function startPipeline(filename, cutTime) {
    const res = await fetch('/run_docu_video_pipeline', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename, cut_time: cutTime }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.status !== 'success') {
        throw new Error(data.message || 'Pipeline could not start');
    }
}

/**
 * Uploads one part and starts the pipeline for it.
 * Used for automatic parts and for the final partial part on stop.
 */
async function uploadAndProcess(blob, partNum, cutTime) {
    const filename = partFilename(partNum);
    try {
        setStatus(`Saving ${filename}...`);
        const savedName = await uploadWav(blob, filename, partNum, cutTime);
        setStatus(`Saved ${savedName} (cut ${cutTime}). Starting pipeline...`);
        await startPipeline(savedName, cutTime);
        setStatus(`Saved ${savedName} (cut ${cutTime}) and pipeline started.`);
        return true;
    } catch (err) {
        console.error(`Failed processing ${filename}:`, err);
        setStatus(`Problem with ${filename}: ${err.message}`);
        return false;
    }
}

// ---------- Segmenting ----------
function flushActiveSegment() {
    if (!segmentBuffers.length || !audioContext) return;

    const chunk = segmentBuffers;
    segmentBuffers = [];
    const wav = exportWAV(chunk, audioContext.sampleRate);
    if (wav.size < MIN_WAV_SIZE) return;

    partCounter += 1;
    void uploadAndProcess(wav, partCounter, getCutTimeHHMM());
}

// ---------- Recording ----------
async function toggleRecording() {
    if (isRecording) stopRecording();
    else await startRecording();
}

async function startRecording() {
    try {
        setStatus('Clearing previous lecture...');
        const resetRes = await fetch('/reset_lecture', { method: 'POST' });
        if (!resetRes.ok) {
            throw new Error('Could not clear the previous lecture.');
        }

        setStatus('Accessing microphone...');

        audioStream = await navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: true }
        });

        audioContext = new (window.AudioContext || window.webkitAudioContext)();
        if (audioContext.state === 'suspended') await audioContext.resume();

        const source = audioContext.createMediaStreamSource(audioStream);

        analyser = audioContext.createAnalyser();
        analyser.fftSize = 2048;
        source.connect(analyser);

        scriptProcessor = audioContext.createScriptProcessor(4096, 1, 1);
        segmentBuffers = [];
        partCounter = 0;

        scriptProcessor.onaudioprocess = (e) => {
            if (!isRecording) return;
            segmentBuffers.push(new Float32Array(e.inputBuffer.getChannelData(0)));
        };

        source.connect(scriptProcessor);
        scriptProcessor.connect(audioContext.destination);

        isRecording = true;
        recordBtn.innerText = '■ Stop Recording';
        recordBtn.classList.add('recording');
        setStatus(`Recording... speak now (auto-saving every ${CLIP_DURATION_MS / 60000} min).`);

        clearInterval(clipTimerId);
        clipTimerId = setInterval(flushActiveSegment, CLIP_DURATION_MS);

        renderWave();
    } catch (err) {
        console.error(err);
        setStatus('Error: ' + err.message);
    }
}

function stopRecording() {
    isRecording = false;
    clearInterval(clipTimerId);
    clipTimerId = null;
    cancelAnimationFrame(animationId);

    if (scriptProcessor) scriptProcessor.disconnect();
    if (audioStream) audioStream.getTracks().forEach((t) => t.stop());

    const sampleRate = audioContext ? audioContext.sampleRate : 44100;

    // Upload the final partial part so nothing depends on a manual save.
    if (segmentBuffers.length) {
        const blob = exportWAV(segmentBuffers, sampleRate);
        segmentBuffers = [];
        if (blob.size >= MIN_WAV_SIZE) {
            partCounter += 1;
            void uploadAndProcess(blob, partCounter, getCutTimeHHMM());
        }
    }

    if (audioContext && audioContext.state !== 'closed') audioContext.close();

    recordBtn.innerText = '● Start Recording';
    recordBtn.classList.remove('recording');
    drawBaseline();
    setStatus('Recording stopped.');
}

// ---------- WAV encoding ----------
function exportWAV(buffers, sampleRate) {
    const totalLength = buffers.reduce((sum, b) => sum + b.length, 0);
    const merged = new Float32Array(totalLength);
    let offset = 0;
    for (const b of buffers) {
        merged.set(b, offset);
        offset += b.length;
    }

    const view = new DataView(new ArrayBuffer(44 + totalLength * 2));

    writeString(view, 0, 'RIFF');
    view.setUint32(4, 36 + totalLength * 2, true);
    writeString(view, 8, 'WAVE');
    writeString(view, 12, 'fmt ');
    view.setUint32(16, 16, true);             // fmt chunk size
    view.setUint16(20, 1, true);              // PCM
    view.setUint16(22, 1, true);              // mono
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true); // byte rate
    view.setUint16(32, 2, true);              // block align
    view.setUint16(34, 16, true);             // bits per sample
    writeString(view, 36, 'data');
    view.setUint32(40, totalLength * 2, true);

    let index = 44;
    for (let i = 0; i < totalLength; i++, index += 2) {
        const s = Math.max(-1, Math.min(1, merged[i]));
        view.setInt16(index, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    }

    return new Blob([view], { type: 'audio/wav' });
}

function writeString(view, offset, string) {
    for (let i = 0; i < string.length; i++) {
        view.setUint8(offset + i, string.charCodeAt(i));
    }
}