
import { useEffect, useRef, useState } from "react";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const INPUT_SAMPLE_RATE = 16000;
const OUTPUT_SAMPLE_RATE = 24000;

function decodePCM16(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);

  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }

  if (bytes.length % 2 !== 0) {
    throw new Error("Invalid PCM audio data.");
  }

  const view = new DataView(bytes.buffer);
  const samples = new Int16Array(bytes.length / 2);

  for (let i = 0; i < samples.length; i++) {
    samples[i] = view.getInt16(i * 2, true);
  }

  return samples;
}

// Resample browser microphone audio to 16 kHz.
function resampleAudio(input, inputRate, outputRate) {
  if (inputRate === outputRate) return input;

  const ratio = inputRate / outputRate;
  const outputLength = Math.floor(input.length / ratio);
  const output = new Float32Array(outputLength);

  for (let i = 0; i < outputLength; i++) {
    const position = i * ratio;
    const index = Math.floor(position);
    const fraction = position - index;

    const first = input[index] || 0;
    const second = input[Math.min(index + 1, input.length - 1)] || 0;

    output[i] = first + (second - first) * fraction;
  }

  return output;
}

// Convert Float32 audio to little-endian PCM16 base64.
function encodePCM16(samples) {
  const buffer = new ArrayBuffer(samples.length * 2);
  const view = new DataView(buffer);

  for (let i = 0; i < samples.length; i++) {
    const sample = Math.max(-1, Math.min(1, samples[i]));
    const value =
      sample < 0
        ? Math.round(sample * 32768)
        : Math.round(sample * 32767);

    view.setInt16(i * 2, value, true);
  }

  const bytes = new Uint8Array(buffer);
  let binary = "";

  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(
      ...bytes.subarray(i, Math.min(i + 0x8000, bytes.length))
    );
  }

  return btoa(binary);
}

export default function BrowserVoicePage({ queue = [], onRefresh }) {
  const [selectedQueue, setSelectedQueue] = useState("");
  const [status, setStatus] = useState("idle");
  const [transcript, setTranscript] = useState([]);
  const [typedMessage, setTypedMessage] = useState("");
  const [error, setError] = useState("");
  const [attemptId, setAttemptId] = useState(null);
  const [micEnabled, setMicEnabled] = useState(false);

  const socketRef = useRef(null);
  const audioContextRef = useRef(null);
  const playbackTimeRef = useRef(0);
  const statusRef = useRef("idle");

  const micStreamRef = useRef(null);
  const micSourceRef = useRef(null);
  const processorRef = useRef(null);
  const silentGainRef = useRef(null);

  const isActive = status === "connecting" || status === "active";

  const updateStatus = (value) => {
    statusRef.current = value;
    setStatus(value);
  };

  const addMessage = (speaker, text) => {
    if (!text) return;

    setTranscript((current) => [
      ...current,
      { speaker, text },
    ]);
  };

  const stopMicrophone = () => {
    if (processorRef.current) {
      processorRef.current.onaudioprocess = null;
      try {
        processorRef.current.disconnect();
      } catch {}
      processorRef.current = null;
    }

    if (micSourceRef.current) {
      try {
        micSourceRef.current.disconnect();
      } catch {}
      micSourceRef.current = null;
    }

    if (silentGainRef.current) {
      try {
        silentGainRef.current.disconnect();
      } catch {}
      silentGainRef.current = null;
    }

    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((track) => track.stop());
      micStreamRef.current = null;
    }

    setMicEnabled(false);
    console.log("[VOICE] Microphone stopped.");
  };

  const closeAudioContext = async () => {
    stopMicrophone();

    const context = audioContextRef.current;
    audioContextRef.current = null;

    if (context && context.state !== "closed") {
      try {
        await context.close();
      } catch (err) {
        console.warn("[VOICE] Audio context close:", err);
      }
    }
  };

  const startMicrophone = async () => {
    if (micStreamRef.current) return;

    const context = audioContextRef.current;
    const socket = socketRef.current;

    if (!context || context.state === "closed") {
      throw new Error("Audio context is unavailable.");
    }

    if (!socket || socket.readyState !== WebSocket.OPEN) {
      throw new Error("WebSocket is not connected.");
    }

    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error(
        "Microphone access is unavailable. Use localhost or HTTPS."
      );
    }

    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });

    micStreamRef.current = stream;

    const source = context.createMediaStreamSource(stream);
    const processor = context.createScriptProcessor(4096, 1, 1);
    const silentGain = context.createGain();

    silentGain.gain.value = 0;

    processor.onaudioprocess = (event) => {
      const activeSocket = socketRef.current;

      if (
        !activeSocket ||
        activeSocket.readyState !== WebSocket.OPEN ||
        statusRef.current !== "active"
      ) {
        return;
      }

      // Avoid accumulating audio if network is slow.
      if (activeSocket.bufferedAmount > 500000) {
        console.warn("[VOICE] Audio buffer full; skipping chunk.");
        return;
      }

      try {
        const input = event.inputBuffer.getChannelData(0);

        const resampled = resampleAudio(
          input,
          context.sampleRate,
          INPUT_SAMPLE_RATE
        );

        if (!resampled.length) return;

        const encoded = encodePCM16(resampled);

        activeSocket.send(
          JSON.stringify({
            type: "audio",
            data: encoded,
          })
        );
      } catch (err) {
        console.error("[VOICE] Microphone processing error:", err);
      }
    };

    source.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(context.destination);

    micSourceRef.current = source;
    processorRef.current = processor;
    silentGainRef.current = silentGain;

    setMicEnabled(true);
    console.log(
      "[VOICE] Microphone started. Input rate:",
      context.sampleRate
    );
  };

  const playAudio = async (encodedAudio) => {
    try {
      const context = audioContextRef.current;

      if (!context || context.state === "closed") return;

      if (context.state === "suspended") {
        await context.resume();
      }

      const pcm = decodePCM16(encodedAudio);

      if (!pcm.length) return;

      const buffer = context.createBuffer(
        1,
        pcm.length,
        OUTPUT_SAMPLE_RATE
      );

      const channel = buffer.getChannelData(0);

      for (let i = 0; i < pcm.length; i++) {
        channel[i] = pcm[i] / 32768;
      }

      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);

      const startAt = Math.max(
        playbackTimeRef.current,
        context.currentTime
      );

      source.start(startAt);
      playbackTimeRef.current = startAt + buffer.duration;
    } catch (err) {
      console.error("[VOICE] Audio playback error:", err);
      setError("Audio playback error: " + err.message);
    }
  };

  const startSession = async () => {
    if (!selectedQueue) {
      setError("Please select a call queue item.");
      return;
    }

    const existingSocket = socketRef.current;

    if (
      existingSocket &&
      (existingSocket.readyState === WebSocket.OPEN ||
        existingSocket.readyState === WebSocket.CONNECTING)
    ) {
      setError("A session is already running.");
      return;
    }

    setError("");
    setTranscript([]);
    setAttemptId(null);
    playbackTimeRef.current = 0;
    updateStatus("connecting");

    try {
      const AudioContextClass =
        window.AudioContext || window.webkitAudioContext;

      if (!AudioContextClass) {
        throw new Error("Web Audio API is not supported in this browser.");
      }

      const context = new AudioContextClass();
      audioContextRef.current = context;

      await context.resume();

      const wsUrl =
        API_BASE.replace(/^http/, "ws").replace(/\/$/, "") +
        "/api/v1/telephony/browser-voice";

      console.log("[VOICE] Connecting:", wsUrl);

      const socket = new WebSocket(wsUrl);
      socketRef.current = socket;

      socket.onopen = () => {
        if (socket.readyState !== WebSocket.OPEN) return;

        socket.send(
          JSON.stringify({
            type: "start",
            queue_id: Number(selectedQueue),
          })
        );

        console.log("[VOICE] Start message sent.");
      };

      socket.onmessage = async (event) => {
        try {
          const message = JSON.parse(event.data);

          switch (message.type) {
            case "started":
              setAttemptId(message.attempt_id);
              updateStatus("active");

              addMessage(
                "System",
                "Connected to AI assistant. Microphone is starting..."
              );

              try {
                await startMicrophone();

                addMessage(
                  "System",
                  "Microphone connected. You can speak now."
                );
              } catch (micError) {
                console.error("[VOICE] Microphone error:", micError);
                setError("Microphone error: " + micError.message);
                addMessage(
                  "System",
                  "Microphone unavailable. You can still use typed messages."
                );
              }
              break;

            case "transcript":
              addMessage(
                message.speaker || "AI Agent",
                message.text
              );
              break;

            case "audio":
              await playAudio(message.data);
              break;

            case "error":
              console.error("[VOICE] Server error:", message);
              setError(message.message || "Server error.");
              updateStatus("error");
              break;

            default:
              console.log("[VOICE] Unknown message:", message);
          }
        } catch (err) {
          console.error("[VOICE] Message processing failed:", err);
          setError("Unable to process server response: " + err.message);
        }
      };

      socket.onerror = () => {
        setError("WebSocket error. Please check the backend terminal.");
        updateStatus("error");
      };

      socket.onclose = () => {
        if (statusRef.current !== "error") {
          updateStatus("completed");
        }

        stopMicrophone();
        socketRef.current = null;
        closeAudioContext();

        if (onRefresh) onRefresh();
      };
    } catch (err) {
      console.error("[VOICE] Session start failed:", err);

      setError(err.message || "Unable to start voice demo.");
      updateStatus("error");
      await closeAudioContext();
    }
  };

  const sendText = (event) => {
    event.preventDefault();

    const text = typedMessage.trim();
    const socket = socketRef.current;

    if (!text) {
      setError("Please enter a message.");
      return;
    }

    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setError("WebSocket is not connected. Restart the demo.");
      return;
    }

    try {
      socket.send(
        JSON.stringify({
          type: "text",
          text,
        })
      );

      // Backend sends the transcript, so do not add it locally.
      setTypedMessage("");
      setError("");
    } catch (err) {
      setError("Message sending failed: " + err.message);
    }
  };

  const endSession = () => {
    stopMicrophone();

    const socket = socketRef.current;

    if (socket && socket.readyState === WebSocket.OPEN) {
      updateStatus("finishing");
      socket.send(JSON.stringify({ type: "end" }));
    } else {
      updateStatus("idle");
      closeAudioContext();
    }
  };

  useEffect(() => {
    return () => {
      stopMicrophone();

      const socket = socketRef.current;

      if (socket) {
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "end" }));
        }

        socket.close();
        socketRef.current = null;
      }

      const context = audioContextRef.current;

      if (context && context.state !== "closed") {
        context.close().catch(() => {});
      }
    };
  }, []);

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-indigo-100 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 className="text-lg font-bold text-slate-900">
              Browser AI Voice Demo
            </h3>

            <p className="mt-1 text-sm text-slate-500">
              Chat with the Cloud Inn Tech AI assistant.
            </p>
          </div>

          <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-700">
            Browser simulation · Not a phone call
          </span>
        </div>

        <div className="mt-6 max-w-xl space-y-4">
          <label className="block text-sm font-semibold text-slate-700">
            Select a call queue item
          </label>

          <select
            value={selectedQueue}
            onChange={(event) => setSelectedQueue(event.target.value)}
            disabled={isActive || status === "finishing"}
            className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
          >
            <option value="">Choose queue item</option>

            {queue.map((item) => (
              <option key={item.id} value={item.id}>
                #{item.id} · {item.phone || "No phone"} ·{" "}
                {item.status || "unknown"}
              </option>
            ))}
          </select>

          <div className="flex flex-wrap gap-3">
            <button
              onClick={startSession}
              disabled={
                isActive ||
                status === "finishing" ||
                !selectedQueue
              }
              className="rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-400"
            >
              {status === "connecting"
                ? "Connecting..."
                : "Start AI Voice Demo"}
            </button>

            <button
              onClick={endSession}
              disabled={!isActive}
              className="rounded-xl bg-red-600 px-5 py-3 text-sm font-semibold text-white hover:bg-red-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              End Demo
            </button>
          </div>

          <div className="rounded-xl bg-slate-50 p-4 text-sm">
            <span className="font-semibold text-slate-700">
              Status:{" "}
            </span>

            <span className="capitalize text-slate-600">
              {status}
            </span>

            {attemptId && (
              <span className="ml-3 text-slate-500">
                Attempt #{attemptId}
              </span>
            )}
          </div>

          <div className="text-sm">
            <span className="font-semibold text-slate-700">
              Microphone:{" "}
            </span>
            <span className={micEnabled ? "text-green-600" : "text-slate-500"}>
              {micEnabled ? "Connected" : "Not connected"}
            </span>
          </div>

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <p className="text-xs text-slate-500">
            Allow microphone access when your browser asks. Use localhost
            or HTTPS for microphone access.
          </p>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h3 className="text-lg font-bold">Conversation</h3>

        <p className="mt-1 text-sm text-slate-500">
          Messages and AI responses appear here.
        </p>

        <div className="mt-4 max-h-80 min-h-32 space-y-3 overflow-y-auto rounded-xl bg-slate-50 p-4">
          {transcript.length === 0 ? (
            <p className="text-sm text-slate-400">
              Conversation will appear here.
            </p>
          ) : (
            transcript.map((entry, index) => (
              <div key={index}>
                <p className="text-xs font-semibold text-indigo-600">
                  {entry.speaker}
                </p>

                <p className="mt-1 text-sm text-slate-700">
                  {entry.text}
                </p>
              </div>
            ))
          )}
        </div>

        <form onSubmit={sendText} className="mt-4 flex gap-2">
          <input
            value={typedMessage}
            onChange={(event) => setTypedMessage(event.target.value)}
            disabled={!isActive}
            placeholder="Type a message to the AI..."
            className="min-w-0 flex-1 rounded-xl border border-slate-300 px-4 py-3 text-sm disabled:bg-slate-100"
          />

          <button
            type="submit"
            disabled={!isActive || !typedMessage.trim()}
            className="rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white disabled:bg-slate-300"
          >
            Send
          </button>
        </form>
      </section>
    </div>
  );
}
