/**
 * 整理牌组合候选（05 v0.9 §4.5.4，改正 #21）。
 *
 * 这里只按手牌结构生成「可整理的组合候选」，不改牌 ID、不判断合法性、不发 WS：
 * - 掼蛋：顺子/同花顺/连对/钢板/三带一/三带二/四带二/炸弹/天王炸；
 * - 升级(双扣)：拖拉机/对子；
 * - 拱猪：对子。
 *
 * 固定张数类型按窗口/核心逐条；长度可变类型（炸弹、拖拉机）只保留最大组，
 * 拆选交给 HandCards。逢人配不补位、不参与候选与变体；是否可出仍只认服务端。
 */
import type { TrumpView, WildView } from '../types'
import { cardInfo, splitCardKey } from './cards'

export type OrganizeComboKind =
  | 'straight'
  | 'straight_flush'
  | 'consecutive_pairs'
  | 'steel_plate'
  | 'triple_with_one'
  | 'triple_with_pair'
  | 'four_with_two'
  | 'bomb'
  | 'joker_bomb'
  | 'tractor'
  | 'pair'

export interface OrganizeCandidate {
  /** 结构稳定的候选键：手牌变化后同结构的候选仍可保持选中 */
  key: string
  kind: OrganizeComboKind
  /** 按钮/列上的短标签（完整说明可放 title/aria） */
  label: string
  /** 代表牌实例；长度可变类型为最大组全部牌实例 */
  ids: string[]
  /** 炸弹/拖拉机：点列先整组选中，再点牌/对子组拆选 */
  variable: boolean
  /** 固定张数类型的点数多重集（用于生成同构花色/副本变体） */
  pattern?: number[]
  /** 同花顺/对子的花色约束 */
  suit?: string
  /** 拖拉机的对子组（每组两张，拆选按对子切换） */
  units?: string[][]
}

const SUIT_ORDER = ['S', 'H', 'C', 'D']
const SUIT_GLYPH: Record<string, string> = { S: '♠', H: '♥', C: '♣', D: '♦' }
const GUANDAN_CORE_RANKS = [15, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
const SHUANGKOU_GROUP_ORDER = ['T', 'S', 'H', 'C', 'D']

type RankKeyGroups = Map<number, Map<string, string[]>>

interface CardEntry {
  id: string
  rank: number
}

interface RankPairChoice {
  rank: number
  ids: string[]
}

interface ShuangkouTrumpInfo {
  levelCardRank: number
  noTrump: boolean
  trumpSuit: string
  ladder: number[]
  ladderIndex: Map<number, number>
}

interface ShuangkouPairUnit {
  key: string
  cards: string[]
  group: string
  index: number
  power: number
}

function isWildCardId(cardId: string, wild?: WildView | null): boolean {
  if (!wild) return false
  const info = cardInfo(cardId)
  return info.suit === String(wild.suit || '') && info.rank === Number(wild.rank || 0)
}

function cardKeyOrder(key: string): number {
  const info = cardInfo(key)
  if (info.isJoker) return 10 + info.rank
  const index = SUIT_ORDER.indexOf(info.suit)
  return index < 0 ? SUIT_ORDER.length : index
}

function byDeckIndex(left: string, right: string): number {
  return splitCardKey(left).deckIndex - splitCardKey(right).deckIndex
}

function groupIdsByKey(cards: string[]): Map<string, string[]> {
  const groups = new Map<string, string[]>()
  for (const id of cards) {
    const key = splitCardKey(id).key
    const bucket = groups.get(key)
    if (bucket) bucket.push(id)
    else groups.set(key, [id])
  }
  for (const bucket of groups.values()) bucket.sort(byDeckIndex)
  return groups
}

function buildRankKeyGroups(cards: string[], wild?: WildView | null): RankKeyGroups {
  const groups: RankKeyGroups = new Map()
  for (const id of cards) {
    if (isWildCardId(id, wild)) continue
    const info = cardInfo(id)
    if (info.isBack) continue
    const rankMap = groups.get(info.rank) || new Map<string, string[]>()
    groups.set(info.rank, rankMap)
    const key = splitCardKey(id).key
    const bucket = rankMap.get(key)
    if (bucket) bucket.push(id)
    else rankMap.set(key, [id])
  }
  for (const rankMap of groups.values()) {
    for (const bucket of rankMap.values()) bucket.sort(byDeckIndex)
  }
  return groups
}

function orderedKeys(rankMap: Map<string, string[]>): string[] {
  return [...rankMap.keys()].sort((left, right) => cardKeyOrder(left) - cardKeyOrder(right))
}

function cardsForRank(groups: RankKeyGroups, rank: number): string[] {
  const rankMap = groups.get(rank)
  if (!rankMap) return []
  const result: string[] = []
  for (const key of orderedKeys(rankMap)) result.push(...(rankMap.get(key) || []))
  return result
}

function takeFirstFromRank(
  groups: RankKeyGroups,
  rank: number,
  count: number
): string[] | null {
  const list = cardsForRank(groups, rank)
  return list.length >= count ? list.slice(0, count) : null
}

function representativeForPattern(
  pattern: number[],
  groups: RankKeyGroups
): string[] | null {
  const counts = new Map<number, number>()
  for (const rank of pattern) counts.set(rank, (counts.get(rank) || 0) + 1)
  const result: string[] = []
  for (const [rank, count] of counts) {
    const picked = takeFirstFromRank(groups, rank, count)
    if (!picked) return null
    result.push(...picked)
  }
  return result
}

function isFlush(ids: string[]): boolean {
  const suits = new Set<string>()
  for (const id of ids) {
    const info = cardInfo(id)
    if (info.isJoker || info.isBack) return false
    if (info.suit) suits.add(info.suit)
  }
  return suits.size === 1
}

function seqValueRank(value: number): number {
  if (value === 1 || value === 14) return 14
  if (value === 2) return 15
  return value
}

function seqFace(value: number): string {
  if (value === 1 || value === 14) return 'A'
  if (value === 11) return 'J'
  if (value === 12) return 'Q'
  if (value === 13) return 'K'
  return String(value)
}

function rankFace(rank: number): string {
  if (rank === 17) return '大王'
  if (rank === 16) return '小王'
  if (rank === 15) return '2'
  if (rank === 14) return 'A'
  if (rank === 13) return 'K'
  if (rank === 12) return 'Q'
  if (rank === 11) return 'J'
  return String(rank)
}

function suitGlyph(suit: string | null | undefined): string {
  return SUIT_GLYPH[String(suit || '')] || ''
}

function cardFaceLabel(cardId: string): string {
  const info = cardInfo(cardId)
  return info.isJoker ? info.alt : info.face
}

function cardShortLabel(cardId: string): string {
  const info = cardInfo(cardId)
  if (info.isJoker) return info.alt
  return `${suitGlyph(info.suit)}${info.face}`
}

function naturalRankOfRank(rank: number): number {
  return rank === 15 ? 2 : rank
}

function nonFlushRepresentative(
  ranks: number[],
  groups: RankKeyGroups
): string[] | null {
  const first: string[] = []
  const suits = new Set<string>()
  for (const rank of ranks) {
    const list = cardsForRank(groups, rank)
    if (!list.length) return null
    first.push(list[0])
    for (const id of list) {
      const info = cardInfo(id)
      if (info.suit) suits.add(info.suit)
    }
  }
  // 这些点数只有同一花色可选时，只构成同花顺，不生成普通顺子候选。
  if (suits.size < 2) return null
  if (!isFlush(first)) return first
  const baseSuit = cardInfo(first[0]).suit
  for (let index = 0; index < ranks.length; index += 1) {
    const alternative = cardsForRank(groups, ranks[index]).find(
      (id) => cardInfo(id).suit !== baseSuit
    )
    if (alternative) {
      const result = [...first]
      result[index] = alternative
      return result
    }
  }
  return null
}

function firstCardOfSuit(
  groups: RankKeyGroups,
  rank: number,
  suit: string
): string | null {
  return cardsForRank(groups, rank).find((id) => cardInfo(id).suit === suit) || null
}

function guandanPowerRank(rank: number, levelCardRank: number | null): number {
  if (rank === 17) return 17
  if (rank === 16) return 16
  if (levelCardRank && rank === levelCardRank) return 15
  if (rank === 15) return 2
  return rank
}

function guandanPowerOf(cardId: string, levelCardRank: number | null): number {
  return guandanPowerRank(cardInfo(cardId).rank, levelCardRank)
}

function guandanEntriesExcluding(
  groups: RankKeyGroups,
  excludeRank: number | null,
  levelCardRank: number | null
): Array<CardEntry & { power: number }> {
  const entries: Array<CardEntry & { power: number }> = []
  for (const rank of groups.keys()) {
    if (excludeRank !== null && rank === excludeRank) continue
    for (const id of cardsForRank(groups, rank)) {
      entries.push({
        id,
        rank,
        power: guandanPowerRank(rank, levelCardRank)
      })
    }
  }
  entries.sort((left, right) => {
    const powerDiff = left.power - right.power
    if (powerDiff !== 0) return powerDiff
    const keyDiff =
      cardKeyOrder(splitCardKey(left.id).key) - cardKeyOrder(splitCardKey(right.id).key)
    if (keyDiff !== 0) return keyDiff
    return byDeckIndex(left.id, right.id)
  })
  return entries
}

function guandanKicker(
  groups: RankKeyGroups,
  coreRank: number,
  levelCardRank: number | null
): CardEntry | null {
  const first = guandanEntriesExcluding(groups, coreRank, levelCardRank)[0]
  return first ? { id: first.id, rank: first.rank } : null
}

function guandanKickerPair(
  groups: RankKeyGroups,
  coreRank: number,
  levelCardRank: number | null
): RankPairChoice | null {
  let best: { rank: number; power: number; ids: string[] } | null = null
  for (const rank of groups.keys()) {
    if (rank === coreRank) continue
    const ids = cardsForRank(groups, rank)
    if (ids.length < 2) continue
    const power = guandanPowerRank(rank, levelCardRank)
    if (!best || power < best.power) best = { rank, power, ids: ids.slice(0, 2) }
  }
  return best ? { rank: best.rank, ids: best.ids } : null
}

function guandanKickers(
  groups: RankKeyGroups,
  coreRank: number,
  levelCardRank: number | null,
  count: number
): CardEntry[] | null {
  const entries = guandanEntriesExcluding(groups, coreRank, levelCardRank)
  if (entries.length < count) return null
  return entries.slice(0, count).map((item) => ({ id: item.id, rank: item.rank }))
}

function buildGuandanCandidates(hand: string[], wild?: WildView | null): OrganizeCandidate[] {
  const groups = buildRankKeyGroups(hand, wild)
  const levelCardRank = wild && Number(wild.rank || 0) > 0 ? Number(wild.rank) : null
  const result: OrganizeCandidate[] = []

  // 顺子：5 点窗口，A 可首尾；同花顺另列，顺子不混入同花顺。
  for (let start = 1; start <= 10; start += 1) {
    const ranks = Array.from({ length: 5 }, (_, offset) => seqValueRank(start + offset))
    const ids = nonFlushRepresentative(ranks, groups)
    if (!ids) continue
    result.push({
      key: `straight|${start}`,
      kind: 'straight',
      label: `顺子 ${seqFace(start)}-${seqFace(start + 4)}`,
      ids,
      variable: false,
      pattern: ranks
    })
  }

  // 同花顺：窗口×花色，各自独立成项。
  for (let start = 1; start <= 10; start += 1) {
    const ranks = Array.from({ length: 5 }, (_, offset) => seqValueRank(start + offset))
    for (const suit of SUIT_ORDER) {
      const ids: string[] = []
      for (const rank of ranks) {
        const id = firstCardOfSuit(groups, rank, suit)
        if (!id) break
        ids.push(id)
      }
      if (ids.length !== ranks.length) continue
      result.push({
        key: `straight_flush|${start}|${suit}`,
        kind: 'straight_flush',
        label: `同花顺 ${suitGlyph(suit)}${seqFace(start)}-${seqFace(start + 4)}`,
        ids,
        variable: false,
        pattern: ranks,
        suit
      })
    }
  }

  // 连对：恰好 3 对连续；钢板：恰好 2 组三张连续。
  for (let start = 1; start <= 12; start += 1) {
    const ranks = Array.from({ length: 3 }, (_, offset) => seqValueRank(start + offset))
    const pattern = ranks.flatMap((rank) => [rank, rank])
    const ids = representativeForPattern(pattern, groups)
    if (!ids) continue
    result.push({
      key: `consecutive_pairs|${start}`,
      kind: 'consecutive_pairs',
      label: `连对 ${seqFace(start)}-${seqFace(start + 2)}`,
      ids,
      variable: false,
      pattern
    })
  }
  for (let start = 1; start <= 13; start += 1) {
    const ranks = Array.from({ length: 2 }, (_, offset) => seqValueRank(start + offset))
    const pattern = ranks.flatMap((rank) => [rank, rank, rank])
    const ids = representativeForPattern(pattern, groups)
    if (!ids) continue
    result.push({
      key: `steel_plate|${start}`,
      kind: 'steel_plate',
      label: `钢板 ${seqFace(start)}-${seqFace(start + 1)}`,
      ids,
      variable: false,
      pattern
    })
  }

  // 三带一：每种三张核心只给一个代表配牌（取当前牌力下最低的单张）。
  for (const core of GUANDAN_CORE_RANKS) {
    if (cardsForRank(groups, core).length < 3) continue
    const kicker = guandanKicker(groups, core, levelCardRank)
    const coreIds = takeFirstFromRank(groups, core, 3)
    if (!kicker || !coreIds) continue
    result.push({
      key: `triple_with_one|${core}|${kicker.rank}`,
      kind: 'triple_with_one',
      label: `三带一 ${rankFace(core)}带${rankFace(kicker.rank)}`,
      ids: [...coreIds, kicker.id],
      variable: false,
      pattern: [core, core, core, kicker.rank]
    })
  }

  // 三带二：代表对子取当前牌力下最低的可用对子。
  for (const core of GUANDAN_CORE_RANKS) {
    if (cardsForRank(groups, core).length < 3) continue
    const pair = guandanKickerPair(groups, core, levelCardRank)
    const coreIds = takeFirstFromRank(groups, core, 3)
    if (!pair || !coreIds) continue
    result.push({
      key: `triple_with_pair|${core}|${pair.rank}`,
      kind: 'triple_with_pair',
      label: `三带二 ${rankFace(core)}带${rankFace(pair.rank)}`,
      ids: [...coreIds, ...pair.ids],
      variable: false,
      pattern: [core, core, core, pair.rank, pair.rank]
    })
  }

  // 四带二：代表两张配牌取当前牌力下最低的两张（可同点）。
  for (const core of GUANDAN_CORE_RANKS) {
    if (cardsForRank(groups, core).length < 4) continue
    const kickers = guandanKickers(groups, core, levelCardRank, 2)
    const coreIds = takeFirstFromRank(groups, core, 4)
    if (!kickers || !coreIds) continue
    result.push({
      key: `four_with_two|${core}|${kickers[0].rank}|${kickers[1].rank}`,
      kind: 'four_with_two',
      label: `四带二 ${rankFace(core)}带${rankFace(kickers[0].rank)},${rankFace(kickers[1].rank)}`,
      ids: [...coreIds, ...kickers.map((item) => item.id)],
      variable: false,
      pattern: [core, core, core, core, kickers[0].rank, kickers[1].rank]
    })
  }

  // 炸弹：每个点数只保留最大组（全部自然牌，4~8 张），不再按张数拆成多项。
  for (const rank of GUANDAN_CORE_RANKS) {
    const ids = cardsForRank(groups, rank)
    if (ids.length < 4) continue
    result.push({
      key: `bomb|${rank}`,
      kind: 'bomb',
      label: `炸弹 ${ids.length}×${rankFace(rank)}`,
      ids,
      variable: true
    })
  }

  // 天王炸：2 小 2 大。
  const smallJokers = cardsForRank(groups, 16)
  const bigJokers = cardsForRank(groups, 17)
  if (smallJokers.length >= 2 && bigJokers.length >= 2) {
    result.push({
      key: 'joker_bomb',
      kind: 'joker_bomb',
      label: '天王炸',
      ids: [smallJokers[0], smallJokers[1], bigJokers[0], bigJokers[1]],
      variable: false,
      pattern: [16, 16, 17, 17]
    })
  }

  return result
}

function shuangkouTrumpInfo(trump: TrumpView): ShuangkouTrumpInfo {
  const level = Number(trump.level || 0)
  const levelCardRank = level === 2 ? 15 : level
  const noTrump = Boolean(trump.no_trump)
  const trumpSuit = noTrump ? '' : String(trump.suit || '')
  const ladder = [15, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14].filter(
    (rank) => rank !== levelCardRank
  )
  return {
    levelCardRank,
    noTrump,
    trumpSuit,
    ladder,
    ladderIndex: new Map(ladder.map((rank, index) => [rank, index] as const))
  }
}

function shuangkouIsTrump(cardId: string, info: ShuangkouTrumpInfo): boolean {
  const card = cardInfo(cardId)
  if (card.isJoker) return true
  if (card.rank === info.levelCardRank) return true
  if (info.noTrump) return false
  return card.suit === info.trumpSuit
}

function shuangkouGroup(cardId: string, info: ShuangkouTrumpInfo): string {
  return shuangkouIsTrump(cardId, info) ? 'T' : cardInfo(cardId).suit
}

function shuangkouIndex(cardId: string, info: ShuangkouTrumpInfo): number {
  const card = cardInfo(cardId)
  if (info.noTrump) {
    if (card.rank === 17) return 100
    if (card.rank === 16) return 99
    if (card.rank === info.levelCardRank) return 98
    return info.ladderIndex.get(card.rank) ?? -1
  }
  if (card.rank === 17) return 27
  if (card.rank === 16) return 26
  if (card.rank === info.levelCardRank) {
    return card.suit === info.trumpSuit ? 25 : 24
  }
  const base = card.suit === info.trumpSuit ? 12 : 0
  return base + (info.ladderIndex.get(card.rank) ?? -1)
}

function shuangkouPower(cardId: string, info: ShuangkouTrumpInfo): number {
  return (shuangkouIsTrump(cardId, info) ? 1000 : 100) + shuangkouIndex(cardId, info)
}

function buildShuangkouPairUnits(
  hand: string[],
  info: ShuangkouTrumpInfo
): ShuangkouPairUnit[] {
  const units: ShuangkouPairUnit[] = []
  for (const [key, ids] of groupIdsByKey(hand)) {
    for (let start = 0; start + 1 < ids.length; start += 2) {
      const cards = ids.slice(start, start + 2)
      units.push({
        key,
        cards,
        group: shuangkouGroup(cards[0], info),
        index: shuangkouIndex(cards[0], info),
        power: shuangkouPower(cards[0], info)
      })
    }
  }
  return units
}

function shuangkouTractorLabel(group: string, startId: string, endId: string): string {
  if (group === 'T') {
    return `拖拉机 主${cardShortLabel(startId)}-${cardShortLabel(endId)}`
  }
  return `拖拉机 ${suitGlyph(group)}${cardFaceLabel(startId)}-${cardFaceLabel(endId)}`
}

function buildShuangkouTractors(
  hand: string[],
  info: ShuangkouTrumpInfo
): OrganizeCandidate[] {
  const units = buildShuangkouPairUnits(hand, info)
  const byGroup = new Map<string, ShuangkouPairUnit[]>()
  for (const unit of units) {
    const list = byGroup.get(unit.group)
    if (list) list.push(unit)
    else byGroup.set(unit.group, [unit])
  }
  const result: OrganizeCandidate[] = []
  for (const group of SHUANGKOU_GROUP_ORDER) {
    const groupUnits = byGroup.get(group)
    if (!groupUnits?.length) continue
    const byIndex = new Map<number, ShuangkouPairUnit[]>()
    for (const unit of groupUnits) {
      const list = byIndex.get(unit.index)
      if (list) list.push(unit)
      else byIndex.set(unit.index, [unit])
    }
    for (const list of byIndex.values()) {
      list.sort((left, right) => left.power - right.power || left.key.localeCompare(right.key))
    }
    const indices = [...byIndex.keys()].sort((left, right) => left - right)
    const runs: number[][] = []
    let current: number[] = []
    for (const index of indices) {
      if (!current.length || index === current[current.length - 1] + 1) {
        current.push(index)
      } else {
        if (current.length >= 2) runs.push(current)
        current = [index]
      }
    }
    if (current.length >= 2) runs.push(current)

    for (const run of runs) {
      const runUnits = run.flatMap((index) => byIndex.get(index) || [])
      if (!runUnits.length) continue
      const ids = runUnits.flatMap((unit) => unit.cards)
      const startId = runUnits[0].cards[0]
      const endId = runUnits[runUnits.length - 1].cards[0]
      result.push({
        key: `tractor|${group}|${run[0]}|${run[run.length - 1]}`,
        kind: 'tractor',
        label: shuangkouTractorLabel(group, startId, endId),
        ids,
        variable: true,
        units: runUnits.map((unit) => [...unit.cards])
      })
    }
  }
  return result
}

function buildShuangkouPairs(
  hand: string[],
  info: ShuangkouTrumpInfo | null
): OrganizeCandidate[] {
  const result: Array<{
    candidate: OrganizeCandidate
    groupIndex: number
    power: number
    key: string
    naturalRank: number
  }> = []
  for (const [key, ids] of groupIdsByKey(hand)) {
    if (ids.length < 2) continue
    const infoCard = cardInfo(ids[0])
    const group = info ? shuangkouGroup(ids[0], info) : infoCard.isJoker ? 'T' : infoCard.suit
    const power = info ? shuangkouPower(ids[0], info) : 0
    const groupIndex = SHUANGKOU_GROUP_ORDER.indexOf(group)
    result.push({
      candidate: {
        key: `pair|${key}`,
        kind: 'pair',
        label: `对子 ${cardShortLabel(ids[0])}`,
        ids: ids.slice(0, 2),
        variable: false,
        pattern: [infoCard.rank, infoCard.rank],
        suit: infoCard.isJoker ? undefined : infoCard.suit
      },
      groupIndex: groupIndex < 0 ? SHUANGKOU_GROUP_ORDER.length : groupIndex,
      power,
      key,
      naturalRank: naturalRankOfRank(infoCard.rank)
    })
  }
  result.sort((left, right) => {
    if (left.groupIndex !== right.groupIndex) return left.groupIndex - right.groupIndex
    if (left.power !== right.power) return left.power - right.power
    if (left.naturalRank !== right.naturalRank) return left.naturalRank - right.naturalRank
    return left.key.localeCompare(right.key)
  })
  return result.map((item) => item.candidate)
}

function buildShuangkouCandidates(
  hand: string[],
  trump?: TrumpView | null
): OrganizeCandidate[] {
  if (!trump) return buildShuangkouPairs(hand, null)
  const info = shuangkouTrumpInfo(trump)
  return [...buildShuangkouTractors(hand, info), ...buildShuangkouPairs(hand, info)]
}

function buildGongzhuCandidates(hand: string[]): OrganizeCandidate[] {
  const result: Array<{
    candidate: OrganizeCandidate
    suitIndex: number
    rank: number
    key: string
  }> = []
  for (const [key, ids] of groupIdsByKey(hand)) {
    if (ids.length < 2) continue
    const infoCard = cardInfo(ids[0])
    const suitIndex = infoCard.isJoker ? SUIT_ORDER.length : SUIT_ORDER.indexOf(infoCard.suit)
    result.push({
      candidate: {
        key: `pair|${key}`,
        kind: 'pair',
        label: `对子 ${cardShortLabel(ids[0])}`,
        ids: ids.slice(0, 2),
        variable: false,
        pattern: [infoCard.rank, infoCard.rank],
        suit: infoCard.isJoker ? undefined : infoCard.suit
      },
      suitIndex: suitIndex < 0 ? SUIT_ORDER.length : suitIndex,
      rank: naturalRankOfRank(infoCard.rank),
      key
    })
  }
  result.sort((left, right) => {
    if (left.suitIndex !== right.suitIndex) return left.suitIndex - right.suitIndex
    if (left.rank !== right.rank) return left.rank - right.rank
    return left.key.localeCompare(right.key)
  })
  return result.map((item) => item.candidate)
}

/** 生成整理牌循环候选：只按手牌结构，不读服务端 legal。 */
export function buildOrganizeCandidates(
  hand: string[],
  family: string,
  trump?: TrumpView | null,
  wild?: WildView | null
): OrganizeCandidate[] {
  if (!hand.length) return []
  switch (family) {
    case 'guandan':
      return buildGuandanCandidates(hand, wild)
    case 'shuangkou':
      return buildShuangkouCandidates(hand, trump)
    case 'gongzhu':
      return buildGongzhuCandidates(hand)
    default:
      return []
  }
}

function keyCountDistributions(
  keys: string[],
  rankMap: Map<string, string[]>,
  total: number
): Array<Array<{ key: string; count: number }>> {
  const result: Array<Array<{ key: string; count: number }>> = []
  const current: Array<{ key: string; count: number }> = []
  const walk = (index: number, remaining: number): void => {
    if (index === keys.length) {
      if (remaining === 0) result.push(current.map((item) => ({ ...item })))
      return
    }
    const key = keys[index]
    const available = rankMap.get(key)?.length || 0
    const limit = Math.min(remaining, available)
    for (let count = 0; count <= limit; count += 1) {
      if (count > 0) current.push({ key, count })
      walk(index + 1, remaining - count)
      if (count > 0) current.pop()
    }
  }
  walk(0, total)
  return result
}

function cartesianProducts(lists: string[][][]): string[][] {
  let acc: string[][] = [[]]
  for (const list of lists) {
    const next: string[][] = []
    for (const left of acc) {
      for (const right of list) next.push([...left, ...right])
    }
    acc = next
  }
  return acc
}

/**
 * 固定张数组合列的同构变体（花色/副本，不含逢人配）。
 * 以「同点数上各花色各取几张」组合生成；同花顺从候选带花色约束；
 * 普通顺子过滤掉整条同花色的组合，与同花顺候选互斥。
 */
export function buildComboVariants(
  candidate: OrganizeCandidate,
  hand: string[],
  wild?: WildView | null
): string[][] {
  if (candidate.variable || !candidate.pattern?.length) return [candidate.ids]
  const groups = buildRankKeyGroups(hand, wild)
  const counts = new Map<number, number>()
  for (const rank of candidate.pattern) counts.set(rank, (counts.get(rank) || 0) + 1)
  const optionsPerRank: string[][][] = []
  for (const [rank, count] of counts) {
    const rankMap = groups.get(rank)
    if (!rankMap) return []
    const keys = orderedKeys(rankMap).filter(
      (key) => !candidate.suit || cardInfo(key).suit === candidate.suit
    )
    if (!keys.length) return []
    const options: string[][] = []
    for (const distribution of keyCountDistributions(keys, rankMap, count)) {
      const ids: string[] = []
      for (const item of distribution) {
        ids.push(...(rankMap.get(item.key) || []).slice(0, item.count))
      }
      if (ids.length === count) options.push(ids)
    }
    if (!options.length) return []
    optionsPerRank.push(options)
  }
  const variants: string[][] = []
  const seen = new Set<string>()
  for (const ids of cartesianProducts(optionsPerRank)) {
    if (candidate.kind === 'straight' && isFlush(ids)) continue
    const signature = [...ids].sort().join(',')
    if (seen.has(signature)) continue
    seen.add(signature)
    variants.push(ids)
  }
  if (!variants.length) return [candidate.ids]
  const representative = [...candidate.ids].sort().join(',')
  const index = variants.findIndex(
    (ids) => [...ids].sort().join(',') === representative
  )
  if (index > 0) variants.unshift(variants.splice(index, 1)[0])
  else if (index < 0) variants.unshift([...candidate.ids])
  return variants
}
