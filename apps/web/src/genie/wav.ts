// Pure 16 kHz mono 16-bit PCM WAV encoder with conservative silence trimming.
// Avoids Opus compression artifacts and WebM container/duration bugs during STT.
export const TARGET_SAMPLE_RATE = 16_000;
const FRAME_SAMPLES = 320; // 20 ms at 16 kHz
const PAD_LEAD_FRAMES = 15; // 300 ms
const PAD_TAIL_FRAMES = 20; // 400 ms
const MIN_PEAK_RMS = 0.004;
const MAX_THRESHOLD_RMS = 0.012;
const MAX_WAV_SAMPLES = TARGET_SAMPLE_RATE * 20; // 640,044 bytes total (under 750 KB cap)

function concat(chunks: Float32Array[]): Float32Array {
  let total = 0;
  for (const chunk of chunks) total += chunk.length;
  const out = new Float32Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out;
}

function downsample(input: Float32Array, fromRate: number, toRate: number): Float32Array {
  if (fromRate === toRate) return input;
  const ratio = fromRate / toRate;
  const length = Math.max(1, Math.floor(input.length / ratio));
  const out = new Float32Array(length);
  for (let i = 0; i < length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.max(start + 1, Math.floor((i + 1) * ratio)));
    let sum = 0;
    for (let j = start; j < end; j++) {
      const sample = input[j] ?? 0;
      sum += Number.isFinite(sample) ? sample : 0;
    }
    out[i] = sum / (end - start);
  }
  return out;
}

function trimSilence(samples: Float32Array): Float32Array | null {
  const frameCount = Math.floor(samples.length / FRAME_SAMPLES);
  if (frameCount === 0) return null;
  const rms = new Float32Array(frameCount);
  let peak = 0;
  for (let f = 0; f < frameCount; f++) {
    const base = f * FRAME_SAMPLES;
    let sumSq = 0;
    for (let i = 0; i < FRAME_SAMPLES; i++) {
      const s = samples[base + i] ?? 0;
      const clean = Number.isFinite(s) ? s : 0;
      sumSq += clean * clean;
    }
    const level = Math.sqrt(sumSq / FRAME_SAMPLES);
    rms[f] = level;
    if (level > peak) peak = level;
  }
  if (peak < MIN_PEAK_RMS) return null;
  const threshold = Math.min(MAX_THRESHOLD_RMS, Math.max(MIN_PEAK_RMS, peak * 0.05));
  let first = -1;
  let last = -1;
  for (let f = 0; f < frameCount; f++) {
    if ((rms[f] ?? 0) >= threshold) {
      if (first === -1) first = f;
      last = f;
    }
  }
  if (first === -1 || last === -1) return null;
  const startSample = Math.max(0, (first - PAD_LEAD_FRAMES) * FRAME_SAMPLES);
  const endSample = Math.min(samples.length, (last + 1 + PAD_TAIL_FRAMES) * FRAME_SAMPLES);
  if (endSample - startSample < FRAME_SAMPLES * 2) return null;
  return samples.subarray(startSample, endSample);
}

export function encodeWav16k(
  chunks: Float32Array[],
  sampleRate: number,
  maxSamples = MAX_WAV_SAMPLES,
): Blob | null {
  if (!Number.isFinite(sampleRate) || sampleRate <= 0 || chunks.length === 0) return null;
  const merged = concat(chunks);
  if (merged.length === 0) return null;
  const mono = downsample(merged, sampleRate, TARGET_SAMPLE_RATE);
  const trimmed = trimSilence(mono);
  if (!trimmed) return null;
  const length = Math.min(trimmed.length, maxSamples);
  const dataBytes = length * 2;
  const buffer = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buffer);
  const writeTag = (offset: number, tag: string) => {
    for (let i = 0; i < tag.length; i++) view.setUint8(offset + i, tag.charCodeAt(i));
  };
  writeTag(0, "RIFF");
  view.setUint32(4, 36 + dataBytes, true);
  writeTag(8, "WAVE");
  writeTag(12, "fmt ");
  view.setUint32(16, 16, true); // PCM fmt chunk size
  view.setUint16(20, 1, true); // linear PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, TARGET_SAMPLE_RATE, true);
  view.setUint32(28, TARGET_SAMPLE_RATE * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeTag(36, "data");
  view.setUint32(40, dataBytes, true);
  for (let i = 0; i < length; i++) {
    const raw = trimmed[i] ?? 0;
    const clamped = Number.isFinite(raw) ? Math.max(-1, Math.min(1, raw)) : 0;
    view.setInt16(
      44 + i * 2,
      clamped < 0 ? Math.round(clamped * 0x8000) : Math.round(clamped * 0x7fff),
      true,
    );
  }
  return new Blob([buffer], { type: "audio/wav" });
}
