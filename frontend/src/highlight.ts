import { createHighlighterCore } from 'shiki/core'
import { createJavaScriptRegexEngine } from 'shiki/engine/javascript'
import solidity from '@shikijs/langs/solidity'
import githubDark from '@shikijs/themes/github-dark'
import githubLight from '@shikijs/themes/github-light'

const highlighter = createHighlighterCore({
  langs: [solidity],
  themes: [githubDark, githubLight],
  engine: createJavaScriptRegexEngine(),
})

export async function highlight(source: string, theme: 'dark' | 'light' = 'dark') {
  return (await highlighter).codeToTokens(source, {
    lang: 'solidity',
    theme: theme === 'dark' ? 'github-dark' : 'github-light',
  })
}
