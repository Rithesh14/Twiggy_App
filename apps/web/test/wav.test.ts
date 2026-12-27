import { expect, test } from "vitest";
import { encodeWav16k, TARGET_SAMPLE_RATE } from "../src/genie/wav.ts";

function sine(sampleRate: number, seconds: number, amplitude = 0.25, hz = 440) {
  const n = Math.floor(sampleRate * seconds);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) out[i] = amplitude * Math.sin((2 * Math.PI * hz * i) / sampleRate);
  return out;
}

test("encodeWav16k emits a valid 16 kHz mono 16-bit PCM WAV header", async () => {
  const blob = encodeWav16k([sine(16000, 0.5)], 16000);
  expect(blob).not.toBeNull();
  if (!blob) throw new Error("Expected WAV blob");
  expect(blob.type).toBe("audio/wav");
  const bytes = new Uint8Array(await blob.arrayBuffer());
  const view = new DataView(bytes.buffer);
  const tag = (offset: number) => String.fromCharCode(...bytes.slice(offset, offset + 4));
  expect(tag(0)).toBe("RIFF");
  expect(tag(8)).toBe("WAVE");
  expect(tag(12)).toBe("fmt ");
  expect(tag(36)).toBe("data");
  expect(view.getUint16(20, true)).toBe(1);
  expect(view.getUint16(22, true)).toBe(1);
  expect(view.getUint32(24, true)).toBe(TARGET_SAMPLE_RATE);
  expect(view.getUint32(28, true)).toBe(TARGET_SAMPLE_RATE * 2);
  expect(view.getUint16(34, true)).toBe(16);
  expect(view.getUint32(40, true)).toBe(bytes.length - 44);
  expect(bytes.length).toBe(44 + 8000 * 2);
});

test("encodeWav16k downsamples 48 kHz and 44.1 kHz cleanly", () => {
  const from48 = encodeWav16k([sine(48000, 1)], 48000);
  const from44 = encodeWav16k([sine(44100, 1)], 44100);
  expect(from48?.size).toBe(44 + 16000 * 2);
  expect(from44?.size).toBe(44 + Math.floor(44100 / (44100 / 16000)) * 2);
});

test("encodeWav16k trims long leading and trailing silence with safety padding", () => {
  const lead = new Float32Array(16000 * 3); // 3s silence
  const voice = sine(16000, 0.5, 0.2); // 0.5s speech
  const tail = new Float32Array(16000 * 3); // 3s silence
  const blob = encodeWav16k([lead, voice, tail], 16000);
  expect(blob).not.toBeNull();
  // 0.3s lead pad + 0.5s voice + 0.4s tail pad = 1.2s (19,200 samples -> 38,444 bytes)
  expect(blob?.size).toBe(44 + 19200 * 2);
});

test("encodeWav16k returns null on empty, invalid rate, or pure silence", () => {
  expect(encodeWav16k([], 16000)).toBeNull();
  expect(encodeWav16k([sine(16000, 0.5)], 0)).toBeNull();
  expect(encodeWav16k([new Float32Array(16000)], 16000)).toBeNull();
  expect(encodeWav16k([sine(16000, 0.5, 0.001)], 16000)).toBeNull();
});

test("encodeWav16k caps length below the 750 KB server limit", () => {
  const blob = encodeWav16k([sine(16000, 25)], 16000);
  expect(blob).not.toBeNull();
  expect(blob?.size).toBe(44 + 16000 * 20 * 2);
  expect(blob?.size).toBeLessThan(750_000);
});
