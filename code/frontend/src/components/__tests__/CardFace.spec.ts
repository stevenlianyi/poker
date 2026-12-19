/**
 * 小牌角标模式（05 §4.5.5 / §5.2）：
 * 摊牌、回放、结算等只读小牌用同一 SVG 以 200% 从左上裁切（左上 1/4），
 * 不新增角标图片，自定义皮肤同样生效；默认仍是完整牌面。
 */
import { createSSRApp, h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { describe, expect, it } from 'vitest'

import CardFace from '../CardFace.vue'

function render(props: Record<string, unknown>): Promise<string> {
  return renderToString(
    createSSRApp({
      render: () => h(CardFace, { cardKey: 'SK', width: 40, ...props } as never)
    })
  )
}

describe('CardFace 小牌角标模式', () => {
  it('corner 时只显示左上 1/4（同一 SVG 200% 裁切）', async () => {
    const html = await render({ corner: true })
    expect(html).toContain('w-[200%]')
    expect(html).toContain('left-0 top-0')
    expect(html).not.toContain('object-contain')
  })

  it('默认显示完整牌面', async () => {
    const html = await render({})
    expect(html).toContain('object-contain')
    expect(html).not.toContain('w-[200%]')
  })
})
