// @vitest-environment jsdom
/**
 * U8：亮主竞拍面板（05 §4.5.2/§4.5.3）只展示服务端 `bid` / `trump_declared` 字段。
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { BidView, SeatView, TrumpDeclarationView } from '../../../types'
import BidPanel from '../BidPanel.vue'

function seat(seatIndex: number, name: string): SeatView {
  return {
    seat: seatIndex,
    occupied: true,
    login_id: `u${seatIndex}`,
    display_name: name,
    is_host: seatIndex === 0,
    is_guest: false,
    team_no: seatIndex % 2,
    ready: true,
    connected: true,
    hand_count: 25,
    reveal: { bright: 0, dim: 0 },
    bright_cards: [],
    round_score: 0,
    total_score: 0,
    spectator_count: 0
  }
}

const SEATS = [seat(0, '我'), seat(1, '张三'), seat(2, '李四'), seat(3, '王五')]

const BID: BidView = {
  open: true,
  seats: [0, 1, 2, 3],
  submitted: [0, 2],
  pending: [1, 3],
  bids: [
    { seat: 0, action: 'reveal_trump', mode: 'reveal', cards: ['S7#0'], suit: 'S', count: 1, no_trump: false, label: '亮主 ♠7（黑桃）' },
    { seat: 2, action: 'reveal_trump', mode: 'skip', cards: [], suit: null, count: 0, no_trump: false, label: '不亮主' }
  ],
  deadline: Date.now() / 1000 + 12
}

describe('U8 BidPanel：亮主竞拍信息', () => {
  it('显示已提交 x/4、已/待提交座位、公开提交与共享倒计时，无「轮到你」', () => {
    const wrapper = mount(BidPanel, {
      props: {
        bid: BID,
        submittedSeats: [0, 2],
        pendingSeats: [1, 3],
        deadlineSeconds: 12,
        seats: SEATS
      }
    })
    expect(wrapper.find('.bid-title').text()).toBe('亮主中 · 已提交 2/4')
    expect(wrapper.find('.bid-deadline').text()).toContain('12')
    const seats = wrapper.findAll('.bid-seat')
    expect(seats).toHaveLength(4)
    expect(seats[0].text()).toContain('我 · 已提交')
    expect(seats[1].text()).toContain('张三 · 待提交')
    expect(seats[2].text()).toContain('李四 · 已提交')
    const entries = wrapper.findAll('.bid-entry')
    expect(entries).toHaveLength(2)
    expect(entries[0].text()).toContain('我')
    expect(entries[0].text()).toContain('亮主 ♠7（黑桃）')
    expect(entries[1].text()).toContain('李四')
    expect(entries[1].text()).toContain('不亮主')
    expect(wrapper.text()).not.toContain('轮到你')
    expect(wrapper.text()).not.toContain('轮到')
  })

  it('限时关闭（deadlineSeconds=null）时不渲染倒计时', () => {
    const wrapper = mount(BidPanel, {
      props: {
        bid: { ...BID, deadline: null },
        submittedSeats: [0, 2],
        pendingSeats: [1, 3],
        deadlineSeconds: null,
        seats: SEATS
      }
    })
    expect(wrapper.find('.bid-deadline').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('倒计时')
  })

  it('compact 只压缩排布，不删信息', () => {
    const wrapper = mount(BidPanel, {
      props: {
        bid: BID,
        submittedSeats: [0, 2],
        pendingSeats: [1, 3],
        deadlineSeconds: 12,
        seats: SEATS,
        compact: true
      }
    })
    expect(wrapper.find('.bid-panel').classes()).toContain('bid-panel-compact')
    expect(wrapper.find('.bid-title').text()).toBe('亮主中 · 已提交 2/4')
    expect(wrapper.findAll('.bid-entry')).toHaveLength(2)
  })

  it('event.trump_declared 的最终定主由服务端字段展示（翻底 seat=null）', () => {
    const final: TrumpDeclarationView = {
      seat: null,
      mode: 'flip',
      suit: 'H',
      no_trump: false,
      cards: ['H3#0'],
      level_no: 7,
      label: '翻底翻出红桃，定主 ♥'
    }
    const wrapper = mount(BidPanel, { props: { bid: null, final, seats: SEATS } })
    expect(wrapper.find('.bid-panel').exists()).toBe(false)
    expect(wrapper.find('.bid-final').text()).toContain('最终定主')
    expect(wrapper.find('.bid-final').text()).toContain('翻底翻出红桃，定主 ♥')
  })
})
