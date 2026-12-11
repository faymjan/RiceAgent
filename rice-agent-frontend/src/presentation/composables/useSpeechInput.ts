import { computed, onBeforeUnmount, ref } from 'vue'
import { transcribeSpeech } from '@/api/speech'

export function useSpeechInput(onTranscript: (text: string) => void) {
  const recording = ref(false)
  const transcribing = ref(false)
  const error = ref('')
  const supported = computed(() => typeof navigator !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia) && typeof MediaRecorder !== 'undefined')
  let stream: MediaStream | null = null
  let recorder: MediaRecorder | null = null
  let chunks: Blob[] = []
  let controller: AbortController | null = null

  function cleanupStream() {
    stream?.getTracks().forEach(track => track.stop())
    stream = null
  }

  async function transcribe(parts: Blob[]) {
    if (!parts.length) return
    controller?.abort()
    controller = new AbortController()
    transcribing.value = true
    try {
      const response = await transcribeSpeech(new Blob(parts, { type: parts[0]?.type || 'audio/webm' }), { speechMode: 'auto', dialect: 'default', language: 'zh-CN', signal: controller.signal })
      if (response.text.trim()) onTranscript(response.text.trim())
    } catch (cause) {
      if (!(cause instanceof Error && cause.name === 'AbortError')) error.value = '语音识别没有完成，请改用键盘输入或稍后重试。'
    } finally {
      transcribing.value = false
      controller = null
    }
  }

  async function start() {
    error.value = ''
    if (!supported.value || recording.value || transcribing.value) {
      if (!supported.value) error.value = '当前浏览器不支持录音，请使用键盘输入。'
      return false
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      chunks = []
      recorder = new MediaRecorder(stream)
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      recorder.onstop = () => { const snapshot = [...chunks]; chunks = []; cleanupStream(); void transcribe(snapshot) }
      recorder.start()
      recording.value = true
      return true
    } catch {
      cleanupStream()
      error.value = '无法使用麦克风，请检查浏览器权限。'
      return false
    }
  }

  function stop() {
    if (!recorder || recorder.state === 'inactive') return
    recording.value = false
    recorder.stop()
  }

  function toggle() {
    if (recording.value) stop()
    else void start()
  }

  function reset() {
    controller?.abort()
    controller = null
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = null
      recorder.stop()
    }
    recorder = null
    chunks = []
    recording.value = false
    transcribing.value = false
    cleanupStream()
  }

  onBeforeUnmount(reset)
  return { supported, recording, transcribing, error, toggle, reset }
}
