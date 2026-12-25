/** Browser Web Speech API helpers for Voice Ordering (STT + TTS). */

export function isSpeechRecognitionSupported(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
}

export function startVoiceListening(
  lang: "en-IN" | "hi-IN",
  onResult: (transcript: string) => void,
  onError: (msg: string) => void,
  onEnd: () => void
): () => void {
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  if (!SR) {
    onError("Voice input is not supported in this browser. Try Chrome or Edge.");
    onEnd();
    return () => {};
  }

  const recognition = new SR();
  recognition.lang = lang;
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onresult = (event: any) => {
    const text = event?.results?.[0]?.[0]?.transcript || "";
    if (text) onResult(text);
  };
  recognition.onerror = (event: any) => {
    onError(event?.error ? `Voice error: ${event.error}` : "Voice recognition failed.");
  };
  recognition.onend = () => onEnd();

  recognition.start();
  return () => {
    try {
      recognition.stop();
    } catch {
      // ignore
    }
  };
}

export function speakText(text: string, lang: "en-IN" | "hi-IN" = "en-IN") {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    const cleaned = text.replace(/[*_`#]/g, "").slice(0, 420);
    const utter = new SpeechSynthesisUtterance(cleaned);
    utter.lang = lang;
    utter.rate = 1.03;
    window.speechSynthesis.speak(utter);
  } catch {
    // ignore
  }
}
