// Propose a transcript for review. Never infer units, scale readings or assume V means Vpp.
const units = {
  Hz: 'hertz|赫兹', kHz: 'kilohertz|千赫兹|千赫', MHz: 'megahertz|兆赫兹|兆赫', GHz: 'gigahertz|吉赫兹',
  V: 'volts|volt|伏特|伏', mV: 'millivolts|millivolt|毫伏', 'µV': 'microvolts|microvolt|微伏',
  A: 'amperes|ampere|amps|amp|安培|安', mA: 'milliamperes|milliampere|milliamps|milliamp|毫安',
  'µA': 'microamperes|microampere|microamps|microamp|微安',
  'Ω': 'ohms|ohm|欧姆|欧', 'kΩ': 'kilohms|kilohm|kiloohms|kiloohm|千欧姆|千欧',
  'MΩ': 'megohms|megohm|megaohms|megaohm|兆欧姆|兆欧', 'mΩ': 'milliohms|milliohm|毫欧姆|毫欧',
  s: 'seconds|second|秒', ms: 'milliseconds|millisecond|毫秒', 'µs': 'microseconds|microsecond|微秒',
  ns: 'nanoseconds|nanosecond|纳秒',
}
const aliases = new Map(Object.entries(units).flatMap(([symbol, names]) =>
  names.split('|').map(name => [name, symbol])))
const words = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ')
const tens = 'twenty thirty forty fifty sixty seventy eighty ninety'.split(' ')
const digits = '零一二三四五六七八九'

function group(whole) {
  const parts = whole.split(/[ -]/)
  let n = 0
  if (parts[1] === 'hundred') {
    const hundreds = words.indexOf(parts[0])
    if (hundreds < 1 || hundreds > 9) return
    n = 100 * hundreds
    parts.splice(0, 2)
    if (parts[0] === 'and' && parts.length > 1) parts.shift()
  }
  if (tens.includes(parts[0])) {
    n += 10 * (tens.indexOf(parts.shift()) + 2)
    if (words.indexOf(parts[0]) > 9) return
  }
  if (parts.length) {
    const last = words.indexOf(parts.shift())
    if (parts.length || last < 0 || (n && last === 0)) return
    n += last
  }
  return n
}

function english(value) {
  const [whole, fraction] = value.split(' point ')
  const groups = whole.split(/ thousand(?: (?:and )?)?/)
  if (groups.length > 2) return
  const high = groups.length === 2 ? group(groups.shift()) : 0
  const low = groups[0] ? group(groups[0]) : 0
  if (high === undefined || low === undefined) return
  const n = high * 1000 + low
  if (fraction === undefined) return String(n)
  const places = fraction.split(' ').map(word => words.indexOf(word))
  if (places.every(d => d >= 0 && d <= 9)) return n + '.' + places.join('')
}

function chinese(value) {
  const [whole, fraction] = value.replaceAll('两','二').replaceAll('〇','零').split('点')
  // A trailing digit after 百 or 千 can be shorthand. Require explicit place values.
  if (/[百千][零一二三四五六七八九]$/.test(whole)) return
  const match = whole.replace(/([千百])零(?=[一二三四五六七八九])/g, '$1').match(/^(?:([一二三四五六七八九])千)?(?:([一二三四五六七八九])百)?(?:([一二三四五六七八九]?)十)?([零一二三四五六七八九])?$/)
  if (!match) return
  const digit = d => d ? digits.indexOf(d) : 0
  const n = digit(match[1])*1000 + digit(match[2])*100 + (match[3] === '' ? 1 : digit(match[3]))*10 + digit(match[4])
  return fraction ? n + '.' + [...fraction].map(digit).join('') : String(n)
}

const word = '(?:' + [...words, ...tens, 'hundred'].join('|') + ')'
const groupWords = word + '(?:[ -](?:and )?' + word + '){0,3}'
const en = groupWords + '(?: thousand(?: (?:and )?' + groupWords + ')?)?(?: point ' + word + '(?: ' + word + '){0,8})?'
const zh = '[零〇一二两三四五六七八九十百千]{1,10}?(?:点[零〇一二三四五六七八九]{1,9})?'
const unit = [...aliases.keys(), ...Object.keys(units), 'Vpp', 'mVpp', 'Vrms', 'mVrms'].sort((a,b) => b.length-a.length)
  .map(name => name.replace(/^(milli|micro|nano|kilo|mega|giga)/, '$1[ -]?')).join('|')
const measurement = new RegExp(
  String.raw`(?<![\w.零〇一二两三四五六七八九十百千万点])(?:(minus |negative |负|[-−+]))?(\d+(?:\.\d+)?|${en}|${zh})[ \t]*(${unit})` +
  String.raw`(?:[ \t]*(peak[ -]to[ -]peak|p[ ]?p|峰峰值|峰峰|rms|有效值|per division|每格))?(?![a-z0-9_])`, 'gi')

// Read only a directly adjacent, explicit label. Keep its wording for the reviewer,
// and never carry a qualifier across punctuation or into the next reading.
const englishLabel = /\b(peak[ -]to[ -]peak|rms|per division)(?: (voltage|current|time|value|amplitude))?(?: (?:of|is|was|reads?|at|set to))?(?:[ \t]+|[ \t]*[:=][ \t]*)$/i
const chineseLabel = /(峰峰值?|有效值|每格)(电压|电流|时间)?(?:设为|约为|显示|读作|是|为)?[ \t]*[:：=]?[ \t]*$/

function qualifierSuffix(label) {
  if (!label) return ''
  if (/^(per |每)/i.test(label)) return '/div'
  return /^(p|峰)/i.test(label) ? 'pp' : 'rms'
}

export function normalizeSpeech(text) {
  let previousEnd = 0
  return text.replace(measurement, (original, sign, number, name, qualifier, index) => {
    // Don't normalize just the tail of a larger or unsupported numeric phrase.
    const before = text.slice(Math.max(previousEnd, index-60), index)
    previousEnd = index + original.length  // A suffix belongs only to the earlier reading.
    if (/(?:million|thousand|hundred|point|\d)\s+(?:and\s+)?$/i.test(before)) return original
    const value = /^\d/.test(number) ? number : /^[a-z]/i.test(number) ? english(number.toLowerCase()) : chinese(number)
    if (value === undefined) return original
    // SI symbols are case sensitive, especially MΩ and mΩ.
    const symbol = aliases.get(name.toLowerCase().replace(/[ -]/g,'')) ??
      (Object.hasOwn(units, name) || /^m?V(pp|rms)$/.test(name) ? name : undefined)
    if (!symbol) return original
    const label = before.match(englishLabel) || before.match(chineseLabel)
    const leading = qualifierSuffix(label?.[1])
    const trailing = qualifierSuffix(qualifier)
    // Leave conflicting labels, incompatible quantities and existing scales alone.
    if (leading && trailing && leading !== trailing) return original
    if (/^(voltage|电压)$/i.test(label?.[2]) && !symbol.endsWith('V')) return original
    if (/^(current|电流)$/i.test(label?.[2]) && !symbol.endsWith('A')) return original
    if (/^(time|时间)$/i.test(label?.[2]) && !/^[mµn]?s$/.test(symbol)) return original
    const suffix = trailing || leading
    if (suffix && suffix !== '/div' && !/[VA]$/.test(symbol)) return original
    if (suffix && /^\s*\//.test(text.slice(index + original.length))) return original
    const prefix = !sign ? '' : sign === '+' ? '+' : '-'
    return prefix + value + ' ' + symbol + suffix
  })
}
