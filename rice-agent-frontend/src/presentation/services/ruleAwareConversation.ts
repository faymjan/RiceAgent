import {
  callRuleAwareAnswer,
  streamRuleAwareAnswer,
  RuleAwareStreamError,
  type RuleAwareParams,
  type RuleAwareResult,
  type RuleAwareStreamHandlers,
} from '@/api/ruleAware'

export interface RuleAwareConversationTransport {
  stream: typeof streamRuleAwareAnswer
  request: typeof callRuleAwareAnswer
}

const defaultTransport: RuleAwareConversationTransport = { stream: streamRuleAwareAnswer, request: callRuleAwareAnswer }

export async function runRuleAwareConversation(
  params: RuleAwareParams,
  handlers: RuleAwareStreamHandlers & { onStreamFallback?: () => void },
  transport: RuleAwareConversationTransport = defaultTransport,
): Promise<RuleAwareResult> {
  try {
    return await transport.stream(params, handlers)
  } catch (cause) {
    if (cause instanceof Error && cause.name === 'AbortError') throw cause
    if (!(cause instanceof RuleAwareStreamError) || !cause.fallbackAllowed) throw cause
    handlers.onStreamFallback?.()
    const result = await transport.request(params)
    handlers.onFinal?.(result)
    handlers.onDone?.()
    return result
  }
}
