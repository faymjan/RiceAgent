import { postForm } from './client'
import type { SpeechTranscribeOptions, SpeechTranscribeResponse } from '@/types/api'

export async function transcribeSpeech(
  audioBlob: Blob,
  options: SpeechTranscribeOptions = {},
): Promise<SpeechTranscribeResponse> {
  const form = new FormData()
  form.append('audio', audioBlob, 'voice.webm')
  form.append('speech_mode', options.speechMode ?? 'auto')
  form.append('dialect', options.dialect ?? 'default')
  form.append('language', options.language ?? 'zh-CN')

  return postForm<SpeechTranscribeResponse>('/api/speech/transcribe', form, options.signal)
}
