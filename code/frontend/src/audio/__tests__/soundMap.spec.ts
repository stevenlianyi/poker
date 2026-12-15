/**
 * plan/08 §9.2：`mapEventToSounds()` 的纯函数映射单测。
 *
 * 全量覆盖三族专属事件、炸弹张数阈值、逢人配、points 正负、mode、passed、
 * 静默事件与 `round_no` 去重。映射只读服务端字段，不引入浏览器 API。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { audioManager } from '../audioManager'
import type { SoundKey } from '../soundKeys'
import { handleSoundEvent, handleSoundMessage, mapEventToSounds, resetGameSounds } from '../useGameSounds'
import { VOICE_BY_KEY, voiceForPlay } from '../voiceMap'

function keys(type: string, data: unknown = {}, selfSeat: number | null = null): SoundKey[] {
  return mapEventToSounds(type, data, selfSeat).map((cue) => cue.key)
}

beforeEach(() => {
  vi.restoreAllMocks()
  resetGameSounds()
})

describe('通用事件映射（08 §3）', () => {
  it('dealt / passed / auto / turn 自身限定', () => {
    expect(keys('event.dealt')).toEqual(['deal'])
    expect(keys('event.passed')).toEqual(['pass'])
    expect(keys('event.auto_action')).toEqual(['auto'])
    expect(keys('event.turn_changed', { seat: 1, phase: 'play' }, 1)).toEqual(['turn'])
    expect(keys('event.turn_changed', { seat: 1, phase: 'play' }, 2)).toEqual([])
    expect(keys('event.turn_changed', { seat: 1, phase: 'bid' }, 1)).toEqual([])
    // 观战者 self_seat=null 永不触发自身限定键
    expect(keys('event.turn_changed', { seat: 1, phase: 'play' }, null)).toEqual([])
  })

  it('出牌按服务端 pattern.kind 分档，不做本地推断', () => {
    const play = (kind: string, extra: Record<string, unknown> = {}) =>
      keys('event.played', { pattern: { kind, count: 2, is_bomb: false }, ...extra })

    for (const kind of ['single', 'pair', 'follow', 'tractor', 'triple', 'triple_with_one', 'triple_with_pair', 'four_with_two']) {
      expect(play(kind)).toEqual(['play'])
    }
    expect(play('throw')).toEqual(['sweep'])
    for (const kind of ['straight', 'straight_flush', 'consecutive_pairs', 'steel_plate']) {
      expect(play(kind)).toEqual(['combo'])
    }
  })

  it('炸弹阈值：4–5 张 bomb，>=6 张或王炸 big_bomb', () => {
    const bomb = (count: number) => keys('event.played', { pattern: { kind: 'bomb', count, is_bomb: true } })
    expect(bomb(4)).toEqual(['bomb'])
    expect(bomb(5)).toEqual(['bomb'])
    expect(bomb(6)).toEqual(['big_bomb'])
    expect(bomb(8)).toEqual(['big_bomb'])
    expect(keys('event.played', { pattern: { kind: 'joker_bomb', count: 2, is_bomb: true } })).toEqual(['big_bomb'])
    // is_bomb 兜底：kind 缺失时也按张数分档
    expect(keys('event.played', { pattern: { is_bomb: true, count: 4 } })).toEqual(['bomb'])
  })

  it('declared_wild 非空追加 wild，空数组不追加', () => {
    const wild = (value: unknown) => keys('event.played', { pattern: { kind: 'single' }, declared_wild: value })
    expect(wild(['H10'])).toEqual(['play', 'wild'])
    expect(wild([])).toEqual(['play'])
    expect(wild(null)).toEqual(['play'])
  })

  it('一轮收口：winner_seat 决定 trick，points 正负决定 gain/loss', () => {
    expect(keys('event.trick_settled', { winner_seat: 0, points: 20 })).toEqual(['trick', 'score_gain'])
    expect(keys('event.trick_settled', { winner_seat: 0, points: -30 })).toEqual(['trick', 'score_loss'])
    // 收猪(points<0) → score_loss；收羊(points>0) → score_gain
    expect(keys('event.trick_settled', { winner_seat: 2, points: 0 })).toEqual(['trick'])
    expect(keys('event.trick_settled', { points: 10 })).toEqual(['score_gain'])
  })

  it('round_settled / game_finished / final 与 passed 边界', () => {
    expect(keys('event.round_settled', { round_no: 1 })).toEqual(['settled'])
    expect(keys('event.game_finished', { final: true })).toEqual(['match_over'])
    expect(keys('event.game_finished', { final: false })).toEqual([])
    expect(keys('event.ace_result', { passed: true })).toEqual(['ace'])
    expect(keys('event.ace_result', { passed: false })).toEqual([])
  })
})

describe('三族专属事件（08 §3）', () => {
  it('升级(双扣)：亮主 / 反主 / 抠底', () => {
    expect(keys('event.bid_opened', { level_no: 10 })).toEqual(['bid'])
    expect(keys('event.trump_declared', { mode: 'reveal' })).toEqual(['trump'])
    expect(keys('event.trump_declared', { mode: 'counter' })).toEqual(['counter'])
    expect(keys('event.trump_declared', { mode: 'other' })).toEqual([])
    expect(keys('event.bottom_revealed', { squeeze_score: 0 })).toEqual(['bottom'])
    // 抠底加分只提高增益，不新增键
    const cue = mapEventToSounds('event.bottom_revealed', { squeeze_score: 40 }, null)[0]
    expect(cue.key).toBe('bottom')
    expect(cue.gain).toBeGreaterThan(1)
  })

  it('拱猪：明亮 / 暗亮 / 逼亮与正负分反馈', () => {
    expect(keys('event.revealed', { mode: 'bright' })).toEqual(['reveal_bright'])
    expect(keys('event.revealed', { mode: 'dim' })).toEqual(['reveal_dim'])
    // 逼亮按 bright 处理
    expect(keys('event.reveal_forced', { card: 'SA' })).toEqual(['reveal_bright'])
    expect(keys('event.reveal_forced', { mode: 'dim' })).toEqual(['reveal_bright'])
    expect(keys('event.trick_settled', { winner_seat: 1, points: 100 })).toContain('score_gain')
    expect(keys('event.trick_settled', { winner_seat: 1, points: -100 })).toContain('score_loss')
  })

  it('掼蛋：贡牌 / 还贡 / 抗贡 / 逢人配 / 过 A', () => {
    expect(keys('event.tributed', { from_seat: 0, to_seat: 1 })).toEqual(['tribute'])
    expect(keys('event.returned', { from_seat: 1, to_seat: 0 })).toEqual(['tribute'])
    expect(keys('event.tribute_resisted', { seats: [0, 2] })).toEqual(['anti_tribute'])
    expect(keys('event.played', { pattern: { kind: 'single' }, declared_wild: ['H10'] })).toContain('wild')
    expect(keys('event.ace_result', { passed: true })).toEqual(['ace'])
  })
})

describe('静默与去重（08 §3.1）', () => {
  it('snapshot / delta / welcome / pong / error 与未列出事件全部静默', () => {
    for (const type of [
      'state.snapshot', 'state.delta', 'room.welcome', 'pong', 'error',
      'event.ready_changed', 'event.seat_changed', 'event.phase_changed',
      'event.spectate_changed', 'event.room_closed', 'event.game_started',
      'event.reveal_opened', 'event.reveal_closed', 'event.bottom_buried',
      'event.dealer_changed', 'event.tribute_opened', 'event.bid_submitted'
    ]) {
      expect(keys(type, { seat: 0, phase: 'play' }, 0)).toEqual([])
    }
  })

  it('系统播报（login_id=null）不发声，玩家聊天发声', () => {
    expect(keys('chat.message', { login_id: null, content: '系统播报' })).toEqual([])
    expect(keys('chat.message', { login_id: 'u1', content: '你好' })).toEqual(['chat'])
  })

  it('round_no 去重：同一局只播一次 settled 人声', () => {
    const voice = vi.spyOn(audioManager, 'playVoice').mockImplementation(() => {})
    handleSoundEvent('event.round_settled', { round_no: 3 }, null)
    handleSoundEvent('event.round_settled', { round_no: 3 }, null)
    expect(voice).toHaveBeenCalledTimes(1)
    expect(voice).toHaveBeenCalledWith('flow_010', expect.objectContaining({ gain: 1, priority: 0 }))

    handleSoundEvent('event.round_settled', { round_no: 4 }, null)
    expect(voice).toHaveBeenCalledTimes(2)
    // 换桌后清空去重状态，避免跨房间误丢音
    resetGameSounds()
    handleSoundEvent('event.round_settled', { round_no: 4 }, null)
    expect(voice).toHaveBeenCalledTimes(3)
  })

  it('非事件消息只有玩家 chat 触发，系统播报不触发（聊天无人声，走合成音）', () => {
    const play = vi.spyOn(audioManager, 'play').mockImplementation(() => {})
    handleSoundMessage('chat.message', { login_id: null })
    expect(play).not.toHaveBeenCalled()
    handleSoundMessage('chat.message', { login_id: 'u1' })
    expect(play).toHaveBeenCalledTimes(1)
    expect(play).toHaveBeenCalledWith('chat', expect.objectContaining({ chatAllowed: true }))
  })
})

describe('voice-xiaoyi 人声替换（报牌 + 事件提示）', () => {
  it('报牌映射按 manifest 顺序与牌型音派生', () => {
    expect(voiceForPlay('single', ['S2#0'])).toBe('common_single_001')
    expect(voiceForPlay('single', ['H2#1'])).toBe('common_single_002')
    expect(voiceForPlay('pair', ['SA#0'])).toBe('common_pair_049')
    expect(voiceForPlay('triple', ['D10#0'])).toBe('common_triple_009')
    expect(voiceForPlay('single', ['JOKER_BIG#0'])).toBe('common_single_053')
    expect(voiceForPlay('single', ['JOKER_SMALL#0'])).toBe('common_single_054')
    expect(voiceForPlay('tractor', ['S8#0'])).toBe('shengji_001')
    expect(voiceForPlay('bomb', ['S7#0'])).toBe('common_type_009')
    expect(voiceForPlay('joker_bomb', ['JOKER_BIG#0'])).toBe('common_type_010')
    expect(voiceForPlay('throw', ['S8#0'])).toBe('shengji_003')
    expect(voiceForPlay('single', [])).toBeNull()
  })

  it('无中性文案的键保留合成音兜底', () => {
    expect(VOICE_BY_KEY.deal).toBe('flow_002')
    expect(VOICE_BY_KEY.ace).toBe('guandan_015')
    for (const key of ['chat', 'trick', 'score_gain', 'score_loss', 'auto', 'reveal_bright', 'reveal_dim'] as SoundKey[]) {
      expect(VOICE_BY_KEY[key]).toBeUndefined()
    }
  })

  it('event.played 只播一条报牌人声，不叠加合成音', () => {
    const voice = vi.spyOn(audioManager, 'playVoice').mockImplementation(() => {})
    const sfx = vi.spyOn(audioManager, 'play').mockImplementation(() => {})
    handleSoundEvent('event.played', {
      pattern: { kind: 'pair', count: 2 },
      cards: ['SA#0', 'SA#1']
    }, 0)
    expect(voice).toHaveBeenCalledTimes(1)
    expect(voice).toHaveBeenCalledWith('common_pair_049', expect.objectContaining({ priority: 3, chatAllowed: true }))
    expect(sfx).not.toHaveBeenCalled()
  })

  it('无报牌素材时按事件键人声或合成音兜底', () => {
    const voice = vi.spyOn(audioManager, 'playVoice').mockImplementation(() => {})
    const sfx = vi.spyOn(audioManager, 'play').mockImplementation(() => {})
    handleSoundEvent('event.dealt', {}, null)
    expect(voice).toHaveBeenCalledWith('flow_002', expect.objectContaining({ priority: 4 }))
    handleSoundEvent('event.trick_settled', { winner_seat: 0, points: 20 }, null)
    expect(sfx).toHaveBeenCalledWith('trick', expect.anything())
    expect(sfx).toHaveBeenCalledWith('score_gain', expect.anything())
  })
})
