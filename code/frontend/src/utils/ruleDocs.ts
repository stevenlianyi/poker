/**
 * 规则说明只给「07-规则细则.md」的链接（05 §4.4）：
 * 前端不内嵌规则条文，避免两处口径漂移。章节号来自族编码，属于文档导航而非规则判定。
 */

const DEFAULT_DOC_URL = 'https://github.com/stevenlianyi/poker/blob/main/plan/07-%E8%A7%84%E5%88%99%E7%BB%86%E5%88%99.md'

const RULE_DOC_URL = import.meta.env.VITE_RULE_DOC_URL || DEFAULT_DOC_URL

const SECTIONS: Record<string, string> = {
  shuangkou: '07 §1 升级(双扣)',
  gongzhu: '07 §2 拱猪',
  guandan: '07 §3 掼蛋'
}

export interface RuleDocLink {
  label: string
  url: string
}

export function ruleDocLink(familyCode: string): RuleDocLink {
  const label = SECTIONS[familyCode] || '07 规则细则'
  return { label, url: RULE_DOC_URL }
}
