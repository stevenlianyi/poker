/**
 * `public/audio/voice-xiaoyi/` 的人声映射（08 §1 已确认决策的后续追加）。
 *
 * - 事件键 → clip：语义明确且文案不会说错的键才配人声；没有中性文案的键
 *   （trick / score_* / chat / auto / reveal_*）保留合成音兜底。
 * - 出牌 → clip：只读服务端下发的 `pattern.kind` 与 `cards`，按 manifest 顺序
 *   拼接 `common_single/pair/triple` 与牌型音；前端不推断牌型。
 *
 * 素材来源见 `manifest.json`（zh-CN-XiaoyiNeural）；合成音仍由 gen_sfx.py 生成。
 */
import { cardInfo } from '../utils/cards'
import type { SoundKey } from './soundKeys'

const BASE = (((import.meta.env.BASE_URL as string | undefined) || '/').replace(/\/$/, '') || '') + '/'

/** 事件键 → 人声 clip id；缺失即表示该键继续用合成音 */
export const VOICE_BY_KEY: Partial<Record<SoundKey, string>> = {
  deal: 'flow_002', // 发牌
  turn: 'flow_005', // 轮到你出牌
  sweep: 'shengji_003', // 甩牌
  bomb: 'common_type_009', // 炸弹
  big_bomb: 'common_type_010', // 王炸
  wild: 'guandan_001', // 逢人配
  pass: 'common_type_016', // 过
  settled: 'flow_010', // 本局结束
  match_over: 'flow_010', // 本局结束（中性文案，不误报输赢）
  bid: 'flow_003', // 请叫主
  trump: 'shengji_010', // 主牌
  counter: 'shengji_006', // 反主
  bottom: 'shengji_004', // 抠底
  tribute: 'guandan_002', // 进贡
  anti_tribute: 'guandan_004', // 抗贡
  ace: 'guandan_015' // 过A
}

/** 解锁后预加载的事件键人声（去重，远小于 manifest 全量 205 条） */
export const VOICE_PRELOAD_IDS: string[] = [...new Set(Object.values(VOICE_BY_KEY).filter(Boolean) as string[])]

/** 人声资源 URL（`/pokerapp/audio/voice-xiaoyi/<id>.mp3`） */
export function voiceUrl(id: string): string {
  return `${BASE}audio/voice-xiaoyi/${id}.mp3`
}

/** manifest 的 rank 序号：2…10、J、Q、K、A → 1…13 */
const FACE_INDEX: Record<string, number> = {
  '2': 1, '3': 2, '4': 3, '5': 4, '6': 5, '7': 6, '8': 7, '9': 8, '10': 9,
  J: 10, Q: 11, K: 12, A: 13
}
/** manifest 顺序是「点数优先、花色在内」：黑桃二=1、红桃二=2、梅花二=3、方片二=4 */
const SUIT_INDEX: Record<string, number> = { S: 1, H: 2, C: 3, D: 4 }

function numbered(prefix: string, index: number): string {
  return `${prefix}_${String(index).padStart(3, '0')}`
}

/** 单张 / 对子在 manifest 中的序号（王只有单张） */
function cardIndex(card: string): number | null {
  const info = cardInfo(card)
  if (info.isJoker) return info.key === 'JOKER_BIG' ? 53 : 54
  const rankIndex = FACE_INDEX[info.face]
  const suitIndex = SUIT_INDEX[info.suit]
  if (!rankIndex || suitIndex === undefined) return null
  return (rankIndex - 1) * 4 + suitIndex
}

/**
 * 出牌报牌人声：按服务端 `pattern.kind` 选牌型音或牌面音。
 *
 * `common_single/pair/triple` 的文案已含「一对 / 三张」前缀，
 * 所以一张 clip 就足够；特殊牌型用 `common_type` / `shengji` 的牌型音。
 * 无法识别时退回首张牌的单张音，完全无牌则 null（走合成音）。
 */
export function voiceForPlay(kind: string, cards: string[]): string | null {
  const first = cards.find((card) => Boolean(cardInfo(card).key && (cardInfo(card).rank > 0 || cardInfo(card).isJoker)))
  if (!first) return null
  const index = cardIndex(first)

  switch (kind) {
    case 'pair':
      return index === null ? null : numbered('common_pair', index)
    case 'triple':
    case 'triple_with_one':
    case 'triple_with_pair': {
      const rankIndex = FACE_INDEX[cardInfo(first).face]
      return rankIndex ? numbered('common_triple', rankIndex) : (index === null ? null : numbered('common_single', index))
    }
    case 'tractor':
      return 'shengji_001' // 拖拉机
    case 'straight':
      return 'common_type_007' // 顺子
    case 'straight_flush':
      return 'common_type_008' // 同花顺
    case 'consecutive_pairs':
      return 'common_type_005' // 三连对
    case 'steel_plate':
      return 'common_type_006' // 钢板
    case 'bomb':
      return 'common_type_009' // 炸弹
    case 'joker_bomb':
      return 'common_type_010' // 王炸
    case 'throw':
      return 'shengji_003' // 甩牌
    case 'single':
    case 'follow':
    case 'four_with_two':
    default:
      return index === null ? null : numbered('common_single', index)
  }
}
